# DabaoDev BIOFuzz (BIO Check): Cumulative Architecture, Comparison & Pitch Guide

**Project:** DabaoDev BIOFuzz / BIO Check (Differential BIO Verifier — Pick 1)  
**Event:** Dabao Hackathon · Devcon 8 · Mumbai (Team Zathura)  
**License:** Apache-2.0  
**Hardware Verification Status:** Verified on **both** `bio-sim` (`7e9c961`, `ziglang==0.15.2`) **and physical Baochip-1x Dabao silicon** (`COM4`, `B0PVTG`, `Xous v0.10.2-240-g19bdc4672` — see Section 5.2).

---

## 1. Executive Summary & Pitch

- **One-line pitch:** *"Do not just trust open hardware-wallet silicon — fuzz it."*
- **Core idea in simple words:** Baochip-1x includes four 700 MHz PicoRV32 BIO co-processors and an open-source Verilator RTL simulator (`bio-sim`). BIO Check automatically generates random 32-bit RISC-V integer programs, compiles them to bare-metal BIO machine code (`ziglang==0.15.2`), runs them in `bio-sim` (and targets the physical Dabao board via `bio-loader` + `bio rx`), compares all returned `FIFO0` words against Python's 32-bit reference model, and automatically shrinks any failure down to a minimal instruction list.

---

## 2. Alignment with the Dabao Hackathon Brief & Judging Criteria

| Hackathon Direction / Criterion | How BIO Check Addresses It | Honest Gaps / Limitations |
|---|---|---|
| **Direction: `Verification`** (*"compare silicon to RTL, prove a block behaves as published, build a tool others can reuse"*) | Automates differential testing across Python oracle, `bio-sim` RTL simulation, and physical Dabao silicon with one-command `--repro` / `--repro-5x`. | Full 50-round fuzzing run on simulator only; physical silicon tested via 5× Control + 5× Failing to protect chip storage. |
| **Direction: `Tooling`** (*"a simulator improvement... tools count as cool"*) | Reusable generator, differential oracle, Windows-to-WSL2 bridge (`--single-session`), and greedy minimal-repro shrinker. | Currently shrinks instructions only, not 32-bit operand bit patterns. |
| **Criterion: `Works`** | Live `--repro` (`71b1e549` vs `2c4a3549`), 50-round run (`271 PASS / 29 mismatch`), real Dabao `CONTROL` `5/5` (`4ceac2c0`) & `FAILING` (`b1000600` + `DBG_Core0: 14`), plus passing unit tests. | Physical `FAILING` case stalls BIO Core 0 on silicon (`board=none`), requiring chip reset before Core 0 resumes. |
| **Criterion: `New`** | Open RTL + `bio-sim` uniquely enable automated RTL-vs-reference-vs-silicon differential testing without NDA hardware. | Random differential testing itself is an established technique applied here to Baochip BIO. |
| **Criterion: `Open`** | Public GitHub repo, `Apache-2.0` license, pinned upstream commits, `xous-core` patch, and saved raw logs. | Requires external `bio-sim` (`7e9c961`) and `ziglang==0.15.2` (documented step-by-step). |
| **Criterion: `Uses the silicon`** | Exercises BIO core 0 (`FIFO0`), Xous `dabao-console`, and `bio-loader` keystore upload on Dabao (`B0PVTG`). | Does not yet exercise all 4 BIO cores, GPIO pins/timing, MMU isolation, crypto/TRNG, or IRIS. |

---

## 3. Uniqueness & Comparison Matrix

| Existing Work / Hackathon Entry | What It Does | How BIO Check Differs |
|---|---|---|
| **`bio-sim` (official)** | Simulates user-written BIO C/ASM programs via Verilator. | Automatically synthesizes random programs, compares outputs against Python, and shrinks failures. |
| **BIO errata checker (official)** | Scans code statically for known documented bad instruction patterns. | Executes compiled binaries dynamically and catches mismatches—including patterns not covered by our reading of the errata. |
| **Differential & fuzz testing (general)** | Established verification methodology across compilers and CPUs. | Tailored specifically to Baochip-1x BIO ISA, `ziglang` `clang2rustasm` pipeline, `FIFO0` markers, and `bio-loader`. |
| **Application entries (`BaoKey`, `Tiffin`, `Bao ECU`, `BIOScope`)** | Security vaults, passkeys, automotive/CAN, and measurement tools. | Focuses on **open verification tooling** rather than an end-user hardware application. |

