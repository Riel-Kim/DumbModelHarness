# Optional Korean webfonts

Choose 0–2 families that fit the current subject and reading. One complete variable face often suffices. Use only licensed, authorized local files and the weights actually needed. This note does not authorize automatic font downloads, installation, or runtime CDNs. System fonts are also valid.

The table gives original encoded file bytes and counts direct cmap mappings among the 11,172 modern **precomposed Hangul** syllables. A mapped syllable can have an empty outline; a mapping does not guarantee visible text or browser fallback.

| Family / option | Format, weight | Bytes | Hangul |
|---|---|---:|---:|
| Wanted Sans | WOFF2 variable 400–1000 | 1,289,292 | 11,172 |
| Pretendard | WOFF2 variable 45–920 (official CSS) | 2,057,688 | 11,172 |
| SUIT (partial outlines) | TTF variable 100–900 | 1,585,020 | 11,172 mapped; 2,668 nonempty at weights 100, 400, 700 and 900 |
| SUIT partial | WOFF2 variable 100–900 | 624,536 | 2,668 |
| SUIT partial | WOFF2 400 | 167,672 | 2,668 |
| Paperlogy (partial outlines) | WOFF2 400 / 700 / 800 | 438,072 / 440,468 / 430,124 | 11,172 mapped; 2,780 nonempty in each |
| Kakao Big Sans | TTF 400 / 700 / 800 | 1,520,544 / 1,552,576 / 1,573,336 | 11,172 each |
| Hahmlet partial | TTF variable 100–900 | 3,559,144 | 2,788 |
| Diphylleia partial | TTF 400 | 1,947,768 | 2,781 |
| Asta Sans | TTF variable 300–800 | 5,771,772 | 11,172 |
| Orbit partial | TTF 400 | 784,480 | 2,780 |

Possible directions, not prescribed styles: Wanted Sans (balanced brand/UI), Pretendard (restrained reading), SUIT (restrained short labels), Paperlogy (geometric short labels), Kakao Big Sans (friendly digital), Hahmlet or Diphylleia (editorial short-copy accent), Asta Sans (squared technical/product typography), Orbit (coding-inspired short display text). Paperlogy 400+700 is 878,540 bytes. Do not load unrelated weights. Use the examined SUIT and Paperlogy files only for audited short text. In each Paperlogy weight, 8,392 mapped syllables have empty outlines. The SUIT TTF has 8,504 mapped but empty syllables at the checked weights; the two SUIT WOFF2 files map only 2,668 syllables. For example, `갂` (U+AC02) is mapped but blank in the TTF and all three Paperlogy files. Set the entire affected word in a face verified to draw it rather than relying on automatic fallback. Asta Sans is a comparatively heavy original TTF; an official WOFF2 was not examined, and a lighter complete face may be more appropriate. Despite the upstream description of full modern Hangul, the exact inspected Orbit TTF maps only 2,780 precomposed syllables. Use Orbit only at its actual 400 weight for fully audited short text with an explicit suitable full-coverage fallback, not for ordinary body copy. Neither option is required.

## Examined upstream source files

Paths are relative to the linked official repository revision. Notice links are the applicable examined OFL 1.1 notices. These identify sources for verification, not remote runtime dependencies.

