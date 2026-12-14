import contextlib
import io
import json
import os
import random
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import bio_check


class TestSignedAndAluReference(unittest.TestCase):
    def test_ops_keys_and_per_program(self):
        self.assertEqual(
            list(bio_check.OPS.keys()),
            ["add", "sub", "xor", "or", "and", "sll", "srl", "sra", "slt", "sltu", "mul"],
        )
        self.assertEqual(bio_check.PER_PROGRAM, 6)
        self.assertEqual(bio_check.M, 0xFFFFFFFF)

    def test_signed_boundaries(self):
        self.assertEqual(bio_check.signed(0), 0)
        self.assertEqual(bio_check.signed(0x7FFFFFFF), 0x7FFFFFFF)
        self.assertEqual(bio_check.signed(0x80000000), -0x80000000)
        self.assertEqual(bio_check.signed(0x80000001), -0x7FFFFFFF)
        self.assertEqual(bio_check.signed(0xFFFFFFFF), -1)

    def test_add_sub_32bit_wrap(self):
        self.assertEqual(bio_check.expected({"a": 0xFFFFFFFF, "b": 1, "ops": ["add"]}), 0)
        self.assertEqual(bio_check.expected({"a": 0x7FFFFFFF, "b": 1, "ops": ["add"]}), 0x80000000)
        self.assertEqual(bio_check.expected({"a": 0, "b": 1, "ops": ["sub"]}), 0xFFFFFFFF)
        self.assertEqual(bio_check.expected({"a": 0x80000000, "b": 1, "ops": ["sub"]}), 0x7FFFFFFF)
        self.assertEqual(bio_check.expected({"a": 0x12345678, "b": 0x12345678, "ops": ["sub"]}), 0)

    def test_bitwise_and_repro_constants(self):
        self.assertEqual(
            bio_check.expected({"a": 0x2C4A3698, "b": 0x5DFBD3D1, "ops": ["xor"]}),
            0x71B1E549,
        )
        self.assertEqual(
            bio_check.expected({"a": 0x11111111, "b": 0x5DFBD3D1, "ops": ["xor"]}),
            0x4CEAC2C0,
        )
        self.assertEqual(
            bio_check.expected({"a": 0xF0F00F0F, "b": 0x0FF0F00F, "ops": ["or"]}),
            0xFFF0FF0F,
        )
        self.assertEqual(
            bio_check.expected({"a": 0xF0F00F0F, "b": 0x0FF0F00F, "ops": ["and"]}),
            0x00F0000F,
        )

    def test_shift_masking_and_sra_sign_extension(self):
        # sll masks shift count by b & 31 and truncates to 32 bits
        self.assertEqual(bio_check.expected({"a": 1, "b": 32, "ops": ["sll"]}), 1)
        self.assertEqual(bio_check.expected({"a": 1, "b": 33, "ops": ["sll"]}), 2)
        self.assertEqual(bio_check.expected({"a": 1, "b": 0xFFFFFFFF, "ops": ["sll"]}), 0x80000000)
        self.assertEqual(bio_check.expected({"a": 0x80000001, "b": 1, "ops": ["sll"]}), 2)

        # srl performs logical zero-fill and masks shift count by b & 31
        self.assertEqual(bio_check.expected({"a": 0x80000000, "b": 1, "ops": ["srl"]}), 0x40000000)
        self.assertEqual(bio_check.expected({"a": 0x80000000, "b": 32, "ops": ["srl"]}), 0x80000000)
        self.assertEqual(bio_check.expected({"a": 0xFFFFFFFF, "b": 31, "ops": ["srl"]}), 1)

        # sra sign-extends when bit 31 is 1 and zero-fills when bit 31 is 0
        self.assertEqual(bio_check.expected({"a": 0x80000000, "b": 1, "ops": ["sra"]}), 0xC0000000)
        self.assertEqual(bio_check.expected({"a": 0x80000000, "b": 31, "ops": ["sra"]}), 0xFFFFFFFF)
        self.assertEqual(bio_check.expected({"a": 0x80000000, "b": 32, "ops": ["sra"]}), 0x80000000)
        self.assertEqual(bio_check.expected({"a": 0x7FFFFFFF, "b": 1, "ops": ["sra"]}), 0x3FFFFFFF)

    def test_slt_and_sltu_boundaries(self):
        self.assertEqual(bio_check.expected({"a": 0x80000000, "b": 0x7FFFFFFF, "ops": ["slt"]}), 1)
        self.assertEqual(bio_check.expected({"a": 0x7FFFFFFF, "b": 0x80000000, "ops": ["slt"]}), 0)
        self.assertEqual(bio_check.expected({"a": 0xFFFFFFFF, "b": 0, "ops": ["slt"]}), 1)
        self.assertEqual(bio_check.expected({"a": 0x12345678, "b": 0x12345678, "ops": ["slt"]}), 0)

        self.assertEqual(bio_check.expected({"a": 0x80000000, "b": 0x7FFFFFFF, "ops": ["sltu"]}), 0)
        self.assertEqual(bio_check.expected({"a": 0x7FFFFFFF, "b": 0x80000000, "ops": ["sltu"]}), 1)
        self.assertEqual(bio_check.expected({"a": 0xFFFFFFFF, "b": 0, "ops": ["sltu"]}), 0)
        self.assertEqual(bio_check.expected({"a": 0, "b": 0xFFFFFFFF, "ops": ["sltu"]}), 1)
        self.assertEqual(bio_check.expected({"a": 0x12345678, "b": 0x12345678, "ops": ["sltu"]}), 0)

    def test_mul_low_32_bits(self):
        self.assertEqual(bio_check.expected({"a": 0x10000, "b": 0x10000, "ops": ["mul"]}), 0)
        self.assertEqual(bio_check.expected({"a": 0xFFFFFFFF, "b": 0xFFFFFFFF, "ops": ["mul"]}), 1)
        self.assertEqual(
            bio_check.expected({"a": 0x12345678, "b": 0x9ABCDEF0, "ops": ["mul"]}),
            0x242D2080,
        )

    def test_expected_intermediate_32bit_masking(self):
        # (0xFFFFFFFF + 2) & 0xFFFFFFFF == 1; 1 >> 2 == 0 (unmasked would yield 0x40000000)
        self.assertEqual(
            bio_check.expected({"a": 0xFFFFFFFF, "b": 2, "ops": ["add", "srl"]}),
            0,
        )
        # (0x7FFFFFFF + 1) & 0xFFFFFFFF == 0x80000000; signed(0x80000000) < 1 == 1
        self.assertEqual(
            bio_check.expected({"a": 0x7FFFFFFF, "b": 1, "ops": ["add", "slt"]}),
            1,
        )