---

## 4. Technical Architecture

```text
  [PRNG: make_test(seed)]
           │
           ├──► [Python 32-bit Reference Model: expected()] ────────────────┐
           │                                                                │
           └──► [C/ASM Emitter: c_source() + 0xB1000000|(run<<8)|i markers] │
                     │                                                      │
                     ▼                                                      ▼
         [ziglang==0.15.2 -> sw/chk/chk.bin]                         [Compare & Shrink]
              │                       │                              (Checker.bad /
              ▼                       ▼                               Checker.shrink)
     [WSL2 bio-sim (7e9c961)]   [Dabao Board (Phase 2)]
     (configs/chk.jsonc)        (bio-loader + patched bio.rs)
              │                       │
              └─────► [FIFO0 Words] ◄─┘
```

### Core Components
1. **11 Tested 32-bit Integer ALU Ops (`bio_check.py`)**: `add`, `sub`, `xor`, `or`, `and`, `sll`, `srl`, `sra`, `slt`, `sltu`, `mul` with explicit 32-bit masking (`0xFFFFFFFF`) and sign-extension (`signed()`).
2. **Framing Markers (`marker(run, i)`)**: Each sub-test pushes `0xB1000000 | (run << 8) | i` to `FIFO0` before executing `__asm__ volatile`, allowing unambiguous extraction (`answers()`) even when multiple sub-tests pack into one binary (`PER_PROGRAM = 6`).
3. **Greedy Program Shrinker (`Checker.shrink`)**: Removes one instruction at a time and re-verifies until reaching a minimal failing instruction sequence.
4. **Windows-to-WSL2 Bridge (`scripts/run_phase2_board.py`)**: Compiles and runs `bio-sim` inside WSL2 `Ubuntu-24.04` while driving Windows serial/loader workflows and the `--repro-5x` (`5× CONTROL` then `5× FAILING`) verification sequence.
5. **Xous Firmware Patch (`patches/xous-core-bio-rx.patch`)**: Updates `apps-dabao/dabao-console/src/cmds/bio.rs` so `bio rx` prints `{:08x}` FIFO0 words to the serial return buffer and breaks `'rx_loop` cleanly upon empty-FIFO timeout.

---

## 5. Real Observed Results & Honest Hardware Status

### 5.1 Simulator Verification (`bio-sim` `7e9c961` + `ziglang==0.15.2` + `Verilator 5.020`)
- **`--repro`** (`logs/phase1_sim_repro.log`):
  - `FAILING`: `a=0x2c4a3698`, `b=0x5dfbd3d1`, `ops=['xor']` -> Python `71b1e549`, `bio-sim` `2c4a3549`, Board `not run`
  - `CONTROL`: `a=0x11111111`, `b=0x5dfbd3d1`, `ops=['xor']` -> Python `4ceac2c0`, `bio-sim` `4ceac2c0`, Board `not run`
- **`--rounds 50 --seed 1 --keep-going`** (`logs/phase1_sim_rounds50_seed1.log`, 300 sub-programs):
  - **`271 PASS, 29 mismatch (sim only)`** (exact `0`-difference reproduction of the starter baseline).
- **Live Shrinking (`--rounds 2 --seed 1`)**:
  - Stopped at pass 11 and shrank the failure to `a=0x2c4a3698 b=0x5dfbd3d1 ops=['xor']` (`python=71b1e549`, `sim=2c4a3549`).
- **Lead Hypothesis (Unproven — Not a Silicon Bug Claim):**
  - `li t0, 0x2c4a3698` lowers to `lui` where bits `19:15` equal `20` (`x20`, the BIO wait-for-clock-tick register). While the documented errata highlight `x16..x19`, bits `19:15 == 20` may trigger an unintended stall/fetch interaction in simulation. This remains a hypothesis pending developer review and hardware execution.

