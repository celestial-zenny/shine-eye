# ShineEye brand

**Idea:** an eye inside a shield. "Shine your eye" is the Nigerian phrase for *be alert*, which
is exactly what ShineEye asks people to do. The gold spark is the "shine".

| File | Use |
|---|---|
| `logo.svg` | Full logo (mark + wordmark) on light backgrounds |
| `logo-mark.svg` | The shield on its own: avatars, favicon (`dashboard/app/icon.svg`), WhatsApp profile picture |

On dark backgrounds, write the wordmark in white with "Eye" in light green (`#8EE0B8`), as the
dashboard header does.

## Colours

| Role | Light | Dark | Why |
|---|---|---|---|
| Shield green (brand) | `#0B6E4F` | `#0F7A58` | Trust and safety; Nigerian green |
| Deep green (header band) | `#06402D` | `#08251A` | |
| Spark | `#F2B705` | `#F6C94A` | The "shine"; used sparingly (active tab, logo) |
| Ink / muted | `#14201A` / `#4A5A51` | `#E8EFEA` / `#A7B6AD` | Greens-tinted neutrals |
| WhatsApp button | `#25D366` on `#062A14` | same | WhatsApp's own green, so people recognise it |
| Examiner violet | `#5B2C83` on `#EFE4F8` | `#D3B2F5` on `#3A2352` | Indelible ink, the mark on a voter's finger. Only for what the examiner found (forged characters, a campaign's shared kit) |

Verdict colours match the WhatsApp bot, so a colour means the same thing everywhere:

| Meaning | Bot verdict | Dashboard status | Colour |
|---|---|---|---|
| Danger | DANGEROUS | Confirmed fake | Red `#C8322A` |
| Caution | SUSPICIOUS | Flagged | Amber `#B07F00` (bars; darkened from `#D99A00` to reach 3:1 on white) |
| Information | NO SIGNS | Reported | Blue `#3D63D6` |
| Safe / resolved | SAFE | Taken down | Green `#1E9E6A` |

## Type

**Noto Sans** (variable), self-hosted. Chosen because it has every letter Hausa, Yoruba and
Igbo need (ƙ ɗ ẹ ọ ṣ ị ụ), so translated text never falls back to a mismatched font. Headings use it at
75% width and weight 800, like poster lettering.

**Atkinson Hyperlegible Mono**, for web addresses and hashes only. It was drawn so l, I and 1, and 0 and
O, never look alike, which is how lookalike domains fool people. It lacks the Nigerian letters, so never
use it for prose.

**Guilloche** (`dashboard/public/guilloche.svg`): the anti-forgery print on PVCs and banknotes, used as
one thin strip under the dashboard header.

## For the designer

Every dashboard colour and size is a token at the top of `dashboard/app/globals.css`. Change the
tokens and the whole dashboard follows. Keep text contrast at WCAG AA or better.
