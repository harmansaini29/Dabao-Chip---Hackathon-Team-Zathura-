#!/usr/bin/env python3
"""Cross-OS runner for BIO Check on Windows + WSL2 bio-sim + Dabao COM port.

Keeps upstream-compatible ``bio_check.py`` unmodified while bridging:
  - Zig compilation (``ziglang==0.15.2``) and ``bio_sim`` inside WSL2
  - ``bio-loader`` and ``pyserial`` on a Windows serial port (e.g., ``COM3``)

Examples:
  python scripts/run_phase2_board.py --repro
  python scripts/run_phase2_board.py --repro-5x --port COM3
  python scripts/run_phase2_board.py --rounds 10 --seed 1 --keep-going --port COM3
"""

from __future__ import annotations

import argparse
import base64
import json
import random
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import bio_check  # noqa: E402

REPRO_CASES = (
    ("CONTROL", 0x11111111, 0x5DFBD3D1, ["xor"]),
    ("FAILING", 0x2C4A3698, 0x5DFBD3D1, ["xor"]),
)


def parse_sim_words(stdout: str) -> list[int]:
    """Extract 32-bit hex words from ``bio_sim`` ``[fifo_drain]`` output."""
    return [
        int(x, 16)
        for x in re.findall(r"\[fifo_drain\]\s+\[\d+\] = 0x([0-9a-fA-F]{8})", stdout)
    ]


def parse_board_words(text: str) -> list[int]:
    """Extract 8-digit lowercase hex words printed by patched ``bio rx``."""
    return [int(x, 16) for x in re.findall(r"^\s*([0-9a-f]{8})\s*$", text, re.M)]


def build_and_sim_wsl(
    tests: list[dict[str, Any]],
    run: int,
    *,
    distro: str = "Ubuntu-24.04",
    sim_dir: str = "~/bio-sim",
    venv_python: str = "~/venvs/bio-check/bin/python",
    sim_cmd: str = "build/bio_sim",
    run_sim: bool = True,
) -> tuple[list[int | None], bytes]:
    """Compile ``tests`` in WSL2 ``bio-sim`` and optionally execute ``bio_sim``."""
    c_src = bio_check.c_source(tests, run)
    cmds: list[dict[str, Any]] = [
        {"cmd": "load", "core": 0, "bin": "sw/chk/chk.bin"},
        {"cmd": "start", "cores": [0]},
    ]
    for _ in range(6):
        cmds += [{"cmd": "run", "cycles": 5000}, {"cmd": "fifo_drain", "bank": 0}]
    cfg_json = json.dumps({"fclk_mhz": 700, "commands": cmds})

    c_b64 = base64.b64encode(c_src.encode("utf-8")).decode("ascii")
    cfg_b64 = base64.b64encode(cfg_json.encode("utf-8")).decode("ascii")

    script = "\n".join(
        [
            "set -e",
            f"cd {sim_dir}",
            "mkdir -p sw/chk configs",
            f"echo '{c_b64}' | base64 -d > sw/chk/main.c",
            f"echo '{cfg_b64}' | base64 -d > configs/chk.jsonc",
            "rm -f sw/chk/chk.bin",
            f"(cd sw && {venv_python} -m ziglang build -Dmodule=chk -Demit-listing=false)",
            "test -f sw/chk/chk.bin",
            "echo '__BIN_B64_START__'",
            "base64 -w0 sw/chk/chk.bin",
            "echo ''",
            "echo '__BIN_B64_END__'",
            f"{sim_cmd} configs/chk.jsonc" if run_sim else "true",
        ]
    )

    proc = subprocess.run(
        ["wsl", "-d", distro, "--", "bash", "-s"],
        input=script.encode("utf-8"),
        capture_output=True,
        timeout=300,
    )
    stdout = proc.stdout.decode("utf-8", "replace")
    stderr = proc.stderr.decode("utf-8", "replace")
    if proc.returncode != 0:
        raise RuntimeError(f"WSL build/sim failed:\n{stdout}\n{stderr}")

    m_bin = re.search(
        r"__BIN_B64_START__\s*([A-Za-z0-9+/=]+)\s*__BIN_B64_END__",
        stdout,
    )
    if not m_bin:
        raise RuntimeError(f"Missing compiled binary output:\n{stdout}")
    chk_bytes = base64.b64decode(m_bin.group(1))

    if not run_sim:
        return [None] * len(tests), chk_bytes

    sim_out = stdout.split("__BIN_B64_END__", 1)[1]
    words = parse_sim_words(sim_out)
    if not words:
        raise RuntimeError(f"NO SIMULATOR OUTPUT\n{sim_out[-2000:]}")
    return bio_check.answers(words, len(tests), run), chk_bytes


