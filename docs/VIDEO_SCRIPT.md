# DabaoDev BIOFuzz — 1-Minute Hackathon Video Script

> **Verified Status:** Live simulator **and physical Dabao hardware (`COM4`, `B0PVTG`)** results are both captured and logged in `logs/phase2_board_repro_5x.json`.

## 30-Second Verbal Pitch

> "Hardware wallets and open chips let you inspect the design, but checking instructions by hand is slow. **DabaoDev BIOFuzz** automatically writes small random RISC-V programs for the Baochip's BIO co-processors, compiles them with Zig, runs them in `bio-sim` and on the real Dabao chip, compares every answer against Python, and automatically shrinks any failure down to a minimal test case. In `bio-sim`, 50 random rounds gave 271 passes and 29 mismatches. On the real Dabao board, our control XOR passed 5 out of 5 times (`4ceac2c0`), while our 1-instruction failing XOR (`0x2c4a3698`) returned `2c4a3549` in the simulator and stalled BIO Core 0 at `DBG_Core0: 14` on real silicon."

---

## 1-Minute Video Shot-by-Shot Script

| Time | On Screen (Show) | Voiceover (Say) |
|---|---|---|
| **0:00–0:10** | Hold up the physical Baochip-1x Dabao board plugged into USB-C alongside terminal showing `ver xous` (`v0.10.2-240-g19bdc4672`). | *"Open hardware-wallet silicon is only as trustworthy as our ability to test it. We built **DabaoDev BIOFuzz**, an automated differential verifier for the Baochip-1x BIO cores."* |
| **0:10–0:25** | Run `bio_check.py --rounds 50 --seed 1 --keep-going` (`271 PASS, 29 mismatch`) and `python -B -m unittest discover -s tests -v`. | *"Instead of writing test vectors by hand, DabaoDev BIOFuzz generates random 32-bit ALU programs, compiles them with Zig 0.15.2, runs them in `bio-sim`, and checks every FIFO0 result automatically—catching 29 mismatches across 300 tests."* |
| **0:25–0:45** | Show `--repro` + `--rounds 3` shrinking (`ops=['xor']`), then run `python scripts\run_phase2_board.py --repro-5x --port COM4 --single-session`. | *"It shrinks failures down to one `XOR` instruction: `0x2c4a3698` gives `2c4a3549` instead of `71b1e549` in `bio-sim`. On the real Dabao board, our control passes 5 out of 5 times (`4ceac2c0`), while the failing case emits its marker `b1000600` and stalls BIO Core 0 at PC `0x14`."* |
| **0:45–1:00** | Show the public GitHub repository (`README.md`, `patches/xous-core-bio-rx.patch`, `logs/phase2_board_repro_5x.json`) and the Dabao board. | *"We patched Xous so FIFO0 outputs stream straight back over USB serial, verified our unit suite, and published everything under Apache-2.0 so you can rerun `--repro` in one command."* |

---

## Judge Q&A Cheat Sheet (Honest Answers Only)

| Judge Question | Honest, Evidence-Backed Answer |
|---|---|
| **Is this a silicon bug?** | *"We do not claim an unproven silicon bug without developer confirmation—here is what we observed: `CONTROL` passed 5/5 on real Dabao (`4ceac2c0`), while `0x2c4a3698 XOR 0x5dfbd3d1` (`lui t0, 181411` = `0x2c4a32b7`, bits `19:15 == 20` / `x20`) gave `2c4a3549` in `bio-sim` and emitted marker `b1000600` before stalling Core 0 at `DBG_Core0: 14` on real silicon. Official `bio_errata_check.py` only checks bits `19:15` in `16..19`."* |
| **Does passing tests prove the chip is correct?** | *"No. Differential fuzzing only covers the instructions, operands, and FIFO0 path that were actually executed."* |
| **What is not covered yet?** | *"GPIO pins and cycle-accurate timing, memory loads/stores, branches, multi-core BIO communication, and full 50-round hardware loops (kept to 5×+5× on hardware to avoid wearing RRAM/keystore storage)."* |
| **What did you use AI for?** | *"We used Claude and Antigravity to assist with architecture, unit tests, byte-paced single-session serial handling, firmware diagnostics, and documentation. All simulator builds, test suites, and board runs were executed directly."* |
| **What is next?** | *"Submitting the `x20` (`lui` bits `19:15 == 20`) repro to Baochip developers, adding operand bit-shrinking, branches, memory ops, and testing all 4 BIO cores."* |
