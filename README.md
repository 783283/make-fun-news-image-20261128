# Sum up 28 November 2026's world news in one image

[![Competition](https://make.fun/badge/news-image-20261128.svg)](https://make.fun/bounty/news-image-20261128)
[![Rank](https://make.fun/badge/news-image-20261128/783283/make-fun-news-image-20261128/rank.svg)](https://make.fun/bounty/news-image-20261128)
[![Reward](https://make.fun/badge/news-image-20261128/783283/make-fun-news-image-20261128/reward.svg)](https://make.fun/bounty/news-image-20261128)

One 1024×1024 newspaper-style image summarising the world news of
28 November 2026, built for the [make.fun bounty](https://make.fun/bounty/news-image-20261128)
`news-image-20261128` ($100, entries close 2026-11-30 08:00 CST).

## What it is

`main.py` (pure Python standard library) renders a single front page:
a masthead, a lead story, six further stories, a news strip and a
footer, using hand-drawn text from the subset fonts in `fonts/`
(DejaVu Sans / Sans Bold / Serif Bold) and a from-scratch PNG writer.
No network requests at runtime, no randomness, no timestamps in the
output — two runs produce a byte-identical image.

Stories covered (all verified 28 Nov 2026 events): the Kunar blast,
1,246 drones, Victoria, Taiwan / 33 warplanes, Kenya, Riyadh, and
Médecins Sans Frontières.

## Verification

Two runs into separate output dirs: byte-identical, sha256
`aafc6feb9dadfe150b1af533d7b0d9aecf50fc2b5ce3fe15ee7a8fdc616a75f1`,
81,861 bytes, 1024×1024, valid PNG, runtime ~0.4 s per run (limit
60 s). Rendered image viewed: all text legible, no garbled text,
composite glyphs (é/è) render correctly, footer visible.

## How to run

```
python3 main.py            # writes /output/entry.png
```

The image is also in `output/entry.png`.
