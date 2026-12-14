#!/usr/bin/env python3
"""BIO Check: run the same random BIO sums on bio-sim and on a Dabao, then compare.
Run from inside the bio-sim folder.
  python3 bio_check.py --rounds 20                      # simulator vs Python answers
  python3 bio_check.py --rounds 20 --port /dev/ttyACM0  # adds the real board
Board mode needs the one-line 'bio rx' change described in the guide."""
import argparse, json, random, re, subprocess, sys, time
from pathlib import Path

M = 0xFFFFFFFF
def signed(x): return x - (1 << 32) if x & 0x80000000 else x
# Python's own answer for every instruction we test
OPS = {
    "add": lambda a, b: a + b, "sub": lambda a, b: a - b,
    "xor": lambda a, b: a ^ b, "or": lambda a, b: a | b, "and": lambda a, b: a & b,
    "sll": lambda a, b: a << (b & 31), "srl": lambda a, b: a >> (b & 31),
    "sra": lambda a, b: signed(a) >> (b & 31),
    "slt": lambda a, b: int(signed(a) < signed(b)), "sltu": lambda a, b: int(a < b),
    "mul": lambda a, b: a * b,
}
PER_PROGRAM = 6

def make_test(rng):
    return {"a": rng.getrandbits(32), "b": rng.getrandbits(32),
            "ops": [rng.choice(list(OPS)) for _ in range(rng.randint(1, 8))]}

def expected(t):
    acc = t["a"]
    for op in t["ops"]:
        acc = OPS[op](acc, t["b"]) & M
    return acc

def marker(run, i): return 0xB1000000 | (run << 8) | i

def c_source(tests, run):
    body = ""
    for i, t in enumerate(tests):
        asm = [f"li t0, {t['a']:#x}", f"li t1, {t['b']:#x}"]
        asm += [f"{op} t0, t0, t1" for op in t["ops"]]
        asm += ["mv x16, t0"]
        lines = "".join(f'        "{x}\\n"\n' for x in asm)
        body += f"    push_fifo0({marker(run, i):#x}u);\n"
        body += f'    __asm__ volatile (\n{lines}        : : : "t0", "t1", "memory");\n'
    return f'#include <stdint.h>\n#include "bio.h"\n\nvoid main(void) {{\n{body}    while (1) {{}}\n}}\n'

def build(tests, run):
    Path("sw/chk").mkdir(parents=True, exist_ok=True)
    Path("sw/chk/main.c").write_text(c_source(tests, run))
    Path("sw/chk/chk.bin").unlink(missing_ok=True)
    r = subprocess.run([sys.executable, "-m", "ziglang", "build", "-Dmodule=chk", "-Demit-listing=false"],
                       cwd="sw", capture_output=True, text=True)
    if r.returncode or not Path("sw/chk/chk.bin").exists():
        sys.exit("BUILD FAILED\n" + r.stdout + r.stderr)

def answers(words, n, run):
    """The word after each marker is that test's answer."""
    out = []
    for i in range(n):
        m = marker(run, i)
        k = words.index(m) if m in words else None
        out.append(words[k + 1] if k is not None and k + 1 < len(words) else None)
    return out

def run_sim(n, run, simcmd):
    cmds = [{"cmd": "load", "core": 0, "bin": "sw/chk/chk.bin"}, {"cmd": "start", "cores": [0]}]
    for _ in range(6):
        cmds += [{"cmd": "run", "cycles": 5000}, {"cmd": "fifo_drain", "bank": 0}]
    Path("configs/chk.jsonc").write_text(json.dumps({"fclk_mhz": 700, "commands": cmds}))
    r = subprocess.run([simcmd, "configs/chk.jsonc"], capture_output=True, text=True, timeout=300)
    words = [int(x, 16) for x in re.findall(r"\[fifo_drain\]\s+\[\d+\] = 0x([0-9a-fA-F]{8})", r.stdout)]
    if not words:
        sys.exit("NO SIMULATOR OUTPUT\n" + r.stdout[-2000:] + r.stderr[-2000:])
    return answers(words, n, run)

