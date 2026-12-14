# Upstream Repositories & Pinned Dependencies

External upstream repositories (`bio-sim`, `xous-core`, `bio-loader`, `baochip-1x`) are **intentionally kept out of this repository** (and excluded in `.gitignore`). Instead, this file tracks their upstream locations, pinned/last-tested commits, target integration points, and required toolchain versions.

| Component | Upstream URL | Pinned / Last-Tested Commit | Target Integration / Notes |
|---|---|---|---|
| `bio-sim` | `https://github.com/baochip/bio-sim` | `7e9c9615e1c900c7ddae1c4645a87078b217abc3` (`7e9c961`, verified in Phase 1) | Hosted externally at `~/bio-sim` inside WSL2 `Ubuntu-24.04` (NOT in this repo); Verilator BIO simulator (`build/bio_sim configs/chk.jsonc`) and Zig C/ASM build tree (`sw/`) |
| `xous-core` | `https://github.com/betrusted-io/xous-core` | `19bdc46729c7c8ebe8842d3573f9146632ad0a5a` (`v0.10.2-240-g19bdc4672`) | Hosted externally at `~/xous-core` inside WSL2 `Ubuntu-24.04` (NOT in this repo); patched via `patches/xous-core-bio-rx.patch` in `apps-dabao/dabao-console/src/cmds/bio.rs` and built via `cargo xtask dabao dabao-console` |
| `bio-loader` | `https://github.com/baochip/bio-loader` | `a827a3c944c44c1b507e4eab55c76fc67871a8ca` (`v0.1.0`) | Board binary uploader installed on Windows Python (`pyserial 3.5`, `pyreadline3 3.5.6`, `bio_loader.py` at `D:\Lib\site-packages\bio_loader.py`) |
| `baochip-1x` | `https://github.com/baochip/baochip-1x` | Reference only | SoC / BIO hardware design repository |

## Pinned Python / Compiler / Simulator Environment (Verified in Phase 1)

- **WSL2 Simulator Environment**: `Ubuntu-24.04` (`Ubuntu 24.04.5 LTS`, distro VHDX stored externally at `E:\wsl\Ubuntu-24.04`, outside this repo)
- **External `bio-sim` Path**: `~/bio-sim` inside WSL2 `Ubuntu-24.04` (`build/bio_sim` built from commit `7e9c9615e1c900c7ddae1c4645a87078b217abc3`)
- **Simulator Toolchain (WSL2 `Ubuntu-24.04`)**:
  - `verilator`: `Verilator 5.020 2024-01-01 rev (Debian 5.020-1)`
  - `g++`: `g++ (Ubuntu 13.3.0-6ubuntu2~24.04.2) 13.3.0`
  - `make`: `GNU Make 4.3`
  - `python3`: `Python 3.12.3`
- **`ziglang`**: `0.15.2` (installed in external WSL2 venv `~/venvs/bio-check`; invoked via `~/venvs/bio-check/bin/python -m ziglang build -Dmodule=chk -Demit-listing=false` in `~/bio-sim/sw/`)
- **Windows Host Python**: `Python 3.12.6` (runs `tests/test_bio_check.py` and Windows `bio-loader --port COM3`)
- **`pyserial` / `pyreadline3`**: `pyserial 3.5` and `pyreadline3 3.5.6` installed on Windows host Python for physical Dabao board serial communication (`serial.Serial("COM3", 1_000_000, timeout=1)`)

## Phase 2 Firmware Build Environment (External WSL2 `Ubuntu-24.04`)

- **External `xous-core` Path**: `~/xous-core` inside WSL2 `Ubuntu-24.04` (commit `19bdc46729c7c8ebe8842d3573f9146632ad0a5a`, tag description `v0.10.2-240-g19bdc4672`)
- **Applied Patch**: `patches/xous-core-bio-rx.patch` (prints `{:08x}` FIFO0 words to `ret` and breaks `'rx_loop` on timeout in `apps-dabao/dabao-console/src/cmds/bio.rs`)
- **Rust Toolchain**: `rustc 1.100.1 (20ddd0171 2026-11-25)` + `cargo 1.100.1` + `riscv32imac-unknown-none-elf` + Xous `riscv32imac-unknown-xous-elf` (`1.100.1.1`)
- **Built Artifacts (`cargo xtask dabao dabao-console`)**:
  - `loader.uf2`: `242,176` bytes (`SHA256 0396407f0d8ce523b683a0c8b5c3310fcc12aa8d3f00940fe69064535a68b09e`)
  - `xous.uf2`: `2,393,600` bytes (`SHA256 34b9ad247f9b611b179dd7c196ed0aa1fa7ba75293b218601fad7f37c99deb7d`)
  - `apps.uf2`: `607,744` bytes (`SHA256 7a23379a08b7ab582415fe5af7bdf048f770084eb4c6f1df18dfe7dfc0dbe0b8`)
