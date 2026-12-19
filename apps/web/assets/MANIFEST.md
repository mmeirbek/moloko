# Asset manifest (spec 18.2)

Every visual asset of the web app, with its source and license.

| Asset | Where | Source | License |
|---|---|---|---|
| **The moloko cow** — front view 20×20 (idle, blink, happy, sleep, sad, moo), side view 24×16 (stand, breathe, walk, graze, carry papers, moo, sad, sleep, cheer), seasonal outfits (New Year hat, witch hat, spring flowers) | `features/mascot/cow-art.json` | Original pixel art drawn for moloko, in the spirit of the owner's logo (no pixels copied) | Owner's (project) |
| Milk-bottle progress (12×18) | `features/mascot/milk-bottle.tsx` | Original | Owner's (project) |
| **The owner's logo** (cow-in-a-meadow tile + "moloko" wordmark): brand mark, wordmark, favicon, PWA icons | source `assets/brand/logo-source.jpg` (1280×640, the owner's image); `public/brand/logo-tile.png`, `public/brand/wordmark-mask.png`, `public/icons/{favicon-32,icon-192,icon-512,maskable-512,apple-touch-icon}.png`, `app/favicon.ico` (16/32/48) — all cut from it by `scripts/make-brand.py`; composed in `components/brand/logo.tsx`; the tile is also the assistant's avatar in the chat | The owner's own image, cropped (tile corners made transparent, wordmark turned into a mask tinted with the theme colour), palette PNGs | Owner's |
| Notification badge, offline-page cow | `public/icons/badge-96.png`, `public/icons/cow-sleep.png` (generated from the cow art) | Original | Owner's (project) |
| "Moo" sound | `features/mascot/moo.ts` | Synthesized with Web Audio at runtime (no audio file) | Owner's (project) |
| Heading font **Moloko Pixel** (Latin + Russian + typographic signs, 159 glyphs) | `app/fonts/MolokoPixel.woff2`, built by `scripts/make-font.py` from the bitmaps in `assets/brand/moloko-pixel.txt` | Original pixel font drawn for moloko after the "moloko" lettering of the owner's logo (its grid, strokes, cut corners and spacing; every other letter drawn in that style, nothing taken from another font) | Owner's (project) |
| Interface icons (67, thin line icons) | `components/icons.tsx` (re-exports, one stroke width) | lucide-react 1.66.0 (npm) | ISC (notice in THIRD_PARTY_NOTICES.md) |
| Ark Pixel font files (the interface uses the device's system font since 2026-11-03; kept but no longer loaded since the pixel office was removed, 2026-12-19) | `app/fonts/ArkPixel12.woff2`, `ArkPixel12Mono.woff2` (subset by `scripts/subset-ark.py`) | Ark Pixel Font 12px by TakWolf, release 2026.10.25 | SIL OFL 1.1 (`app/fonts/ArkPixel-OFL.txt`) |
| **Agent faces** (2026-11-03, redrawn the same day as exotic species): 20 animals (Amur tiger, snow leopard, Pallas's cat, fennec fox, red panda, capybara, axolotl, quokka, okapi, tarsier, ring-tailed lemur, Malayan tapir, sea otter, Atlantic puffin, three-toed sloth, platypus, barn owl, saiga, mandrill, emperor tamarin) plus the moloko cow for the Orchestrator × 8 accessories (none, shades, backwards cap, headphones, party hat, bow tie, round glasses, beanie; the crown is the Orchestrator's) × 4 expressions (happy, smug, side-eye, dot) on 8 soft backdrops, flat 64×64 SVG; moods drawn on top (wide eyes and a question, eyes up and thought dots, ^^ and sparkles, sad eyes and a tear, closed eyes and Zz) with CSS blink / bob / hop animations (`globals.css`, off for reduced motion); the «Случайное» die in the animal picker | `features/agents/agent-avatar.tsx`, `features/agents/animal-picker.tsx`, assignment and moods in `features/agents/agent-looks.ts` | Original, drawn in code for moloko (no photos or meme images copied) | Owner's (project) |
| Milk glass loader (fills and empties, a drop falls in) | `features/mascot/milk-glass.tsx` | Original, drawn in code | Owner's (project) |

Third-party: the interface icons (lucide-react, ISC) and the Ark Pixel font files (OFL) — the rows above; nothing else. Before adding any external asset pack: confirm its license,
ask the owner (docs/external-repositories.md rule 3), keep the style unified, and add a
row here.
