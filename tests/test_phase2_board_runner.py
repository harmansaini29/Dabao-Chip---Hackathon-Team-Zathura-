"""Unit tests for scripts/run_phase2_board.py (deterministic, no hardware required)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import bio_check  # noqa: E402
from scripts import run_phase2_board  # noqa: E402


class TestPhase2BoardRunner(unittest.TestCase):
    """Tests for cross-OS bridge parsing, 5x repro order, and board/sim execution."""

    def test_parse_sim_and_board_words(self) -> None:
        sim_out = "[fifo_drain] [0] = 0xB1000100\n[fifo_drain] [1] = 0x4CEAC2C0\n"
        self.assertEqual(run_phase2_board.parse_sim_words(sim_out), [0xB1000100, 0x4CEAC2C0])

        brd_out = "[console] bio rx 16 1\nb1000100\n4ceac2c0\nOK\r\n"
        self.assertEqual(run_phase2_board.parse_board_words(brd_out), [0xB1000100, 0x4CEAC2C0])

    def test_repro_matrix_runs_control_then_failing_five_times_each(self) -> None:
        calls: list[tuple[int, int, str]] = []

        def fake_wsl(tests, run, **_kwargs):
            a_val = tests[0]["a"]
            sim_ans = 0x4CEAC2C0 if a_val == 0x11111111 else 0x2C4A3549
            return [sim_ans], b"\x00\x01\x02\x03"

        def fake_board(chk_bytes, n, run, port):
            self.assertEqual(chk_bytes, b"\x00\x01\x02\x03")
            self.assertEqual(n, 1)
            self.assertEqual(port, "COM3")
            # Track order via run counter: first 5 are CONTROL, next 5 are FAILING.
            val = 0x4CEAC2C0 if len(calls) < 5 else 0x71B1E549
            calls.append((run, val, port))
            return [val], f"{bio_check.marker(run, 0):08x}\n{val:08x}\nOK\n"

        checker = run_phase2_board.BridgeChecker(
            port="COM3",
            wsl_runner=fake_wsl,
            board_runner=fake_board,
        )
        records = run_phase2_board.run_repro_matrix(checker, repeats=5)
        self.assertEqual(len(records), 10)
        self.assertEqual([r["case"] for r in records[:5]], ["CONTROL"] * 5)
        self.assertEqual([r["case"] for r in records[5:]], ["FAILING"] * 5)
        self.assertEqual([r["repeat"] for r in records[:5]], [1, 2, 3, 4, 5])
        self.assertEqual([r["repeat"] for r in records[5:]], [1, 2, 3, 4, 5])
        self.assertEqual(records[0]["board"], "4ceac2c0")
        self.assertEqual(records[5]["sim"], "2c4a3549")
        self.assertEqual(records[5]["board"], "71b1e549")
        self.assertEqual(len(checker.raw_board_logs), 10)

    def test_run_board_bin_parses_serial_output(self) -> None:
        m = bio_check.marker(7, 0)
        serial_chunks = [
            f"bio rx 16 1\n{m:08x}\n".encode("ascii"),
            b"4ceac2c0\nOK\r\n",
        ]

        class FakeSerial:
            def __init__(self, *_a, **_kw) -> None:
                self._idx = 0
                self.in_waiting = 1
                self.written: list[bytes] = []

            def __enter__(self):
                return self

            def __exit__(self, *_a) -> None:
                return None

            def reset_input_buffer(self) -> None:
                return None

            def write(self, data: bytes) -> None:
                self.written.append(data)

            def read(self, _n: int) -> bytes:
                if self._idx < len(serial_chunks):
                    out = serial_chunks[self._idx]
                    self._idx += 1
                    return out
                return b""

        fake_serial_mod = mock.MagicMock()
        fake_serial_mod.Serial.side_effect = FakeSerial

        with mock.patch.dict(sys.modules, {"serial": fake_serial_mod}), mock.patch(
            "subprocess.run",
            return_value=mock.MagicMock(returncode=0, stdout="", stderr=""),
        ) as sub_mock:
            ans, raw = run_phase2_board.run_board_bin(b"BIN", 1, 7, "COM3")

        self.assertEqual(ans, [0x4CEAC2C0])
        self.assertIn("OK", raw)
        self.assertEqual(sub_mock.call_args[0][0][0:3], ["bio-loader", "--port", "COM3"])

    def test_main_repro_writes_json_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_json = Path(tmp) / "repro.json"
            with mock.patch.object(
                run_phase2_board,
                "build_and_sim_wsl",
                side_effect=[([0x4CEAC2C0], b"A"), ([0x2C4A3549], b"B")],
            ):
                rc = run_phase2_board.main(["--repro", "--json-out", str(out_json)])
            self.assertEqual(rc, 0)
            payload = json.loads(out_json.read_text())
            self.assertEqual(len(payload["records"]), 2)
            self.assertEqual(payload["records"][0]["case"], "CONTROL")
            self.assertEqual(payload["records"][1]["case"], "FAILING")

    def test_single_session_board_client_handles_partial_and_ok_responses(self) -> None:
        m = bio_check.marker(1, 0)

        class FakeSessionSerial:
            def __init__(self, *_a, **_kw) -> None:
                self.in_waiting = 0
                self.written: list[bytes] = []
                self.responses: list[bytes] = []
                self.closed = False

            def reset_input_buffer(self) -> None:
                return None

            def read(self, _n: int) -> bytes:
                return b""

            def flush(self) -> None:
                return None

            def close(self) -> None:
                self.closed = True

            def write(self, data: bytes) -> None:
                self.written.append(data)
                joined = b"".join(self.written[-16:])
                if data.endswith(b"\n"):
                    if joined.endswith(b"bio ready\n"):
                        self.responses.extend([b"[console] bio ready\n", b"OK\n"])
                    elif joined.endswith(b"bio pad\n"):
                        self.responses.extend([b"[console] bio pad\n", b"SUCCESS\n"])
                    elif joined.endswith(b"bio echo_off\n"):
                        self.responses.extend([b"[console] bio echo_off\n", b"OK\n"])
                    elif joined.endswith(b"bio reload\n"):
                        self.responses.extend([b"[console] bio reload\n", b"BIO load successful\n"])
                    elif joined.endswith(b"bio rx 16 1\n"):
                        self.responses.extend([f"{m:08x}\n".encode(), b"4ceac2c0\n", b"OK\n"])
                    elif b"bio " in data:
                        self.responses.append(b"OK\n")

            def readline(self) -> bytes:
                return self.responses.pop(0) if self.responses else b""

        with mock.patch("scripts.run_phase2_board.time.sleep"):
            client = run_phase2_board.SingleSessionBoardClient(
                "COM4", byte_delay=0.0, serial_factory=FakeSessionSerial
            )
            vals, raw = client.run(b"\x37\x11\x00\x00", 1, 1, "COM4")
            client.close()

        self.assertEqual(vals, [0x4CEAC2C0])
        self.assertIn("4ceac2c0", raw)
        self.assertNotIn(b"bio echo_off\n", b"".join(client._ser.written))
        self.assertTrue(client._ser.closed)


if __name__ == "__main__":
    unittest.main()
