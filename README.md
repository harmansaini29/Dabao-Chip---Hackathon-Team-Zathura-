# DabaoDev BIOFuzz — A Differential RISC-V Fuzzer & Test-Case Shrinker for Hardware-Wallet Silicon

> **Status:** Verified on **both** `bio-sim` (`7e9c961`, `ziglang==0.15.2`) **and physical Baochip-1x Dabao silicon** (`COM4`, `B0PVTG`, `Xous v0.10.2-240-g19bdc4672`).
>
> **One-line pitch:** *"Do not just trust open hardware-wallet silicon — fuzz it."*

**DabaoDev BIOFuzz** (powered by [`bio_check.py`](bio_check.py)) is a differential verification and fuzzing engine for the **Baochip-1x Dabao** (`BIO` 4× PicoRV32 co-processor), built for open-source hardware-wallet and trusted-enclave silicon. Built for the **Dabao Hackathon · Devcon 8 · Mumbai** (`Verification` & `Tooling` directions), it automatically generates small random 32-bit RISC-V integer ALU programs, compiles them to bare-metal BIO binaries via `ziglang`, runs them against the open-source Verilator RTL simulator (`bio-sim`) and Python's 32-bit reference semantics, and greedily shrinks any failing program to a minimal reproducible test case.

---

## Key Verified Findings (Simulator + Physical Dabao Hardware)

1. **Live Physical Hardware vs. Simulator `--repro-5x` (`COM4`, Dabao `B0PVTG`)** — logged in [`logs/phase2_board_repro_5x.json`](logs/phase2_board_repro_5x.json) and [`logs/phase2_board_repro_5x_live.log`](logs/phase2_board_repro_5x_live.log):
   - **`CONTROL` (`0x11111111 XOR 0x5dfbd3d1`, 5/5 repeats):**
     ```text
     CONTROL [1/5..5/5]: a=0x11111111 python=4ceac2c0 sim=4ceac2c0 board=4ceac2c0
     ```
     Real Dabao silicon, `bio-sim`, and Python matched **5 out of 5 times** (`DBG_Core0: 26`, markers `b1000100`..`b1000500`).
   - **`FAILING` (`0x2c4a3698 XOR 0x5dfbd3d1`, 5/5 repeats):**
     ```text
     FAILING [1/5]: a=0x2c4a3698 python=71b1e549 sim=2c4a3549 board=none   (marker b1000600 emitted, stalled at DBG_Core0: 14)
     FAILING [2/5..5/5]: a=0x2c4a3698 python=71b1e549 sim=2c4a3549 board=none (DBG_Core0: 0, FIFO0 empty)
     ```
     - **`bio-sim` (`7e9c961`)** returned wrong arithmetic value `2c4a3549` instead of `71b1e549`.
     - **Real Dabao silicon (`B0PVTG`)** emitted framing marker `b1000600` on Run 1 and **stalled BIO Core 0 at PC `0x14` (`DBG_Core0: 14`)** — immediately after `0x2c4a32b7` (`lui t0, 181411`, whose bits `19:15` equal `20` = `x20`, the BIO wait-for-clock-tick register; official `bio_errata_check.py` only checks `16..19`) — returning `board=none` and leaving Core 0 at `DBG_Core0: 0` across subsequent reloads until chip reset.
2. **Deterministic Simulator `--repro` (`0x2c4a3698 XOR 0x5dfbd3d1`)** — logged in [`logs/phase1_sim_repro.log`](logs/phase1_sim_repro.log):
   ```text
   FAILING: a=0x2c4a3698 python=71b1e549 sim=2c4a3549 board=not run
   CONTROL: a=0x11111111 python=4ceac2c0 sim=4ceac2c0 board=not run
   ```
3. **50-Round Differential Fuzzing (`--rounds 50 --seed 1 --keep-going`, 300 sub-programs)** — logged in [`logs/phase1_sim_rounds50_seed1.log`](logs/phase1_sim_rounds50_seed1.log):
   ```text
   round 50/50: 271 PASS, 29 mismatch (sim only)
   ```
4. **Automated Minimal Program Shrinking (`--rounds 2 --seed 1`)**:
   ```text
   FAIL after 11 passes (sim only)
     smallest program: a=0x2c4a3698 b=0x5dfbd3d1 ops=['xor']
     python=71b1e549 sim=2c4a3549 board=not run
   ```
5. **Honest Scope & Claim Guardrail**:
   - **Approved wording:** *"We reproduced a discrepancy outside our reading of the documented `x16..x19` errata in `bio-sim` (`2c4a3549` vs `71b1e549`), and on physical Dabao hardware (`B0PVTG`) the exact same `lui` (`bits 19:15 == 20`) test case emitted its framing marker (`b1000600`) and stalled BIO Core 0 at `DBG_Core0: 14`, while `CONTROL` passed 5/5 (`4ceac2c0`). Root cause confirmation requires developer review."*
   - **What is covered:** 11 32-bit integer ALU operations (`add`, `sub`, `xor`, `or`, `and`, `sll`, `srl`, `sra`, `slt`, `sltu`, `mul`) via `FIFO0` on BIO core 0, plus live 5× control / 5× failing hardware `--repro-5x`.
   - **What is not covered:** GPIO pin toggling/timing, memory loads/stores, branches, inter-core messaging, and full 50-round hardware loops (kept short intentionally to avoid wearing chip RRAM/keystore storage).

---

## Hardware Bring-Up Status (Phase 2)

Full hardware bring-up and live `--repro-5x` output are logged in [`logs/phase2_board_status.log`](logs/phase2_board_status.log), [`logs/phase2_board_repro_5x_live.log`](logs/phase2_board_repro_5x_live.log), and [`logs/phase2_board_repro_5x.json`](logs/phase2_board_repro_5x.json):

