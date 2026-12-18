# Fonts

Self-hosted so the station works offline (no CDN). Used by `static/css/tokens.css`.

| File | Family / weight |
| --- | --- |
| `Poppins-Light.woff2` | Poppins 300 (credit line) |
| `Poppins-Regular.woff2` | Poppins 400 |
| `Poppins-SemiBold.woff2` | Poppins 600 |
| `Poppins-Bold.woff2` | Poppins 700 |

`Poppins-{Regular,SemiBold,Bold}.ttf`: the same files converted to TTF (fontTools) for the reportlab PDF report (`utils/analytics_pdf.py`).

Source (downloaded 2026-12-17, latin subset, not modified): `@fontsource/poppins@5`
`files/poppins-latin-{300,400,600,700}-normal.woff2` via jsDelivr. Other glyphs fall back to the system font.

License: SIL Open Font License 1.1, see `LICENSE.txt` (from google/fonts `ofl/poppins/OFL.txt`).