- [Wanted Sans v1.0.3](https://github.com/wanteddev/wanted-sans/tree/v1.0.3) — packages/wanted-sans/fonts/webfonts/variable/complete/woff2/WantedSansVariable.woff2 (Git blob edca6ec90a39ee96ba1a8927fe5e624438ce22a6); [notice](https://github.com/wanteddev/wanted-sans/blob/v1.0.3/OFL.txt).
- [Pretendard v1.3.9](https://github.com/orioncactus/pretendard/tree/v1.3.9) — packages/pretendard/dist/web/variable/woff2/PretendardVariable.woff2 (49c54b5152a184a243e85f7281ed338b6569987e); [notice](https://github.com/orioncactus/pretendard/blob/v1.3.9/LICENSE).
- [SUIT v2.0.5](https://github.com/sun-typeface/SUIT/tree/v2.0.5) — fonts/variable/ttf/SUIT-Variable.ttf (8082a4844fe9e8f385175859638e1b733b521d1b); fonts/variable/woff2/SUIT-Variable.woff2 (89d7e4c28fe8069a8110a79dc7ca3cd446745de9); fonts/static/woff2/SUIT-Regular.woff2 (1a2aaf3055dd1bae55572e6a4b039fe1e146c8fc). [Notice](https://github.com/sun-typeface/SUIT/blob/v2.0.5/LICENSE).
- [Paperlogy exact revision](https://github.com/Freesentation/paperlogy/tree/8ef35f53b318c7ca914c52b1b382b9a8bad07a61) — woff2/Paperlogy-4Regular.woff2, Paperlogy-7Bold.woff2 or Paperlogy-8ExtraBold.woff2; [notice](https://github.com/Freesentation/paperlogy/blob/8ef35f53b318c7ca914c52b1b382b9a8bad07a61/OFL%20license.txt).
- [Kakao Big Sans exact revision](https://github.com/kakao/kakao-font/tree/a1786bb0b7b21a8273e42fdd94d94eed09b34fce/Kakao-Big-Sans) — fonts/KakaoBigSans-Regular.ttf, KakaoBigSans-Bold.ttf or KakaoBigSans-ExtraBold.ttf; [notice](https://github.com/kakao/kakao-font/blob/a1786bb0b7b21a8273e42fdd94d94eed09b34fce/Kakao-Big-Sans/OFL.txt).
- [Hahmlet source](https://github.com/google/fonts/tree/main/ofl/hahmlet) — examined v1.002 Hahmlet[wght].ttf (f2802e6cb92f7e811d695875fc12a003cf11b7fe); [notice](https://github.com/google/fonts/blob/main/ofl/hahmlet/OFL.txt) (bb50f1948b9890c079cb61c1b0f9b9be1e233487).
- [Diphylleia source](https://github.com/google/fonts/tree/main/ofl/diphylleia) — examined v1.000 Diphylleia-Regular.ttf (30adb9882e6a3048b3e32821578fc3dc25bca9ed); [notice](https://github.com/google/fonts/blob/main/ofl/diphylleia/OFL.txt) (425fb49465873e9fde4f12defb0e730c8e61a3d9).
- [Asta Sans exact upstream revision](https://github.com/42dot/Asta-Sans/tree/69ecccd58dcb8b506f665867733b17773bc4bb9f) — [fonts/variable/AstaSans\[wght\].ttf](https://github.com/42dot/Asta-Sans/blob/69ecccd58dcb8b506f665867733b17773bc4bb9f/fonts/variable/AstaSans%5Bwght%5D.ttf) (40b58eb9177a7deb81912b4f1045b074c7702d54); [notice](https://github.com/42dot/Asta-Sans/blob/69ecccd58dcb8b506f665867733b17773bc4bb9f/OFL.txt) (9a672b7bf950586c6fa3741a0ea162bc1e98ae88).
- [Orbit exact upstream revision](https://github.com/JAMO-TYPEFACE/Orbit/tree/95122395c6d1fda07aebdf36f566a75678bc3bdd) — [Fonts/ttf/Orbit-Regular.ttf](https://github.com/JAMO-TYPEFACE/Orbit/blob/95122395c6d1fda07aebdf36f566a75678bc3bdd/Fonts/ttf/Orbit-Regular.ttf) (5f7f97f84a88e2fa34c4afdc3ba69b08f13d0783); [notice](https://github.com/JAMO-TYPEFACE/Orbit/blob/95122395c6d1fda07aebdf36f566a75678bc3bdd/OFL.txt) (361df15aa365c5c418ef53fe6d77b5c91daa5f0c).

Google Fonts main paths above are mutable discovery links; the blob identities identify the exact files examined.

Verify exact current headline, body, control labels, required names, punctuation, Latin, digits and combined characters against the chosen face. Use partial faces only for audited short text, with explicit suitable full-coverage fallback. Match actual supported weights and local CSS font sources. Retain the exact font license/copyright with any redistribution and respect Reserved Font Names; do not assume the project software license covers font binaries or silently subset/modify them. Check actual loaded rendering and fit at desktop/narrow sizes. Cmap, face loading or a computed family stack alone does not prove which face drew each glyph; identify unverified fallback honestly.

If a partial Korean face lacks a character, do not assume automatic fallback will display a joined syllable or preserve its expected width. For fixed text, consider explicitly choosing a face with verified coverage of the entire affected word instead of switching individual characters, or choosing a suitable complete face for the whole title; preserve the literal copy and its word boundaries, and verify actual syllable composition, relative word width, visual fit and wrapping.

## Optional Korean type-fit operation

For ordinary space-separated Korean copy, prefer word-aware wrapping such as `word-break: keep-all`; a genuinely overlong unbreakable token may need `overflow-wrap: anywhere` in a constrained, shrinkable region. Fit headings at the actual available width through natural phrase breaks, text measure, font size, tracking and leading. Do not force syllable splits, alter required literal spacing, clip text, or shrink body copy merely to fit. Preserve the intended text roles and verify complete visible Korean words, readable hierarchy and emergency overflow behavior at desktop and relevant narrow widths. Choose equivalent native techniques when appropriate; this is not a prescribed font, size, style, or layout.

When a breakpoint hides a manual `<br>`, preserve any intended space in the markup (e.g. `전시<br> 안내` for ‘전시 안내’); a hidden break alone adds no space. Read the rendered heading at both widths to catch joined words even when its height is unchanged.

### Short ordinals and durations

If a short label such as `제3편` or `8분` needs to stay together, apply `white-space: nowrap` only to that existing token, not to the whole row or link. In a grid, the label can take a `max-content` track beside a shrinkable `minmax(0, 1fr)` phrase track. An inline label followed by a normal space also works without a dedicated column. Keep ordinary Korean body and phrase wrapping intact, including emergency breaks for overlong text. Check the actual label for clipping or overlap at narrow widths and with enlarged text; don’t apply this treatment automatically to numbers.
