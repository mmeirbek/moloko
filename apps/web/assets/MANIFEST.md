# Asset manifest (spec 18.2)

Every visual asset of the web app, with its source and license.

| Asset | Where | Source | License |
|---|---|---|---|
| **The owner's logo** (cow-in-a-meadow tile + "moloko" wordmark): brand mark, wordmark, favicon, PWA icons | source `assets/brand/logo-source.jpg` (1280×640, the owner's image); `public/brand/logo-tile.png`, `public/brand/wordmark-mask.png`, `public/icons/{favicon-32,icon-192,icon-512,maskable-512,apple-touch-icon}.png`, `app/favicon.ico` (16/32/48) — all cut from it by `scripts/make-brand.py`; composed in `components/brand/logo.tsx`; the tile is also the assistant's avatar in the chat, the phone bar's «Новое» button, the loading screens and the offline page | The owner's own image, cropped (tile corners made transparent, wordmark turned into a mask tinted with the theme colour), palette PNGs | Owner's |
| Notification badge (white silhouette for the Android status bar) | `public/icons/badge-96.png` (generated from the old pixel cow art, removed 2026-12-20) | Original | Owner's (project) |
| Interface icons (67, thin line icons) | `components/icons.tsx` (re-exports, one stroke width) | lucide-react 1.66.0 (npm) | ISC (notice in THIRD_PARTY_NOTICES.md) |
| Milk glass loader (fills and empties, a drop falls in) | `components/layout/milk-glass.tsx` | Original, drawn in code | Owner's (project) |

Third-party: the interface icons (lucide-react, ISC) — the row above; nothing else. Before adding any external asset pack: confirm its license,
ask the owner (docs/external-repositories.md rule 3), keep the style unified, and add a
row here.
