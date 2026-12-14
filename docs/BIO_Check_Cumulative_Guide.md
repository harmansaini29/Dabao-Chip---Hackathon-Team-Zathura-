# BIO Check: Cumulative Architecture, Comparison & Pitch Guide

**Project:** BIO Check (Differential BIO Verifier — Pick 1)  
**Event:** Dabao Hackathon · Devcon 8 · Mumbai (Team Zathura)  
**License:** Apache-2.0  
**Hardware Verification Status:** Simulator verified (`bio-sim` `7e9c961`, `ziglang==0.15.2`); BIO arithmetic results **`not tested on hardware`** (see Section 5 for real Phase 2 board bring-up evidence).

---

## 1. Executive Summary & Pitch

- **One-line pitch:** *"Do not just trust the open chip design. Test it."*
- **Core idea in simple words:** Baochip-1x includes four 700 MHz PicoRV32 BIO co-processors and an open-source Verilator RTL simulator (`bio-sim`). BIO Check automatically generates random 32-bit RISC-V integer programs, compiles them to bare-metal BIO machine code (`ziglang==0.15.2`), runs them in `bio-sim` (and targets the physical Dabao board via `bio-loader` + `bio rx`), compares all returned `FIFO0` words against Python's 32-bit reference model, and automatically shrinks any failure down to a minimal instruction list.

---

## 2. Alignment with the Dabao Hackathon Brief & Judging Criteria

| Hackathon Direction / Criterion | How BIO Check Addresses It | Honest Gaps / Limitations |
|---|---|---|
| **Direction: `Verification`** (*"compare silicon to RTL, prove a block behaves as published, build a tool others can reuse"*) | Directly automates differential testing of the published `bio-sim` RTL model against a Python oracle, with a reusable CLI and test suite. | Physical silicon comparison blocked at `bio reload` over USB CDC (`not tested on hardware`). |
| **Direction: `Tooling`** (*"a simulator improvement... tools count as cool"*) | Reusable generator, differential oracle, Windows-to-WSL2 bridge, and greedy minimal-repro shrinker. | Currently shrinks instructions only, not 32-bit operand bit patterns. |
| **Criterion: `Works`** | Live reproducible `--repro` (`71b1e549` vs `2c4a3549`) and 50-round run (`271 PASS / 29 mismatch`) in `bio-sim`, plus `35/35` passing unit tests. | Hardware BIO arithmetic readout is not yet obtained (`not tested on hardware`). |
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

### 5.2 Physical Dabao Board Bring-Up (`logs/phase2_board_status.log`)
- Detected physical Dabao (`Stepping: A0`, public serial `B0PVTG`, `boot1` `v0.10.0-61-g5397e1b48`) on `COM3` / `F:\` (`BAOCHIP`).
- Built and flashed `loader.uf2`, `xous.uf2`, and `apps.uf2` from `xous-core` (`19bdc4672`) with `patches/xous-core-bio-rx.patch`; booted Xous on `COM4` (`Xous version: v0.10.2-240-g19bdc4672`, `bio ready -> OK`).
- Uploaded chunk 0 (`OK`) and executed `bio pad` (`SUCCESS`), after which USB CDC serial froze mid-echo (`"bi"`) when `echo=true` (`bio reload` / `bio echo_off`). Windows `usbser.sys` stalled in `SetCommState` (`OSError 121`), and `usbipd-win` v5.3.0 `attach` failed (`Device in error state` / `0000:0002`).
- **Honest status:** BIO Check arithmetic verification on the physical board is **`not tested on hardware`**.

### 5.3 Automated Unit Tests
- `tests/test_bio_check.py` (31 tests) + `tests/test_phase2_board_runner.py` (4 tests): **35/35 passing**.

---

## 6. Live Presentation & Submission Checklist

1. **Before presenting:** Keep `logs/phase1_sim_repro.log`, `logs/phase1_sim_rounds50_seed1.log`, and `logs/phase2_board_status.log` open alongside your terminal.
2. **Live demo commands:**
   - `python -B -m unittest discover -s tests -v` (35 tests OK)
   - `python3 bio_check.py --repro` (in WSL2 `~/bio-sim`)
   - `python3 bio_check.py --rounds 3` (demonstrates live shrinking to `ops=['xor']`)
3. **If retrying hardware before Tue 15 Dec 12:00 IST:** Keep `echo=false` across `bio` subcommands in `bio.rs` (or wire a physical 3.3V UART adapter to `PB13`/`PB14` as noted in `xous-core/README-consoles.md`) and run `python scripts/run_phase2_board.py --repro-5x --port COM4`.
4. **Hard deadline:** **Tuesday 15 Dec 2026, 9:00 PM US Eastern** (**Wednesday 16 Dec 2026, 07:30 AM IST**).

---

## 7. AI Tools Disclosure

Claude and Antigravity were used to assist with ideation, test suite authoring, cross-OS runner scaffolding, firmware diagnostics, and documentation. Every simulator result, unit test count, and hardware diagnostic log reported in this document reflects directly observed outputs.