def run_board(n, run, port):
    import serial
    r = subprocess.run(["bio-loader", "--port", port, "--code", "sw/chk/chk.bin"],
                       capture_output=True, text=True, timeout=120)
    if r.returncode:
        sys.exit("UPLOAD FAILED\n" + r.stdout + r.stderr)
    with serial.Serial(port, 1_000_000, timeout=1) as s:
        s.reset_input_buffer()
        s.write(b"bio rx 16 1\n")
        text, end = "", time.time() + 8
        while time.time() < end:
            text += s.read(s.in_waiting or 1).decode("ascii", "replace")
            if re.search(r"^OK\s*$", text, re.M):
                break
    words = [int(x, 16) for x in re.findall(r"^\s*([0-9a-f]{8})\s*$", text, re.M)]
    if not words:
        sys.exit("NO BOARD OUTPUT. Raw text received:\n" + repr(text))
    return answers(words, n, run)

class Checker:
    def __init__(self, a): self.a, self.run = a, 0
    def check(self, tests):
        """Return a list of (test, python, sim, board) rows."""
        self.run = (self.run + 1) % 65536
        build(tests, self.run)
        sim = run_sim(len(tests), self.run, self.a.sim)
        brd = run_board(len(tests), self.run, self.a.port) if self.a.port else [None] * len(tests)
        return [(t, expected(t), s, b) for t, s, b in zip(tests, sim, brd)]
    def bad(self, row):
        _, py, sim, brd = row
        return sim != py or (self.a.port is not None and brd != py)
    def shrink(self, test):
        """Drop one instruction at a time while the failure remains."""
        i = 0
        while len(test["ops"]) > 1 and i < len(test["ops"]):
            trial = {**test, "ops": test["ops"][:i] + test["ops"][i + 1:]}
            if self.bad(self.check([trial])[0]):
                test, i = trial, 0
            else:
                i += 1
        return test

def show(x): return "none" if x is None else f"{x:08x}"

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--rounds", type=int, default=5)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--port", help="board serial port; leave out for simulator only")
    p.add_argument("--sim", default="build/bio_sim", help="or ./container-run")
    p.add_argument("--keep-going", action="store_true", help="count all mismatches instead of stopping")
    p.add_argument("--repro", action="store_true", help="run the small failing case and its control")
    a = p.parse_args()
    if a.repro:
        c = Checker(a)
        for name, first in (("FAILING", 0x2C4A3698), ("CONTROL", 0x11111111)):
            row = c.check([{"a": first, "b": 0x5DFBD3D1, "ops": ["xor"]}])[0]
            print(f"{name}: a={first:#010x} python={show(row[1])} sim={show(row[2])} "
                  f"board={show(row[3]) if a.port else 'not run'}")
        return
    rng, c, passed = random.Random(a.seed), Checker(a), 0
    failed = 0
    where = "sim + board" if a.port else "sim only"
    for r in range(a.rounds):
        rows = c.check([make_test(rng) for _ in range(PER_PROGRAM)])
        for row in rows:
            if c.bad(row) and a.keep_going:
                failed += 1
                continue
            if c.bad(row):
                small = c.shrink(row[0])
                _, py, sim, brd = c.check([small])[0]
                print(f"\nFAIL after {passed} passes ({where})")
                print(f"  smallest program: a={small['a']:#010x} b={small['b']:#010x} ops={small['ops']}")
                print(f"  python={show(py)} sim={show(sim)} board={show(brd) if a.port else 'not run'}")
                sys.exit(1)
            passed += 1
        print(f"round {r + 1}/{a.rounds}: {passed} PASS, {failed} mismatch ({where})")

if __name__ == "__main__":
    main()
