# Office art credits

Everything in this folder comes from **Pixel Agents** — https://github.com/pixel-agents-hq/pixel-agents
(commit `4dd14d612fd37d89ffbbc977959f572395c4eec8`), MIT License, © 2026 Pablo De Lucca.
The licence text is in `LICENSE-pixel-agents.txt` next to this file.

- `furniture/`, `tiles/` — Pixel Agents' own furniture, floor and wall art
  (`webview-ui/public/assets/`), copied unchanged. Floors and walls are recoloured at runtime with
  Pixel Agents' Colorize algorithm.
- `characters/char_NN.png` — character sheets composed from Pixel Agents' wardrobe
  (`webview-ui/src/characters/art/`) with Pixel Agents' own renderer by
  `infrastructure/scripts/office/bake-characters.mts`. 00–05 are Pixel Agents' default cast,
  06–11 are new outfits from the same wardrobe.
- The character art is based on **Metro City** by **JIK-A-4**
  (https://jik-a-4.itch.io/metrocity-free-topdown-character-pack), released as CC0. Thank you!

Not used: Pixel Agents' pets (the moloko office has no animals) and the commercial Donarg tileset
(it is not in their repository and must never be committed).
