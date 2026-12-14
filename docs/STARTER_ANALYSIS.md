# Starter Analysis: `bio_check.py` & `BIO Check: Team Guide`

> **Reference Notice**: `bio_check.py` in this repository is a verbatim copy of `C:\Users\HARMAN SAINI\Downloads\bio_check.py` (SHA256 `C4C472194E12E33902346278E6A732BCE9ED770D5036486DEA39BFFD5852AD84`). The source guide `BIO_Check_Team_Guide.docx` (`C:\Users\HARMAN SAINI\Downloads\BIO_Check_Team_Guide.docx`, SHA256 `2C0AE4BD381BBD9C61022A8C37671A27B92DE35B50F5136B624AD37C836D4DF6`) is referenced externally from `Downloads` pending user confirmation on whether to commit the `.docx` file to the repository.

---

## 1. `bio_check.py` Technical Architecture

`bio_check.py` (155 lines) is a differential verifier for the Baochip-1x BIO cores. It generates random or targeted 32-bit integer RISC-V instruction sequences, compiles them into a bare-metal BIO binary using `ziglang`, runs the binary in `bio-sim` (and optionally on a physical Dabao board), compares all outputs against a Python 32-bit reference model, and minimizes failing instruction sequences.

### 1.1 Supported 32-bit Integer ALU Operations (`OPS`, lines 13–20)
All operations wrap to 32 bits via `M = 0xFFFFFFFF`, with `signed(x)` sign-extending bit 31 (`x - (1 << 32) if x & 0x80000000 else x`):

| Operation | Python Reference Semantics |
|---|---|
| `add` | `(a + b) & M` |
| `sub` | `(a - b) & M` |
| `xor` | `(a ^ b) & M` |
| `or` | `(a \| b) & M` |
| `and` | `(a & b) & M` |
| `sll` | `(a << (b & 31)) & M` |
| `srl` | `(a >> (b & 31)) & M` |
| `sra` | `(signed(a) >> (b & 31)) & M` |
| `slt` | `int(signed(a) < signed(b))` |
| `sltu` | `int(a < b)` |
| `mul` | `(a * b) & M` |

### 1.2 CLI Flags (`main()`, lines 119–127)
- `--rounds <int>` (default `5`): Number of batch compilations; each batch packs `PER_PROGRAM = 6` tests.
- `--seed <int>` (default `1`): PRNG seed passed to `random.Random(a.seed)`.
- `--port <str>` (optional): Serial port for physical Dabao board execution; omitted runs simulator-only.
- `--sim <str>` (default `"build/bio_sim"`): Simulator binary or wrapper command (e.g., `./container-run`).
- `--keep-going`: Counts all mismatches across all rounds instead of stopping and shrinking on the first failure.
- `--repro`: Runs two 1-instruction `["xor"]` programs with `b = 0x5DFBD3D1`:
  - `FAILING`: `a = 0x2C4A3698`
  - `CONTROL`: `a = 0x11111111`

### 1.3 Program Generation, FIFO0 Markers & Zig Build (`make_test`, `c_source`, `build`)
- `make_test(rng)` (lines 23–25): Generates random 32-bit `a`, random 32-bit `b`, and a list of `1..8` random ops from `OPS`.
- `expected(t)` (lines 27–31): Initializes `acc = t["a"]` and applies `acc = OPS[op](acc, t["b"]) & M` sequentially.
- `marker(run, i)` (line 33): Computes `0xB1000000 | (run << 8) | i`, where `run = (self.run + 1) % 65536` and `i` is the sub-test index (`0..n-1`).
- `c_source(tests, run)` (lines 35–44): Emits `sw/chk/main.c` (`#include <stdint.h>`, `#include "bio.h"`). For each test `i`:
  1. Calls `push_fifo0(0xB1000000 | (run << 8) | i);` to emit the framing marker into FIFO0.
  2. Executes `__asm__ volatile` with `li t0, <a>`, `li t1, <b>`, the `<op> t0, t0, t1` sequence, and `mv x16, t0` (pushing the result to FIFO0 via register `x16`), with clobbers `"t0", "t1", "memory"`.
  3. Ends `main()` with `while (1) {}`.
- `build(tests, run)` (lines 46–53): Writes `sw/chk/main.c`, deletes any stale `sw/chk/chk.bin`, and runs `[sys.executable, "-m", "ziglang", "build", "-Dmodule=chk", "-Demit-listing=false"]` with `cwd="sw"`. Exits with `"BUILD FAILED"` on nonzero exit or missing `sw/chk/chk.bin`.

### 1.4 Differential Runners & Output Extraction (`run_sim`, `run_board`, `answers`)
- `answers(words, n, run)` (lines 55–62): For each sub-test `i`, searches `words` for `marker(run, i)` and extracts `words[k + 1]` (or `None` if absent).
- `run_sim(n, run, simcmd)` (lines 64–73): Writes `configs/chk.jsonc` (`{"fclk_mhz": 700, "commands": [...]}` loading `sw/chk/chk.bin` on core `0`, starting `[0]`, then executing 6 pairs of `run` (`5000` cycles) + `fifo_drain` (`bank: 0`)). Runs `[simcmd, "configs/chk.jsonc"]` (`timeout=300`) and parses `r"\[fifo_drain\]\s+\[\d+\] = 0x([0-9a-fA-F]{8})"`. Exits `"NO SIMULATOR OUTPUT"` if no words are matched.
- `run_board(n, run, port)` (lines 75–92): Uploads `sw/chk/chk.bin` via `bio-loader --port <port> --code sw/chk/chk.bin` (`timeout=120`), opens `serial.Serial(port, 1_000_000, timeout=1)`, clears the input buffer, sends `b"bio rx 16 1\n"`, reads for up to `8` seconds until `^OK\s*$` appears, and parses 8-hex-digit lowercase lines (`r"^\s*([0-9a-f]{8})\s*$"`). Exits `"NO BOARD OUTPUT"` with raw text if empty.