class TestProgramGenerationAndCSource(unittest.TestCase):
    def test_make_test_determinism_and_bounds(self):
        rng_a = random.Random(1)
        rng_b = random.Random(1)
        tests_a = [bio_check.make_test(rng_a) for _ in range(30)]
        tests_b = [bio_check.make_test(rng_b) for _ in range(30)]
        self.assertEqual(tests_a, tests_b)
        for t in tests_a:
            self.assertGreaterEqual(t["a"], 0)
            self.assertLessEqual(t["a"], 0xFFFFFFFF)
            self.assertGreaterEqual(t["b"], 0)
            self.assertLessEqual(t["b"], 0xFFFFFFFF)
            self.assertGreaterEqual(len(t["ops"]), 1)
            self.assertLessEqual(len(t["ops"]), 8)
            for op in t["ops"]:
                self.assertIn(op, bio_check.OPS)

    def test_make_test_covers_all_ops_over_200_tests(self):
        rng = random.Random(1)
        seen = set()
        for _ in range(200):
            seen.update(bio_check.make_test(rng)["ops"])
        self.assertEqual(seen, set(bio_check.OPS.keys()))

    def test_marker_encoding(self):
        self.assertEqual(bio_check.marker(0, 0), 0xB1000000)
        self.assertEqual(bio_check.marker(1, 5), 0xB1000105)
        self.assertEqual(bio_check.marker(0xFFFF, 5), 0xB1FFFF05)

    def test_c_source_emission(self):
        tests = [
            {"a": 0x2C4A3698, "b": 0x5DFBD3D1, "ops": ["xor", "add"]},
            {"a": 0x0, "b": 0x1, "ops": ["sub"]},
        ]
        src = bio_check.c_source(tests, run=1)
        expected_src = (
            '#include <stdint.h>\n'
            '#include "bio.h"\n\n'
            'void main(void) {\n'
            '    push_fifo0(0xb1000100u);\n'
            '    __asm__ volatile (\n'
            '        "li t0, 0x2c4a3698\\n"\n'
            '        "li t1, 0x5dfbd3d1\\n"\n'
            '        "xor t0, t0, t1\\n"\n'
            '        "add t0, t0, t1\\n"\n'
            '        "mv x16, t0\\n"\n'
            '        : : : "t0", "t1", "memory");\n'
            '    push_fifo0(0xb1000101u);\n'
            '    __asm__ volatile (\n'
            '        "li t0, 0x0\\n"\n'
            '        "li t1, 0x1\\n"\n'
            '        "sub t0, t0, t1\\n"\n'
            '        "mv x16, t0\\n"\n'
            '        : : : "t0", "t1", "memory");\n'
            '    while (1) {}\n'
            '}\n'
        )
        self.assertEqual(src, expected_src)


