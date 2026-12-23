# The Cat Clearly Did Not Knock Over That Mug

[![make.fun · u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22](https://make.fun/badge/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22.svg)](https://make.fun/bounty/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22)
[![rank](https://make.fun/badge/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22/Joppy26/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22/rank.svg)](https://make.fun/bounty/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22)
[![reward](https://make.fun/badge/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22/Joppy26/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22/reward.svg)](https://make.fun/bounty/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22)

Bounty: https://make.fun/bounty/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22

A calm orange tabby sits beside a freshly knocked-over red mug, wide
innocent eyes pointedly looking anywhere else, one paw raised mid-groom.
The coffee spill tells another story: pawprints trail through it straight
back to the cat, with drips on its paw, whisker, tail tip, and a pawprint
stamped on its belly. Caption: "I WAS NEVER NEAR THAT MUG."

The image is drawn entirely by `main.py` using only the Python standard
library: a small scanline rasterizer renders the scene at 2x, box-downsamples
to exactly 1024x1024, and writes the PNG with a hand-rolled encoder.
Deterministic: every run produces byte-identical output.

## Run

```sh
python3 main.py
```

Writes `/output/entry.png` when `/output` is writable, otherwise
`output/entry.png`. A local `entry.png` next to the script is also
written best-effort, so a read-only repo directory never fails the run
(revision 2026-12-23; the rendered image is unchanged).
