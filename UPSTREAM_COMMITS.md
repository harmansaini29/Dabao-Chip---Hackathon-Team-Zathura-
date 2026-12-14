# Upstream Repositories & Pinned Dependencies

External upstream repositories (`bio-sim`, `xous-core`, `bio-loader`, `baochip-1x`) are **intentionally kept out of this repository** (and excluded in `.gitignore`). Instead, this file tracks their upstream locations, pinned/last-tested commits, target integration points, and required toolchain versions.

| Component | Upstream URL | Pinned / Last-Tested Commit | Target Integration / Notes |
|---|---|---|---|
| `bio-sim` | `https://github.com/baochip/bio-sim` | `7e9c9615e1c900c7ddae1c4645a87078b217abc3` (`7e9c961`, verified in Phase 1) | Hosted externally at `~/bio-sim` inside WSL2 `Ubuntu-24.04` (NOT in this repo); Verilator BIO simulator (`build/bio_sim configs/chk.jsonc`) and Zig C/ASM build tree (`sw/`) |
| `xous-core` | `https://github.com/betrusted-io/xous-core` | Local verified commit TBD in Phase 2 | Target file: `apps-dabao/dabao-console/src/cmds/bio.rs` (`rx` block 1-line edit for serial readout; built via `cargo xtask dabao dabao-console`) |
| `bio-loader` | `https://github.com/baochip/bio-loader` | Commit / version TBD in Phase 2 | Board binary uploader (`pipx install git+https://github.com/baochip/bio-loader.git`) |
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
- **Windows Host Python**: `Python 3.12.6` (runs `tests/test_bio_check.py`)
- **`pyserial`**: Required in Phase 2 for physical board serial communication (`serial.Serial(port, 1_000_000, timeout=1)`)