### 1.5 Mismatch Detection & Shrinking (`Checker`)
- `Checker.bad(row)` (lines 103–105): Returns `True` if `sim != py` or (`self.a.port is not None and brd != py`).
- `Checker.shrink(test)` (lines 106–115): Greedy single-instruction reducer. Iterates index `i` from `0` while `len(test["ops"]) > 1`; removes `ops[i]`, re-runs `self.check([trial])`, keeps the shorter sequence and resets `i = 0` if `bad(...)` remains true, otherwise advances `i += 1`. Stops at a minimal failing instruction list (note: does not shrink `a` or `b` operands).

---

## 2. `BIO Check: Team Guide` Summary

### 2.1 Observed Baseline (Simulator Only)
- **Test environment**: Linux (Ubuntu 24.04), Verilator `5.020`, Zig `0.15.2`, `bio-sim` commit `7e9c961` (tested 14 December 2026).
- **`--rounds 50 --seed 1 --keep-going`**: `271` passes, `29` mismatches.
- **Deterministic `--repro` case**: `0x2c4a3698 XOR 0x5dfbd3d1`:
  - Python reference: `71b1e549`
  - `bio-sim`: `2c4a3549`
  - Control (`a = 0x11111111 XOR 0x5dfbd3d1`): passes.
- **Unproven items**: Board code is completely untested; root cause is unproven (could be chip RTL, simulator, or build toolchain); not all 29 mismatches are necessarily explained by one cause.

### 2.2 Unproven Lead Hypothesis & Claim Guardrails
- **Lead hypothesis**: The `li` pseudo-instruction lowers to `lui` where instruction bits `19:15` equal `20` (`x20`). Documented BIO errata warn that bits `19:15` can be misread as a register index (`x16..x19` are documented). Register `x20` is the BIO wait-for-clock-tick register; a working hypothesis is an unintended wait disturbing instruction fetch.
- **Strict claim guardrail**: This is an **unproven guess, not proof**. Do **NOT** claim a silicon bug unless reproduced on physical hardware and confirmed by the chip developers. Approved wording for the simulator finding alone: *"We found a reproducible mismatch in the simulator that our reading of the documented errata does not cover."*

### 2.3 Board Integration (`xous-core` `bio.rs`) & Endurance Caution
- **Required 1-line `xous-core` edit**: In `apps-dabao/dabao-console/src/cmds/bio.rs` inside the `"rx"` block, immediately after `let dat =`, replace `log::info!` with:
  ```rust
  writeln!(ret, "{:08x}", dat).ok();
  ```
  Build with `cargo xtask dabao dabao-console` and install `bio-loader` via `pipx install git+https://github.com/baochip/bio-loader.git`.
- **Board endurance caution**: Every `run_board` call invokes `bio-loader`, which writes to the chip's storage. Avoid long unattended loops (do not leave board runs looping for hours).

### 2.4 Schedule, Freeze & Deadlines (IST)
- **Fallback (Tue 15 Dec, 12:00 IST)**: If the physical board still returns nothing by Tuesday noon IST, prepare and submit the simulator version labeled plainly as `"not tested on hardware"`.
- **Feature freeze (Tue 15 Dec, 18:00 IST)**: No new features after Tuesday 18:00 IST (fixes, logs, documentation, and video only).
- **Hard submission deadline**: Tuesday 15 Dec, 21:00 US Eastern (**Wednesday 16 Dec, 07:30 IST**).

---

## 3. Design Gaps & Risks Identified for Phases 1–2

1. **Working-Directory Coupling**: `bio_check.py` assumes execution from inside the `bio-sim` root (`sw/chk/main.c`, `cwd="sw"`, `configs/chk.jsonc`, `build/bio_sim`), whereas `bio-sim` is external to this repository. Phase 1 must run `bio_check.py` against the external `bio-sim` tree cleanly without committing `bio-sim` here.
2. **Windows / WSL2 Split**: `bio-sim` requires POSIX build tools (`make`, `g++`, `verilator`, `zlib1g-dev`) — currently no Linux WSL2 distro is registered (`docker-desktop` only) — while COM-port access on Windows may run natively or via `usbipd-win`. Phase 1 will inspect exact installed tools before any action.
3. **Unit-Testing `Checker.shrink` Without Toolchains**: Pure functions (`make_test`, `expected`, `c_source`, `marker`, `answers`, `Checker.bad`) are directly unit-testable, while `Checker.shrink` invokes `self.check()` (calling `ziglang` + `bio-sim`). Phase 1 unit tests should verify `Checker.shrink` deterministically via a stubbed/fake `check` backend alongside real simulator verification.
4. **Board Output Format Coupling**: `run_board` matches strictly lowercase 8-hex-digit lines (`^\s*([0-9a-f]{8})\s*$`) terminated by `^OK\s*$` within 8 seconds. Any uppercase hex, log prefix, or altered prompt in `bio.rs` causes `"NO BOARD OUTPUT"`.
5. **Silent Hang / Empty Output Handling**: If a program stalls and emits zero FIFO0 words, `run_sim` calls `sys.exit("NO SIMULATOR OUTPUT")` immediately, terminating `--keep-going` early instead of recording missing words (`None`).
6. **Operand Shrinking**: `Checker.shrink` removes instructions down to `len(ops) == 1` but does not simplify `a` or `b` bit patterns.