def run_board_bin(
    chk_bytes: bytes,
    n: int,
    run: int,
    port: str,
    *,
    bio_loader_cmd: str = "bio-loader",
    rx_timeout_s: float = 8.0,
) -> tuple[list[int | None], str]:
    """Upload ``chk_bytes`` via ``bio-loader`` and read ``bio rx 16 1`` on ``port``."""
    import serial  # Imported lazily so simulator-only runs do not require pyserial.

    with tempfile.TemporaryDirectory(prefix="bio_chk_") as tmpdir:
        bin_path = Path(tmpdir) / "chk.bin"
        bin_path.write_bytes(chk_bytes)
        up = subprocess.run(
            [bio_loader_cmd, "--port", port, "--code", str(bin_path)],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if up.returncode != 0:
            raise RuntimeError(f"UPLOAD FAILED\n{up.stdout}\n{up.stderr}")

    with serial.Serial(port, 1_000_000, timeout=1) as ser:
        ser.reset_input_buffer()
        ser.write(b"bio rx 16 1\n")
        text, end = "", time.time() + rx_timeout_s
        while time.time() < end:
            text += ser.read(ser.in_waiting or 1).decode("ascii", "replace")
            if re.search(r"^OK\s*$", text, re.M):
                break

    words = parse_board_words(text)
    if not words:
        raise RuntimeError(f"NO BOARD OUTPUT. Raw text received:\n{text!r}")
    return bio_check.answers(words, n, run), text


class BridgeChecker:
    """Differential checker comparing Python, WSL2 ``bio-sim``, and Dabao board."""

    def __init__(
        self,
        *,
        port: str | None = None,
        distro: str = "Ubuntu-24.04",
        sim_cmd: str = "build/bio_sim",
        run_sim: bool = True,
        wsl_runner: Callable[..., tuple[list[int | None], bytes]] | None = None,
        board_runner: Callable[..., tuple[list[int | None], str]] | None = None,
    ) -> None:
        self.port = port
        self.distro = distro
        self.sim_cmd = sim_cmd
        self.run_sim = run_sim
        self.wsl_runner = wsl_runner or build_and_sim_wsl
        self.board_runner = board_runner or run_board_bin
        self.run = 0
        self.raw_board_logs: list[dict[str, Any]] = []

    def check(self, tests: list[dict[str, Any]]) -> list[tuple[dict[str, Any], int, int | None, int | None]]:
        """Compile and run ``tests``, returning ``(test, py, sim, board)`` rows."""
        self.run = (self.run + 1) % 65536
        sim_vals, chk_bytes = self.wsl_runner(
            tests,
            self.run,
            distro=self.distro,
            sim_cmd=self.sim_cmd,
            run_sim=self.run_sim,
        )
        if self.port is not None:
            brd_vals, raw_text = self.board_runner(chk_bytes, len(tests), self.run, self.port)
            self.raw_board_logs.append({"run": self.run, "raw_text": raw_text, "board": brd_vals})
        else:
            brd_vals = [None] * len(tests)
        return [
            (t, bio_check.expected(t), s, b)
            for t, s, b in zip(tests, sim_vals, brd_vals)
        ]


def run_repro_matrix(
    checker: BridgeChecker,
    *,
    repeats: int = 1,
) -> list[dict[str, Any]]:
    """Run CONTROL first, then FAILING, each repeated ``repeats`` times."""
    records: list[dict[str, Any]] = []
    for name, a_val, b_val, ops in REPRO_CASES:
        test = {"a": a_val, "b": b_val, "ops": list(ops)}
        for rep in range(1, repeats + 1):
            _, py_val, sim_val, brd_val = checker.check([test])[0]
            rec = {
                "case": name,
                "repeat": rep,
                "a": f"{a_val:#010x}",
                "b": f"{b_val:#010x}",
                "ops": list(ops),
                "python": bio_check.show(py_val),
                "sim": bio_check.show(sim_val),
                "board": bio_check.show(brd_val) if checker.port else "not run",
            }
            records.append(rec)
            print(
                f"{name} [{rep}/{repeats}]: a={rec['a']} python={rec['python']} "
                f"sim={rec['sim']} board={rec['board']}"
            )
    return records


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for Windows + WSL2 + Dabao board verification."""
    p = argparse.ArgumentParser(description="Run BIO Check across Windows COM port and WSL2 bio-sim.")
    p.add_argument("--port", help="Windows/Linux serial port (e.g. COM3)")
    p.add_argument("--distro", default="Ubuntu-24.04", help="WSL2 distro name")
    p.add_argument("--sim", default="build/bio_sim", help="Simulator binary inside ~/bio-sim")
    p.add_argument("--no-sim", action="store_true", help="Compile only in WSL2 without running bio_sim")
    p.add_argument("--repro", action="store_true", help="Run CONTROL then FAILING once")
    p.add_argument("--repro-5x", action="store_true", help="Run CONTROL 5x then FAILING 5x")
    p.add_argument("--rounds", type=int, default=5)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--keep-going", action="store_true")
    p.add_argument("--json-out", help="Optional path to save structured JSON results")
    args = p.parse_args(argv)

    checker = BridgeChecker(
        port=args.port,
        distro=args.distro,
        sim_cmd=args.sim,
        run_sim=not args.no_sim,
    )

    if args.repro or args.repro_5x:
        repeats = 5 if args.repro_5x else 1
        records = run_repro_matrix(checker, repeats=repeats)
        if args.json_out:
            Path(args.json_out).write_text(
                json.dumps({"records": records, "raw_board_logs": checker.raw_board_logs}, indent=2)
            )
        return 0

    rng = random.Random(args.seed)
    passed = 0
    sim_mismatch = 0
    board_mismatch = 0
    where = "sim + board" if args.port else "sim only"
    if args.no_sim and args.port:
        where = "board only"

    all_rows: list[dict[str, Any]] = []
    for r in range(args.rounds):
        tests = [bio_check.make_test(rng) for _ in range(bio_check.PER_PROGRAM)]
        for test, py_val, sim_val, brd_val in checker.check(tests):
            sim_bad = (not args.no_sim) and (sim_val != py_val)
            brd_bad = (args.port is not None) and (brd_val != py_val)
            if sim_bad:
                sim_mismatch += 1
            if brd_bad:
                board_mismatch += 1
            if not sim_bad and not brd_bad:
                passed += 1
            all_rows.append(
                {
                    "round": r + 1,
                    "a": f"{test['a']:#010x}",
                    "b": f"{test['b']:#010x}",
                    "ops": test["ops"],
                    "python": bio_check.show(py_val),
                    "sim": bio_check.show(sim_val),
                    "board": bio_check.show(brd_val) if args.port else "not run",
                }
            )
            if (sim_bad or brd_bad) and not args.keep_going:
                print(
                    f"\nFAIL after {passed} passes ({where}): "
                    f"ops={test['ops']} python={bio_check.show(py_val)} "
                    f"sim={bio_check.show(sim_val)} board={bio_check.show(brd_val) if args.port else 'not run'}"
                )
                if args.json_out:
                    Path(args.json_out).write_text(
                        json.dumps({"rows": all_rows, "raw_board_logs": checker.raw_board_logs}, indent=2)
                    )
                return 1
        print(
            f"round {r + 1}/{args.rounds}: {passed} PASS, "
            f"{sim_mismatch} sim_mismatch, {board_mismatch} board_mismatch ({where})"
        )

    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps({"rows": all_rows, "raw_board_logs": checker.raw_board_logs}, indent=2)
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
