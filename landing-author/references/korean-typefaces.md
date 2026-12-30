# Optional Korean webfonts

Choose 0–2 families that fit the current subject and reading. One complete variable face often suffices. Use only licensed, authorized local files and the weights actually needed. This note does not authorize automatic font downloads, installation, or runtime CDNs. System fonts are also valid.

The table gives original encoded file bytes and direct coverage of the 11,172 modern **precomposed Hangul** syllables, not all Unicode or actual fallback-free rendering.

| Family / option | Format, weight | Bytes | Hangul |
|---|---|---:|---:|
| Wanted Sans | WOFF2 variable 400–1000 | 1,289,292 | 11,172 |
| Pretendard | WOFF2 variable 45–920 (official CSS) | 2,057,688 | 11,172 |
| SUIT complete | TTF variable 100–900 | 1,585,020 | 11,172 |
| SUIT partial | WOFF2 variable 100–900 | 624,536 | 2,668 |
| SUIT partial | WOFF2 400 | 167,672 | 2,668 |
| Paperlogy | WOFF2 400 / 700 / 800 | 438,072 / 440,468 / 430,124 | 11,172 each |
| Kakao Big Sans | TTF 400 / 700 / 800 | 1,520,544 / 1,552,576 / 1,573,336 | 11,172 each |
| Hahmlet partial | TTF variable 100–900 | 3,559,144 | 2,788 |
| Diphylleia partial | TTF 400 | 1,947,768 | 2,781 |

Possible directions, not prescribed styles: Wanted Sans (balanced brand/UI), Pretendard or SUIT (restrained reading), Paperlogy (geometric identity), Kakao Big Sans (friendly digital), Hahmlet or Diphylleia (editorial short-copy accent). Paperlogy 400+700 is 878,540 bytes. Do not load unrelated weights or mistake the partial SUIT WOFF2 for the complete TTF.

## Examined upstream source files

Paths are relative to the linked official repository revision. Notice links are the applicable examined OFL 1.1 notices. These identify sources for verification, not remote runtime dependencies.

- [Wanted Sans v1.0.3](https://github.com/wanteddev/wanted-sans/tree/v1.0.3) — packages/wanted-sans/fonts/webfonts/variable/complete/woff2/WantedSansVariable.woff2 (Git blob edca6ec90a39ee96ba1a8927fe5e624438ce22a6); [notice](https://github.com/wanteddev/wanted-sans/blob/v1.0.3/OFL.txt).
- [Pretendard v1.3.9](https://github.com/orioncactus/pretendard/tree/v1.3.9) — packages/pretendard/dist/web/variable/woff2/PretendardVariable.woff2 (49c54b5152a184a243e85f7281ed338b6569987e); [notice](https://github.com/orioncactus/pretendard/blob/v1.3.9/LICENSE).
- [SUIT v2.0.5](https://github.com/sun-typeface/SUIT/tree/v2.0.5) — fonts/variable/ttf/SUIT-Variable.ttf (8082a4844fe9e8f385175859638e1b733b521d1b); fonts/variable/woff2/SUIT-Variable.woff2 (89d7e4c28fe8069a8110a79dc7ca3cd446745de9); fonts/static/woff2/SUIT-Regular.woff2 (1a2aaf3055dd1bae55572e6a4b039fe1e146c8fc). [Notice](https://github.com/sun-typeface/SUIT/blob/v2.0.5/LICENSE).
- [Paperlogy exact revision](https://github.com/Freesentation/paperlogy/tree/8ef35f53b318c7ca914c52b1b382b9a8bad07a61) — woff2/Paperlogy-4Regular.woff2, Paperlogy-7Bold.woff2 or Paperlogy-8ExtraBold.woff2; [notice](https://github.com/Freesentation/paperlogy/blob/8ef35f53b318c7ca914c52b1b382b9a8bad07a61/OFL%20license.txt).
- [Kakao Big Sans exact revision](https://github.com/kakao/kakao-font/tree/a1786bb0b7b21a8273e42fdd94d94eed09b34fce/Kakao-Big-Sans) — fonts/KakaoBigSans-Regular.ttf, KakaoBigSans-Bold.ttf or KakaoBigSans-ExtraBold.ttf; [notice](https://github.com/kakao/kakao-font/blob/a1786bb0b7b21a8273e42fdd94d94eed09b34fce/Kakao-Big-Sans/OFL.txt).
- [Hahmlet source](https://github.com/google/fonts/tree/main/ofl/hahmlet) — examined v1.002 Hahmlet[wght].ttf (f2802e6cb92f7e811d695875fc12a003cf11b7fe); [notice](https://github.com/google/fonts/blob/main/ofl/hahmlet/OFL.txt) (bb50f1948b9890c079cb61c1b0f9b9be1e233487).
- [Diphylleia source](https://github.com/google/fonts/tree/main/ofl/diphylleia) — examined v1.000 Diphylleia-Regular.ttf (30adb9882e6a3048b3e32821578fc3dc25bca9ed); [notice](https://github.com/google/fonts/blob/main/ofl/diphylleia/OFL.txt) (425fb49465873e9fde4f12defb0e730c8e61a3d9).

Google Fonts main paths above are mutable discovery links; the blob identities identify the exact files examined.

Verify exact current headline, body, control labels, required names, punctuation, Latin, digits and combined characters against the chosen face. Use partial faces only for audited short text, with explicit suitable full-coverage fallback. Match actual supported weights and local CSS font sources. Retain the exact font license/copyright with any redistribution and respect Reserved Font Names; do not assume the project software license covers font binaries or silently subset/modify them. Check actual loaded rendering and fit at desktop/narrow sizes. Cmap, face loading or a computed family stack alone does not prove which face drew each glyph; identify unverified fallback honestly.

## Optional Korean type-fit operation

For ordinary space-separated Korean copy, prefer word-aware wrapping such as `word-break: keep-all`; a genuinely overlong unbreakable token may need `overflow-wrap: anywhere` in a constrained, shrinkable region. Fit headings at the actual available width through natural phrase breaks, text measure, font size, tracking and leading. Do not force syllable splits, alter required literal spacing, clip text, or shrink body copy merely to fit. Preserve the intended text roles and verify complete visible Korean words, readable hierarchy and emergency overflow behavior at desktop and relevant narrow widths. Choose equivalent native techniques when appropriate; this is not a prescribed font, size, style, or layout.