### 5.2 Physical Dabao Board Verification (`logs/phase2_board_repro_5x.json`, `logs/phase2_board_repro_5x_live.log`, `logs/phase2_board_status.log`)
- Detected physical Dabao (`Stepping: A0`, public serial `B0PVTG`, `boot1` `v0.10.0-61-g5397e1b48`) on `COM3` / `F:\` (`BAOCHIP`).
- Patched and built external `xous-core` (`19bdc4672`) with `patches/xous-core-bio-rx.patch`; flashed `loader.uf2`, `xous.uf2`, and `apps.uf2`; booted Xous on `COM4` (`Xous version: v0.10.2-240-g19bdc4672`).
- Bypassed the `usb-bao1x` `echo=true` multi-byte collision via 30 ms/byte pacing in `scripts/run_phase2_board.py --single-session` and ran the exact Phase 2 5× Control + 5× Failing matrix on `COM4`:
  - **`CONTROL` (`0x11111111 XOR 0x5dfbd3d1`, 5/5 repeats):** `python=4ceac2c0`, `sim=4ceac2c0`, **`board=4ceac2c0`** (`DBG_Core0: 26`, markers `b1000100`..`b1000500`) — **5/5 PASS on physical silicon**.
  - **`FAILING` (`0x2c4a3698 XOR 0x5dfbd3d1`, 5/5 repeats):** Run 1 emitted marker `b1000600` and **stalled Core 0 at `DBG_Core0: 14`** (PC `0x14`, right after `0x2c4a32b7` `lui t0, 181411`, bits `19:15 == 20` / `x20`) returning `board=none`; Runs 2–5 and post-`bio clear` reload stayed at `DBG_Core0: 0` with empty FIFO0 while the Xous serial console stayed responsive.
- **Honest conclusion:** We do not claim a silicon bug without developer confirmation; we provide exact, repeatable logs across Python, `bio-sim`, and real Dabao silicon.

### 5.3 Automated Unit Tests
- `tests/test_bio_check.py` (31 tests) + `tests/test_phase2_board_runner.py` (5 tests): **36/36 passing** on both Windows and WSL2.

---

## 6. Live Presentation & Submission Checklist

1. **Before presenting:** Keep `logs/phase1_sim_repro.log`, `logs/phase1_sim_rounds50_seed1.log`, `logs/phase2_board_status.log`, `logs/phase2_board_repro_5x_live.log`, and `logs/phase2_board_repro_5x.json` open alongside your terminal.
2. **Live demo commands:**
   - `python -B -m unittest discover -s tests -v` (36 tests OK)
   - `python scripts\run_phase2_board.py --repro` (Windows-to-WSL2 deterministic repro)
   - `python scripts\run_phase2_board.py --repro-5x --port COM4 --single-session` (live Dabao board 5× Control + 5× Failing verification)
   - `python3 bio_check.py --rounds 3` (in WSL2 `/root/bio-sim`, demonstrates live shrinking to `ops=['xor']`)
3. **Note on USB serial:** When `dabao-console` boots with `echo=true`, send commands through `--single-session` (which uses 30 ms/byte pacing for `bio ready` and `bio echo_off`) or wire a physical 3.3V UART adapter to `PB13`/`PB14` as noted in `xous-core/README-consoles.md`. Note that the `0x2c4a3698` failing case stalls BIO Core 0 at PC `0x14` (`DBG_Core0: 14`); power-cycle / press reset on the board before re-running `CONTROL`.
4. **Hard deadline:** **Tuesday 15 Dec 2026, 9:00 PM US Eastern** (**Wednesday 16 Dec 2026, 07:30 AM IST**).

---

## 7. AI Tools Disclosure

Claude and Antigravity were used to assist with ideation, test suite authoring, cross-OS runner scaffolding, firmware diagnostics, and documentation. Every simulator result, unit test count, and hardware diagnostic log reported in this document reflects directly observed outputs.