- **Board detected:** `Dabao` (`Stepping: A0`, public serial `B0PVTG`, `boot1` `v0.10.0-61-g5397e1b48`) on `COM3` + UF2 drive `F:\` (`BAOCHIP`).
- **Firmware patched & flashed:** Applied [`patches/xous-core-bio-rx.patch`](patches/xous-core-bio-rx.patch) to external `xous-core` (`19bdc46729c7c8ebe8842d3573f9146632ad0a5a`), built `cargo xtask dabao dabao-console`, flashed `loader.uf2`, `xous.uf2`, and `apps.uf2`, and booted Xous on `COM4` (`Xous version: v0.10.2-240-g19bdc4672`, `bio ready -> OK`).
- **USB CDC echo-pacing fix:** Multi-byte lines sent while `echo=true` collided in `usb-bao1x`; byte-pacing `bio ready` / `bio echo_off` at 30 ms/byte in [`scripts/run_phase2_board.py`](scripts/run_phase2_board.py) (`--single-session`) gave clean repeatable hardware runs (`CONTROL` 5/5 `4ceac2c0`, `FAILING` marker `b1000600` + `DBG_Core0: 14`).

---

## Quick Start (Reproducible Simulator Verification)

External repositories (`bio-sim`, `xous-core`, `bio-loader`) are intentionally kept out of this repo; pinned commits and exact toolchains are documented in [`UPSTREAM_COMMITS.md`](UPSTREAM_COMMITS.md).

### 1. Run the Offline Unit Test Suite (Windows or Linux/WSL2)

```bash
python -B -m unittest discover -s tests -v
```

### 2. Set Up `bio-sim` (`7e9c961`) + `ziglang==0.15.2` (Ubuntu 24.04 / WSL2)

```bash
sudo apt update
sudo apt install -y git make g++ verilator zlib1g-dev python3-venv curl
git clone https://github.com/baochip/bio-sim.git ~/bio-sim
git -C ~/bio-sim checkout 7e9c9615e1c900c7ddae1c4645a87078b217abc3
make -C ~/bio-sim build

python3 -m venv ~/venvs/bio-check
source ~/venvs/bio-check/bin/activate
pip install ziglang==0.15.2 pyserial
```

### 3. Run `bio_check.py` Against `bio-sim`

Copy [`bio_check.py`](bio_check.py) into `~/bio-sim/` (keeping it unmodified) and run:

```bash
cd ~/bio-sim
python3 bio_check.py --repro
python3 bio_check.py --rounds 50 --seed 1 --keep-going
python3 bio_check.py --rounds 3
```

### 4. Windows-to-WSL2 Bridge (`scripts/run_phase2_board.py`)

From the repository root on Windows (assuming `~/bio-sim` and `~/venvs/bio-check` exist in WSL2 `Ubuntu-24.04`):

```powershell
python scripts\run_phase2_board.py --repro
python scripts\run_phase2_board.py --rounds 50 --seed 1 --keep-going
python scripts\run_phase2_board.py --repro-5x --port COM4 --single-session --json-out logs\phase2_board_repro_5x.json
```

---

## Repository Structure

| Path | Purpose |
|---|---|
| [`bio_check.py`](bio_check.py) | Verbatim differential verifier (`--repro`, `--rounds`, `--seed`, `--keep-going`, `--port`, `--sim`) |
| [`scripts/run_phase2_board.py`](scripts/run_phase2_board.py) | Windows-to-WSL2 bridge & `--repro-5x` runner |
| [`tests/test_bio_check.py`](tests/test_bio_check.py) | 31 deterministic unit tests for generation, ALU reference, parsing, mismatching, and shrinking |
| [`tests/test_phase2_board_runner.py`](tests/test_phase2_board_runner.py) | 4 deterministic unit tests for the Windows/WSL2 bridge and 5× repro runner |
| [`patches/xous-core-bio-rx.patch`](patches/xous-core-bio-rx.patch) | Patch for `xous-core` `apps-dabao/dabao-console/src/cmds/bio.rs` (`bio rx` serial readout) |
| [`UPSTREAM_COMMITS.md`](UPSTREAM_COMMITS.md) | Pinned commits, toolchains, and SHA256 hashes of external artifacts |
| [`docs/STARTER_ANALYSIS.md`](docs/STARTER_ANALYSIS.md) | Technical analysis of `bio_check.py` and starter team guide |
| [`docs/BIO_Check_Cumulative_Guide.md`](docs/BIO_Check_Cumulative_Guide.md) | Cumulative architecture, comparison, and pitch guide (also exported as `.docx`) |
| [`docs/BIO_Check_Cumulative_Guide.docx`](docs/BIO_Check_Cumulative_Guide.docx) | Formatted Word submission guide |
| [`docs/VIDEO_SCRIPT.md`](docs/VIDEO_SCRIPT.md) | 1-minute hackathon demo video script |
| [`logs/`](logs/) | Saved real outputs from Phase 1 simulator runs and Phase 2 board bring-up |
| [`LICENSE`](LICENSE) | `Apache-2.0` License |

---

## AI Tools Disclosure

AI coding and research assistants (**Claude** and **Antigravity**) were used to assist with ideation, test suite authoring, cross-OS runner scaffolding, firmware diagnostics, and documentation. All simulator builds, differential runs, unit tests, and physical board bring-up commands were executed and verified directly, and every reported number reflects actual observed output.

## License

Licensed under the [Apache License, Version 2.0](LICENSE).