class TestOutputParsingAndRunners(unittest.TestCase):
    def test_answers_normal_and_noise(self):
        words = [
            0xDEADBEEF,
            bio_check.marker(3, 0),
            0x11111111,
            0x99999999,
            bio_check.marker(3, 1),
            0x22222222,
        ]
        self.assertEqual(bio_check.answers(words, 2, 3), [0x11111111, 0x22222222])

    def test_answers_missing_last_element_and_empty(self):
        self.assertEqual(bio_check.answers([bio_check.marker(1, 0), 0xAAAAAAAA], 2, 1), [0xAAAAAAAA, None])
        self.assertEqual(bio_check.answers([bio_check.marker(1, 0)], 1, 1), [None])
        self.assertEqual(bio_check.answers([], 3, 1), [None, None, None])

    def test_show(self):
        self.assertEqual(bio_check.show(None), "none")
        self.assertEqual(bio_check.show(0), "00000000")
        self.assertEqual(bio_check.show(0x71B1E549), "71b1e549")

    def test_build_success_and_stale_bin_unlink(self):
        tests = [{"a": 0x1, "b": 0x2, "ops": ["add"]}]
        with tempfile.TemporaryDirectory() as tmp:
            old_cwd = Path.cwd()
            try:
                os.chdir(tmp)
                chk_dir = Path("sw/chk")
                chk_dir.mkdir(parents=True)
                bin_path = chk_dir / "chk.bin"
                bin_path.write_bytes(b"stale")

                observed_bin_exists_at_run = []

                def fake_run(cmd, cwd=None, capture_output=False, text=False):
                    observed_bin_exists_at_run.append(bin_path.exists())
                    bin_path.write_bytes(b"fresh")
                    return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

                with mock.patch("bio_check.subprocess.run", side_effect=fake_run) as mock_run:
                    bio_check.build(tests, run=1)

                self.assertEqual(observed_bin_exists_at_run, [False])
                self.assertEqual(Path("sw/chk/main.c").read_text(), bio_check.c_source(tests, 1))
                mock_run.assert_called_once_with(
                    [sys.executable, "-m", "ziglang", "build", "-Dmodule=chk", "-Demit-listing=false"],
                    cwd="sw",
                    capture_output=True,
                    text=True,
                )
            finally:
                os.chdir(old_cwd)

    def test_build_failure_nonzero_or_missing_bin(self):
        tests = [{"a": 0x1, "b": 0x2, "ops": ["add"]}]
        with tempfile.TemporaryDirectory() as tmp:
            old_cwd = Path.cwd()
            try:
                os.chdir(tmp)
                fail_proc = subprocess.CompletedProcess([], 2, stdout="out", stderr="err")
                with mock.patch("bio_check.subprocess.run", return_value=fail_proc):
                    with self.assertRaises(SystemExit) as ctx:
                        bio_check.build(tests, run=1)
                self.assertIn("BUILD FAILED", str(ctx.exception))
                self.assertIn("err", str(ctx.exception))

                ok_no_bin = subprocess.CompletedProcess([], 0, stdout="ok", stderr="")
                with mock.patch("bio_check.subprocess.run", return_value=ok_no_bin):
                    with self.assertRaises(SystemExit) as ctx2:
                        bio_check.build(tests, run=1)
                self.assertIn("BUILD FAILED", str(ctx2.exception))
            finally:
                os.chdir(old_cwd)

    def test_run_sim_schema_parsing_and_empty_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_cwd = Path.cwd()
            try:
                os.chdir(tmp)
                Path("configs").mkdir()
                sim_stdout = (
                    "boot\n"
                    "[fifo_drain] [0] = 0xb1000100\n"
                    "[fifo_drain] [1] = 0x71B1E549\n"
                )
                ok_proc = subprocess.CompletedProcess([], 0, stdout=sim_stdout, stderr="")
                with mock.patch("bio_check.subprocess.run", return_value=ok_proc) as mock_run:
                    ans = bio_check.run_sim(n=1, run=1, simcmd="custom_sim")

                self.assertEqual(ans, [0x71B1E549])
                mock_run.assert_called_once_with(
                    ["custom_sim", "configs/chk.jsonc"],
                    capture_output=True,
                    text=True,
                    timeout=300,
                )
                cfg = json.loads(Path("configs/chk.jsonc").read_text())
                self.assertEqual(cfg["fclk_mhz"], 700)
                self.assertEqual(
                    cfg["commands"],
                    [
                        {"cmd": "load", "core": 0, "bin": "sw/chk/chk.bin"},
                        {"cmd": "start", "cores": [0]},
                        *[{"cmd": "run", "cycles": 5000}, {"cmd": "fifo_drain", "bank": 0}] * 6,
                    ],
                )

                empty_proc = subprocess.CompletedProcess([], 0, stdout="no fifo lines\n", stderr="")
                with mock.patch("bio_check.subprocess.run", return_value=empty_proc):
                    with self.assertRaises(SystemExit) as ctx:
                        bio_check.run_sim(n=1, run=1, simcmd="custom_sim")
                self.assertIn("NO SIMULATOR OUTPUT", str(ctx.exception))
            finally:
                os.chdir(old_cwd)

    def _make_fake_serial_module(self, response_bytes, recorder):
        class FakeSerial:
            def __init__(self, port, baudrate, timeout=1):
                recorder["port"] = port
                recorder["baudrate"] = baudrate
                recorder["timeout"] = timeout
                self._buf = response_bytes

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def reset_input_buffer(self):
                recorder["reset"] = True

            def write(self, data):
                recorder["written"] = data

            @property
            def in_waiting(self):
                return len(self._buf)

            def read(self, n):
                chunk, self._buf = self._buf[:n], self._buf[n:]
                return chunk

        mod = types.ModuleType("serial")
        mod.Serial = FakeSerial
        return mod

    def test_run_board_upload_fail_success_and_reject_uppercase(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_cwd = Path.cwd()
            try:
                os.chdir(tmp)
                recorder = {}
                fake_serial = self._make_fake_serial_module(b"b1000100\n71b1e549\nOK\n", recorder)
                fail_upload = subprocess.CompletedProcess([], 1, stdout="", stderr="usb err")
                with mock.patch.dict(sys.modules, {"serial": fake_serial}):
                    with mock.patch("bio_check.subprocess.run", return_value=fail_upload):
                        with self.assertRaises(SystemExit) as ctx:
                            bio_check.run_board(1, 1, "COM99")
                self.assertIn("UPLOAD FAILED", str(ctx.exception))

                ok_upload = subprocess.CompletedProcess([], 0, stdout="uploaded", stderr="")
                with mock.patch.dict(sys.modules, {"serial": fake_serial}):
                    with mock.patch("bio_check.subprocess.run", return_value=ok_upload) as mock_run:
                        ans = bio_check.run_board(1, 1, "COM99")
                self.assertEqual(ans, [0x71B1E549])
                mock_run.assert_called_once_with(
                    ["bio-loader", "--port", "COM99", "--code", "sw/chk/chk.bin"],
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
                self.assertEqual(recorder["port"], "COM99")
                self.assertEqual(recorder["baudrate"], 1_000_000)
                self.assertTrue(recorder["reset"])
                self.assertEqual(recorder["written"], b"bio rx 16 1\n")

                # Uppercase hex is rejected by r"^\s*([0-9a-f]{8})\s*$"
                fake_upper = self._make_fake_serial_module(b"B1000100\n71B1E549\nOK\n", {})
                with mock.patch.dict(sys.modules, {"serial": fake_upper}):
                    with mock.patch("bio_check.subprocess.run", return_value=ok_upload):
                        with self.assertRaises(SystemExit) as ctx_upper:
                            bio_check.run_board(1, 1, "COM99")
                self.assertIn("NO BOARD OUTPUT", str(ctx_upper.exception))

                # Empty output exits
                fake_empty = self._make_fake_serial_module(b"OK\n", {})
                with mock.patch.dict(sys.modules, {"serial": fake_empty}):
                    with mock.patch("bio_check.subprocess.run", return_value=ok_upload):
                        with self.assertRaises(SystemExit) as ctx_empty:
                            bio_check.run_board(1, 1, "COM99")
                self.assertIn("NO BOARD OUTPUT", str(ctx_empty.exception))
            finally:
                os.chdir(old_cwd)


class TestCheckerAndShrinking(unittest.TestCase):
    def test_check_run_increment_and_wraparound(self):
        args = types.SimpleNamespace(sim="build/bio_sim", port=None)
        checker = bio_check.Checker(args)
        tests = [{"a": 0x2C4A3698, "b": 0x5DFBD3D1, "ops": ["xor"]}]

        with mock.patch("bio_check.build") as m_build, \
             mock.patch("bio_check.run_sim", return_value=[0x71B1E549]) as m_sim, \
             mock.patch("bio_check.run_board") as m_brd:
            rows = checker.check(tests)
            self.assertEqual(checker.run, 1)
            m_build.assert_called_once_with(tests, 1)
            m_sim.assert_called_once_with(1, 1, "build/bio_sim")
            m_brd.assert_not_called()
            self.assertEqual(rows, [(tests[0], 0x71B1E549, 0x71B1E549, None)])

            checker.run = 65535
            checker.check(tests)
            self.assertEqual(checker.run, 0)
            m_build.assert_called_with(tests, 0)
            m_sim.assert_called_with(1, 0, "build/bio_sim")

    def test_check_with_port_invokes_run_board_and_populates_board_column(self):
        args = types.SimpleNamespace(sim="build/bio_sim", port="COM99")
        checker = bio_check.Checker(args)
        tests = [
            {"a": 0x2C4A3698, "b": 0x5DFBD3D1, "ops": ["xor"]},
            {"a": 0x11111111, "b": 0x5DFBD3D1, "ops": ["xor"]},
        ]

        with mock.patch("bio_check.build") as m_build, \
             mock.patch("bio_check.run_sim", return_value=[0xDEAD0000, 0x4CEAC2C0]) as m_sim, \
             mock.patch("bio_check.run_board", return_value=[0x71B1E549, 0x4CEAC2C0]) as m_brd:
            rows = checker.check(tests)

        self.assertEqual(checker.run, 1)
        m_build.assert_called_once_with(tests, 1)
        m_sim.assert_called_once_with(2, 1, "build/bio_sim")
        m_brd.assert_called_once_with(2, 1, "COM99")
        self.assertEqual(
            rows,
            [
                (tests[0], 0x71B1E549, 0xDEAD0000, 0x71B1E549),
                (tests[1], 0x4CEAC2C0, 0x4CEAC2C0, 0x4CEAC2C0),
            ],
        )

    def test_bad_port_none_vs_port_set(self):
        t = {"a": 1, "b": 2, "ops": ["add"]}
        c_sim = bio_check.Checker(types.SimpleNamespace(sim="sim", port=None))
        self.assertFalse(c_sim.bad((t, 3, 3, None)))
        self.assertFalse(c_sim.bad((t, 3, 3, 999)))
        self.assertTrue(c_sim.bad((t, 3, 4, None)))
        self.assertTrue(c_sim.bad((t, 3, None, None)))

        c_brd = bio_check.Checker(types.SimpleNamespace(sim="sim", port="COM99"))
        self.assertFalse(c_brd.bad((t, 3, 3, 3)))
        self.assertTrue(c_brd.bad((t, 3, 3, 4)))
        self.assertTrue(c_brd.bad((t, 3, 3, None)))
        self.assertTrue(c_brd.bad((t, 3, 4, 3)))

    def test_shrink_reduces_single_op_without_mutating_input(self):
        checker = bio_check.Checker(types.SimpleNamespace(sim="sim", port=None))

        def fake_check(tests):
            t = tests[0]
            py = bio_check.expected(t)
            sim = py ^ 1 if "xor" in t["ops"] else py
            return [(t, py, sim, None)]

        for ops in (
            ["xor", "add", "sub", "mul"],
            ["add", "xor", "sub", "mul"],
            ["add", "sub", "mul", "xor"],
        ):
            orig = {"a": 0x12345678, "b": 0x9ABCDEF0, "ops": list(ops)}
            snapshot = list(ops)
            with mock.patch.object(checker, "check", side_effect=fake_check):
                small = checker.shrink(orig)
            self.assertEqual(small, {"a": 0x12345678, "b": 0x9ABCDEF0, "ops": ["xor"]})
            self.assertEqual(orig["ops"], snapshot)

    def test_shrink_stops_at_two_op_interaction_failure(self):
        checker = bio_check.Checker(types.SimpleNamespace(sim="sim", port=None))
        orig = {"a": 10, "b": 20, "ops": ["add", "xor", "sub", "or", "mul"]}

        def fake_check(tests):
            t = tests[0]
            py = bio_check.expected(t)
            sim = py ^ 0xFF if ("xor" in t["ops"] and "or" in t["ops"]) else py
            return [(t, py, sim, None)]

        with mock.patch.object(checker, "check", side_effect=fake_check):
            small = checker.shrink(orig)
        self.assertEqual(small["ops"], ["xor", "or"])
        self.assertEqual(orig["ops"], ["add", "xor", "sub", "or", "mul"])

    def test_shrink_single_op_performs_zero_extra_checks(self):
        checker = bio_check.Checker(types.SimpleNamespace(sim="sim", port=None))
        orig = {"a": 1, "b": 2, "ops": ["xor"]}
        with mock.patch.object(checker, "check") as m_check:
            small = checker.shrink(orig)
        self.assertEqual(small, orig)
        m_check.assert_not_called()


class TestMainCli(unittest.TestCase):
    def test_main_repro(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_cwd = Path.cwd()
            try:
                os.chdir(tmp)
                Path("configs").mkdir()

                def fake_sim_run(cmd, capture_output=False, text=False, timeout=None):
                    src = Path("sw/chk/main.c").read_text()
                    if "0x2c4a3698" in src:
                        out = "[fifo_drain] [0] = 0xb1000100\n[fifo_drain] [1] = 0xdead0000\n"
                    else:
                        out = "[fifo_drain] [0] = 0xb1000200\n[fifo_drain] [1] = 0x4ceac2c0\n"
                    return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")

                def fake_build(tests, run):
                    Path("sw/chk").mkdir(parents=True, exist_ok=True)
                    Path("sw/chk/main.c").write_text(bio_check.c_source(tests, run))

                buf = io.StringIO()
                with mock.patch("bio_check.build", side_effect=fake_build), \
                     mock.patch("bio_check.subprocess.run", side_effect=fake_sim_run), \
                     mock.patch.object(sys, "argv", ["bio_check.py", "--repro"]), \
                     contextlib.redirect_stdout(buf):
                    bio_check.main()

                out = buf.getvalue()
                self.assertIn("FAILING: a=0x2c4a3698 python=71b1e549 sim=dead0000 board=not run", out)
                self.assertIn("CONTROL: a=0x11111111 python=4ceac2c0 sim=4ceac2c0 board=not run", out)
            finally:
                os.chdir(old_cwd)

    def test_main_rounds_keep_going(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_cwd = Path.cwd()
            try:
                os.chdir(tmp)
                current_tests = []

                def fake_build(tests, run):
                    current_tests.clear()
                    current_tests.extend(tests)

                def fake_run_sim(n, run, simcmd):
                    # Introduce a deterministic mismatch on round 1 test 0 and round 2 test 5
                    res = []
                    for idx, t in enumerate(current_tests):
                        val = bio_check.expected(t)
                        if (run == 1 and idx == 0) or (run == 2 and idx == 5):
                            val ^= 0x1
                        res.append(val)
                    return res

                buf = io.StringIO()
                with mock.patch("bio_check.build", side_effect=fake_build), \
                     mock.patch("bio_check.run_sim", side_effect=fake_run_sim), \
                     mock.patch.object(sys, "argv", ["bio_check.py", "--rounds", "2", "--seed", "1", "--keep-going"]), \
                     contextlib.redirect_stdout(buf):
                    bio_check.main()

                out = buf.getvalue()
                self.assertIn("round 1/2: 5 PASS, 1 mismatch (sim only)", out)
                self.assertIn("round 2/2: 10 PASS, 2 mismatch (sim only)", out)
            finally:
                os.chdir(old_cwd)

    def test_main_rounds_exits_1_after_shrinking(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_cwd = Path.cwd()
            try:
                os.chdir(tmp)
                current_tests = []

                def fake_build(tests, run):
                    current_tests.clear()
                    current_tests.extend(tests)

                def fake_run_sim(n, run, simcmd):
                    res = []
                    for t in current_tests:
                        val = bio_check.expected(t)
                        if "xor" in t["ops"]:
                            val ^= 0x1
                        res.append(val)
                    return res

                buf = io.StringIO()
                with mock.patch("bio_check.build", side_effect=fake_build), \
                     mock.patch("bio_check.run_sim", side_effect=fake_run_sim), \
                     mock.patch.object(sys, "argv", ["bio_check.py", "--rounds", "2", "--seed", "1"]), \
                     contextlib.redirect_stdout(buf):
                    with self.assertRaises(SystemExit) as ctx:
                        bio_check.main()

                self.assertEqual(ctx.exception.code, 1)
                out = buf.getvalue()
                self.assertIn("FAIL after ", out)
                self.assertIn("smallest program:", out)
                self.assertIn("ops=['xor']", out)
            finally:
                os.chdir(old_cwd)

    def test_main_repro_with_port(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_cwd = Path.cwd()
            try:
                os.chdir(tmp)
                buf = io.StringIO()
                with mock.patch("bio_check.build") as m_build, \
                     mock.patch("bio_check.run_sim", side_effect=[[0xDEAD0000], [0x4CEAC2C0]]) as m_sim, \
                     mock.patch("bio_check.run_board", side_effect=[[0x71B1E549], [0x4CEAC2C0]]) as m_brd, \
                     mock.patch.object(sys, "argv", ["bio_check.py", "--repro", "--port", "COM99"]), \
                     contextlib.redirect_stdout(buf):
                    bio_check.main()

                out = buf.getvalue()
                self.assertEqual(m_build.call_count, 2)
                self.assertEqual(m_sim.call_args_list, [mock.call(1, 1, "build/bio_sim"), mock.call(1, 2, "build/bio_sim")])
                self.assertEqual(m_brd.call_args_list, [mock.call(1, 1, "COM99"), mock.call(1, 2, "COM99")])
                self.assertIn("FAILING: a=0x2c4a3698 python=71b1e549 sim=dead0000 board=71b1e549", out)
                self.assertIn("CONTROL: a=0x11111111 python=4ceac2c0 sim=4ceac2c0 board=4ceac2c0", out)
            finally:
                os.chdir(old_cwd)

    def test_main_rounds_with_port_prints_sim_plus_board(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_cwd = Path.cwd()
            try:
                os.chdir(tmp)
                current_tests = []

                def fake_build(tests, run):
                    current_tests.clear()
                    current_tests.extend(tests)

                def fake_expected_list(n, run, target):
                    return [bio_check.expected(t) for t in current_tests]

                buf = io.StringIO()
                with mock.patch("bio_check.build", side_effect=fake_build), \
                     mock.patch("bio_check.run_sim", side_effect=fake_expected_list) as m_sim, \
                     mock.patch("bio_check.run_board", side_effect=fake_expected_list) as m_brd, \
                     mock.patch.object(sys, "argv", ["bio_check.py", "--rounds", "1", "--seed", "1", "--port", "COM99"]), \
                     contextlib.redirect_stdout(buf):
                    bio_check.main()

                out = buf.getvalue()
                m_sim.assert_called_once_with(6, 1, "build/bio_sim")
                m_brd.assert_called_once_with(6, 1, "COM99")
                self.assertIn("round 1/1: 6 PASS, 0 mismatch (sim + board)", out)
            finally:
                os.chdir(old_cwd)

    def test_main_rounds_with_port_board_mismatch_exits_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_cwd = Path.cwd()
            try:
                os.chdir(tmp)
                current_tests = []

                def fake_build(tests, run):
                    current_tests.clear()
                    current_tests.extend(tests)

                def fake_sim(n, run, simcmd):
                    return [bio_check.expected(t) for t in current_tests]

                def fake_board(n, run, port):
                    return [
                        bio_check.expected(t) ^ (0x1 if "xor" in t["ops"] else 0)
                        for t in current_tests
                    ]

                buf = io.StringIO()
                with mock.patch("bio_check.build", side_effect=fake_build), \
                     mock.patch("bio_check.run_sim", side_effect=fake_sim), \
                     mock.patch("bio_check.run_board", side_effect=fake_board), \
                     mock.patch.object(sys, "argv", ["bio_check.py", "--rounds", "2", "--seed", "1", "--port", "COM99"]), \
                     contextlib.redirect_stdout(buf):
                    with self.assertRaises(SystemExit) as ctx:
                        bio_check.main()

                self.assertEqual(ctx.exception.code, 1)
                out = buf.getvalue()
                self.assertIn("FAIL after ", out)
                self.assertIn("(sim + board)", out)
                self.assertIn("ops=['xor']", out)
                self.assertNotIn("board=not run", out)
            finally:
                os.chdir(old_cwd)


if __name__ == "__main__":
    unittest.main()
