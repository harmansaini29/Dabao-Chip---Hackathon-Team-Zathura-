# Upstream Repositories & Pinned Dependencies

External upstream repositories (`bio-sim`, `xous-core`, `bio-loader`, `baochip-1x`) are **intentionally kept out of this repository** (and excluded in `.gitignore`). Instead, this file tracks their upstream locations, pinned/last-tested commits, target integration points, and required toolchain versions.

| Component | Upstream URL | Pinned / Last-Tested Commit | Target Integration / Notes |
|---|---|---|---|
| `bio-sim` | `https://github.com/baochip/bio-sim` | `7e9c961` (reference baseline from team guide; local verified commit TBD in Phase 1) | Verilator BIO simulator (`build/bio_sim configs/chk.jsonc`) and Zig C/ASM build tree (`sw/`) |
| `xous-core` | `https://github.com/betrusted-io/xous-core` | Local verified commit TBD in Phase 2 | Target file: `apps-dabao/dabao-console/src/cmds/bio.rs` (`rx` block 1-line edit for serial readout; built via `cargo xtask dabao dabao-console`) |
| `bio-loader` | `https://github.com/baochip/bio-loader` | Commit / version TBD in Phase 2 | Board binary uploader (`pipx install git+https://github.com/baochip/bio-loader.git`) |
| `baochip-1x` | `https://github.com/baochip/baochip-1x` | Reference only | SoC / BIO hardware design repository |

## Pinned Python / Compiler Dependencies

- **`ziglang`**: `0.15.2` (invoked via `python -m ziglang build -Dmodule=chk -Demit-listing=false` in `bio-sim/sw/`)
- **`pyserial`**: Required for physical board serial communication (`serial.Serial(port, 1_000_000, timeout=1)`)
- **Python**: `3.9+` (exact local version to be recorded in Phase 1)
