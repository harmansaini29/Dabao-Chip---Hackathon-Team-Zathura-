# DabaoDev BIOFuzz — 1-Minute Hackathon Video Script

> **Honest status note:** Current video lines reflect the **simulator-verified build (`not tested on hardware`)** plus our real flashed Dabao board bring-up. If a subsequent hardware retry returns live `bio rx` numbers before **Tue 15 Dec 12:00 IST**, update the `0:45–1:00` segment with the exact observed board values.

## 30-Second Verbal Pitch

> "Hardware wallets and open chips let you inspect the design, but checking instructions by hand is slow. **DabaoDev BIOFuzz** automatically writes small random RISC-V programs for the Baochip's BIO co-processors, compiles them with Zig, runs them in the published Verilator simulator `bio-sim`, compares every answer against Python, and automatically shrinks any failure down to a minimal test case. Running 50 random rounds gave 271 passes and 29 mismatches, and our `--repro` flag reproduces a 1-instruction `XOR` mismatch (`0x2c4a3698 XOR 0x5dfbd3d1`) with one command."

---

## 1-Minute Video Shot-by-Shot Script

| Time | On Screen (Show) | Voiceover (Say) |
|---|---|---|
| **0:00–0:10** | Hold up the physical Baochip-1x Dabao board plugged into USB-C alongside terminal showing `ver xous` (`v0.10.2-240-g19bdc4672`). | *"Open hardware-wallet silicon is only as trustworthy as our ability to test it. We built **DabaoDev BIOFuzz**, an automated differential verifier for the Baochip-1x BIO cores."* |
| **0:10–0:25** | Run `python3 bio_check.py --rounds 50 --seed 1 --keep-going` (or show `logs/phase1_sim_rounds50_seed1.log`) and `python -B -m unittest discover -s tests -v` (`35` tests OK). | *"Instead of writing test vectors by hand, DabaoDev BIOFuzz generates random 32-bit ALU programs, compiles them with Zig 0.15.2, runs them in `bio-sim`, and checks every FIFO0 result automatically—producing 271 passes and 29 mismatches across 300 tests."* |
| **0:25–0:45** | Run `python3 bio_check.py --repro` showing `FAILING: a=0x2c4a3698 python=71b1e549 sim=2c4a3549` vs `CONTROL: a=0x11111111 python=4ceac2c0 sim=4ceac2c0`, plus `--rounds 2` shrinking down to `ops=['xor']`. | *"When a mismatch appears, DabaoDev BIOFuzz shrinks the failing sequence down to a minimal reproducible case. Here, the exact same `XOR` instruction returns `71b1e549` in Python and `2c4a3549` in the simulator, while the control value passes."* |
| **0:45–1:00** | Show the public GitHub repository (`README.md`, `patches/xous-core-bio-rx.patch`, `logs/phase2_board_status.log`) and the Dabao board. | *"We patched and flashed Xous onto our physical Dabao board (`bio ready` and chunk upload succeeded before hitting a USB CDC serial lockup), so DabaoDev BIOFuzz's arithmetic results are honestly labeled **not tested on hardware** yet. Everything is public under Apache-2.0 so you can rerun `--repro` in one command."* |

---

## Judge Q&A Cheat Sheet (Honest Answers Only)

| Judge Question | Honest, Evidence-Backed Answer |
|---|---|
| **Is this a silicon bug?** | *"No—we have not proven a silicon bug. We observed a reproducible mismatch in `bio-sim` (`7e9c961`) where `0x2c4a3698` (`li` -> `lui` bits `19:15 == 20` / `x20`) gives `2c4a3549` instead of `71b1e549`. Because hardware BIO readout hit a USB CDC serial freeze (`not tested on hardware`), we do not claim a chip bug without hardware proof and developer confirmation."* |
| **Does passing tests prove the chip is correct?** | *"No. Differential fuzzing only covers the instructions, operands, and FIFO0 path that were actually executed."* |
| **What is not covered yet?** | *"Physical hardware BIO execution (`not tested on hardware`), GPIO pins and cycle-accurate timing, memory loads/stores, branches, and multi-core BIO communication."* |
| **What did you use AI for?** | *"We used Claude and Antigravity to assist with architecture, unit tests, cross-OS bridge scripting, and documentation. All simulator builds, test suites, and board bring-up commands were run and verified directly."* |
| **What is next?** | *"Resolving the USB CDC echo lockup (or wiring PB13/PB14 UART) to run the `--repro-5x` hardware comparison on Dabao, then adding operand bit-shrinking, branches, memory ops, and all 4 BIO cores."* |
