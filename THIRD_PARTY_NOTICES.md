# Third-party notices

moloko depends on open-source packages listed (with versions and licenses) in the
dependency register in `docs/decisions.md`. Those are used as packages and keep
their own license files inside `node_modules/` / the Python environment.

This file lists **source code adapted into this repository**. Code from REFERENCE
repositories (see `docs/external-repositories.md`) must never be copied without
being listed here with its license notice.

## shadcn/ui

Component patterns in `apps/web/components/ui/` (`button.tsx`, `input.tsx`,
`card.tsx`) are adapted from shadcn/ui — https://github.com/shadcn-ui/ui

```
MIT License

Copyright (c) 2023 shadcn

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Pixel Agents

The office art in `apps/web/public/office/` (furniture, floors, walls, and character sheets baked
from its wardrobe by `infrastructure/scripts/office/bake-characters.mts`) comes from Pixel Agents —
https://github.com/pixel-agents-hq/pixel-agents (commit `4dd14d6`). The Colorize algorithm in
`apps/web/features/office/render/colorize.ts` is adapted from its `webview-ui/src/office/colorize.ts`,
and the office renderer follows its conventions (tile size, draw order, seated offset). The licence
text is also kept next to the art (`apps/web/public/office/LICENSE-pixel-agents.txt`).

The character art is based on **Metro City** by **JIK-A-4**
(https://jik-a-4.itch.io/metrocity-free-topdown-character-pack), released as CC0 — credited with
thanks although no attribution is required.

```
MIT License

Copyright (c) 2026 Pablo De Lucca

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```


## lucide-react

The interface icons (`apps/web/components/icons.tsx`) come from the npm package
`lucide-react` 1.66.0 (https://github.com/lucide-icons/lucide), ISC License; some icons
derive from Feather (MIT). The license as shipped with the package:

```
ISC License

Copyright (c) 2026 Lucide Icons and Contributors

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

---

The following Lucide icons are derived from the Feather project:

airplay, alert-circle, alert-octagon, alert-triangle, aperture, arrow-down-circle, arrow-down-left, arrow-down-right, arrow-down, arrow-left-circle, arrow-left, arrow-right-circle, arrow-right, arrow-up-circle, arrow-up-left, arrow-up-right, arrow-up, at-sign, calendar, cast, check, chevron-down, chevron-left, chevron-right, chevron-up, chevrons-down, chevrons-left, chevrons-right, chevrons-up, circle, clipboard, clock, code, columns, command, compass, corner-down-left, corner-down-right, corner-left-down, corner-left-up, corner-right-down, corner-right-up, corner-up-left, corner-up-right, crosshair, database, divide-circle, divide-square, dollar-sign, download, external-link, feather, frown, hash, headphones, help-circle, info, italic, key, layout, life-buoy, link-2, link, loader, lock, log-in, log-out, maximize, meh, minimize, minimize-2, minus-circle, minus-square, minus, monitor, moon, more-horizontal, more-vertical, move, music, navigation-2, navigation, octagon, pause-circle, percent, plus-circle, plus-square, plus, power, radio, rss, search, server, share, shopping-bag, sidebar, smartphone, smile, square, table-2, tablet, target, terminal, trash-2, trash, triangle, tv, type, upload, x-circle, x-octagon, x-square, x, zoom-in, zoom-out

The MIT License (MIT) (for the icons listed above)

Copyright (c) 2013-present Cole Bemis

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## faster-whisper

`decode_audio()` in `apps/stt/stt_server/engine.py` is adapted from `faster_whisper/audio.py`
of faster-whisper 1.2.1 (https://github.com/SYSTRAN/faster-whisper), rewritten for the
PyAV 19 API. faster-whisper itself is a dependency of `apps/stt` (pinned in its `uv.lock`).

```
MIT License

Copyright (c) 2023 SYSTRAN

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

Whisper model weights (OpenAI, MIT; CTranslate2 conversions) are downloaded at run time
by the `stt-models` service and are not part of this repository.

## GigaAM v4 (MIT) and onnx-asr (MIT)

`apps/stt` recognises Russian and English with GigaAM v4 by Sber / SaluteDevices
(https://github.com/salute-developers/GigaAM, https://huggingface.co/ai-sage/GigaAM-v4), in the
ONNX conversion `istupakov/gigaam-v4-onnx` (commit `a1aca9f`, int8, SHA-256 checked). The weights
are downloaded at run time by the `stt-models` service and are not part of this repository.
They run through onnx-asr by Ilya Stupakov (https://github.com/istupakov/onnx-asr), a
dependency of `apps/stt` pinned to a commit in its `uv.lock`; it is not copied here.

```
MIT License

Copyright (c) 2026 Giga  (GigaAM v4 and its ONNX conversion)
Copyright (c) 2025 Ilya Stupakov  (onnx-asr)

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Hugging Face text-embeddings-inference (Apache-2.0) and BAAI/bge-m3 (MIT)

The optional `embed` and `embed-models` services run the official CPU image
`ghcr.io/huggingface/text-embeddings-inference:cpu-1.10.1` (pinned by digest), unmodified;
it is pulled from the registry and not part of this repository. Copyright Hugging Face, Inc.
Licensed under the Apache License, Version 2.0:
https://github.com/huggingface/text-embeddings-inference/blob/main/LICENSE

The embedding model BAAI/bge-m3 (https://huggingface.co/BAAI/bge-m3, commit `5617a9f`, ONNX
weights, SHA-256 checked by `infrastructure/embed/download.sh`) is downloaded at run time into
the `embed-models` volume and is not part of this repository. Copyright Beijing Academy of
Artificial Intelligence (BAAI). MIT License.

## Ark Pixel Font

The text and code fonts (`apps/web/app/fonts/ArkPixel12.woff2`, `ArkPixel12Mono.woff2`) are
subsets of Ark Pixel Font 12px by TakWolf (https://github.com/TakWolf/ark-pixel-font,
release 2026.10.25), made by `apps/web/scripts/subset-ark.py`. They are licensed under the
SIL Open Font License 1.1; the full licence text is in `apps/web/app/fonts/ArkPixel-OFL.txt`.
Copyright (c) 2021, TakWolf (https://takwolf.com). The fonts keep their names.

## Assets

No third-party art assets. All Pixel Office art is original and drawn in code; every
asset is listed with its source and license in `apps/web/assets/MANIFEST.md`
(spec 18.2). The brand logo belongs to the owner. The heading font, Moloko Pixel, is our own:
drawn for moloko after the logo's lettering (`apps/web/scripts/make-font.py`).

## tashfeenahmed/freellmapi — reference only (MIT)

Read on 2026-11-03 (commit 741d030) for its list of free-tier platforms, their OpenAI-compatible
addresses, its per-provider terms-of-service review and its model ranks. No code was copied;
`apps/api/app/providers/free_catalog.py` and `model_profiles.py` are our own.
Copyright (c) Tashfeen Ahmed — MIT License.

## openai/codex — Codex CLI (Apache-2.0)

The release binary of Codex CLI 0.166.0 is included, unmodified, in the `codex` container image
(`infrastructure/docker/codex.Dockerfile`). Copyright 2025 OpenAI. Licensed under the Apache
License, Version 2.0: https://github.com/openai/codex/blob/main/LICENSE

## @anthropic-ai/claude-code — Claude Code CLI (proprietary, Anthropic)

The `claude-code` container image (`infrastructure/docker/claude-code.Dockerfile`) installs the
npm package `@anthropic-ai/claude-code` 2.1.331, unmodified, at build time (pinned by
`infrastructure/docker/claude-code/package-lock.json`). It is not part of this repository and is
not redistributed by it. «© Anthropic PBC. All rights reserved. Use is subject to the Legal
Agreements outlined here: https://code.claude.com/docs/en/legal-and-compliance» — for a Claude
Pro/Max plan, Anthropic's Consumer Terms of Service.

## Stockfish — chess engine (GPL-3.0), a separate program

The official release binary of Stockfish sf_19 (https://github.com/official-stockfish/Stockfish)
is included, unmodified, in the `chess` container image (`infrastructure/docker/chess.Dockerfile`)
and run as its own process; moloko talks to it over the UCI text protocol on stdin/stdout and
neither copies nor links any of its code (an aggregate under GPL-3.0 §5). Its licence and authors
list are copied into the image at `/licenses/stockfish/` (`Copying.txt`, `AUTHORS`). Copyright
the Stockfish developers. The image is built on the owner's machine and not distributed; anyone
who distributes it must also offer Stockfish's corresponding source (the tag `sf_19` above).

## Lc0 and the Maia networks — the human-like chess opponent (GPL-3.0), a separate program

Lc0 v0.32.1 (https://github.com/LeelaChessZero/lc0, GPL-3.0) is built unmodified from that tag in
the `chess` image and run as its own process; moloko talks to it over UCI and neither copies nor
links any of its code. It is compiled with Eigen (MPL-2.0, header-only). The Maia weights
maia-1100, 1300, 1400, 1500, 1700 and 1900 (https://github.com/CSSLab/maia-chess, commit
`749204cf`, GPL-3.0; McIlroy-Young, Sen, Kleinberg, Anderson, "Aligning Superhuman AI with Human
Behavior: Chess as a Model System", KDD 2020) are data files Lc0 loads from `/opt/maia`. Both
licences are copied into the image (`/licenses/lc0/COPYING`, `/licenses/maia/LICENSE`). The image
is built on the owner's machine and not distributed; anyone who distributes it must also offer
the corresponding source (the Lc0 tag and the Maia commit above).

## Piper — speech synthesis (GPL-3.0-or-later), a separate program

The `tts-ru` container image (`infrastructure/docker/tts-piper.Dockerfile`) installs the
`piper-tts` 1.9.0 package from PyPI (https://github.com/OHF-Voice/piper1-gpl, with its bundled
espeak-ng, GPL-3.0-or-later), unmodified, and runs its own HTTP server
(`python -m piper_tts.http_server`) as a separate process inside the container. moloko's wrapper
(`apps/tts-piper`) talks to it over HTTP on 127.0.0.1 and neither copies, imports nor links any
of its code (an aggregate under GPL-3.0 §5). Its licence is in the image at
`/app/.venv/lib/python3.12/site-packages/piper_tts-1.9.0.dist-info/licenses/`. Copyright the
Piper authors (Michael Hansen and contributors). The image is built on the owner's machine and
not distributed; anyone who distributes it must also offer Piper's corresponding source (the
`piper-tts` 1.9.0 sdist on PyPI or the tag in the repository above).

## Piper voices (rhasspy/piper-voices)

Five voice models from https://huggingface.co/rhasspy/piper-voices (commit `9642c3d`) are
downloaded at image build time (`apps/tts-piper/voices.lock`, SHA-256 checked); they are not in
this repository. Each voice's `MODEL_CARD` is copied next to it in the image (`/voices/`).
- `ru_RU-denis-medium`, `ru_RU-dmitri-medium` — datasets CC0 (https://github.com/OHF-Voice/voice-datasets);
  dmitri is fine-tuned from the hifi_tts_92 base (Hi-Fi TTS, CC BY 4.0: credit "Hi-Fi TTS,
  Bakhturina et al., 2021" when it is published).
- `ru_RU-irina-medium` — dataset from RHVoice, licence **unknown** per its model card; private use only.
- `en_US-norman-medium`, `en_US-ljspeech-medium` — public domain recordings (LibriVox; LJ Speech).

## pi-heif (BSD-3-Clause) with libheif and libde265 (LGPL-3.0), and Pillow (MIT-CMU)

Used as PyPI packages in the backend image to decode iPhone HEIC photos
(`apps/api/app/services/images.py`); not copied or modified. pi-heif 1.4.0
(https://github.com/bigcat88/pillow_heif) is BSD-3-Clause; its binary wheel bundles libheif
(https://github.com/strukturag/libheif) and libde265 (https://github.com/strukturag/libde265),
both LGPL-3.0, as unmodified shared libraries — their licence texts and source links ship with the
wheel (`pi_heif-*.dist-info/licenses/LICENSES_bundled.txt`). Pillow 13.0.0
(https://github.com/python-pillow/Pillow) is under the MIT-CMU licence, Copyright © 1997-2011 by
Secret Labs AB, © 1995-2011 by Fredrik Lundh and contributors, © 2010 by Jeffrey 'Alex' Clark and
contributors; the full text ships with the package (`pillow-*.dist-info/licenses/LICENSE`).

## lameenc (LGPL-3.0-or-later)

Used as a PyPI package (1.9.0, bundles LAME) in the `tts-ru` image to encode MP3; not copied or
modified. Licence text ships with the package.

## chess.js (BSD-2-Clause)

Used as an npm package (1.4.0) by the `chess` service and the web app; not copied.
Copyright (c) 2025, Jeff Hlywa (jhlywa@gmail.com). All rights reserved. Redistribution and use
in source and binary forms, with or without modification, are permitted under the BSD 2-Clause
licence, whose full text ships with the package (`node_modules/chess.js/LICENSE`).

## react-chessboard (MIT)

Used as an npm package (5.12.4, with @dnd-kit, MIT) for the boards in the web app — the game
review and the teacher's interactive board (drag, tap, arrows); not copied.
Copyright (c) 2022 Ryan Gregory — https://github.com/Clariity/react-chessboard

## FFmpeg — video and audio (LGPL-2.1+ / GPL-2.0+ build), a separate program

The `render` container image (`infrastructure/docker/render.Dockerfile`) installs Debian's
`ffmpeg` package (https://ffmpeg.org), unmodified, with its libraries (libx264, libass, …). The
render service runs `ffmpeg` / `ffprobe` as separate processes and neither copies nor links any
of their code. Debian's build is licensed GPL-2.0-or-later as a whole (it enables GPL parts such
as libx264); the licence texts are in the image at `/usr/share/doc/ffmpeg/copyright` and
`/usr/share/common-licenses/`. Copyright the FFmpeg developers. The image is built on the owner's
machine and not distributed; anyone who distributes it must also offer the corresponding source
(Debian's `ffmpeg` source package of the installed version).

## Montserrat — caption font (SIL Open Font License 1.1)

The captions of rendered videos use Montserrat, installed in the `render` image from Debian's
`fonts-montserrat` package; the font files are not in this repository. Copyright 2011 The
Montserrat Project Authors (https://github.com/JulietaUla/Montserrat). Licensed under the SIL
Open Font License, Version 1.1 (https://openfontlicense.org); the licence text is in the image at
`/usr/share/doc/fonts-montserrat/copyright`. Text drawn in a font into a video is not a
derivative of the font.

## Stock clips — Pexels and Pixabay (optional, the owner's own keys)

Only when the owner adds `PEXELS_API_KEY` / `PIXABAY_API_KEY`. Clips are downloaded on request
under the Pexels License (https://www.pexels.com/license/) and the Pixabay Content License
(https://pixabay.com/service/license-summary/); the author and source link are stored with each
clip and shown on the project. Nothing from these services ships with moloko.

## Tauri app template

The skeleton of `apps/desktop/src-tauri` (`main.rs` calling `lib.rs::run`, `build.rs`, the
`tauri.conf.json` layout) follows the `create-tauri-app` template —
https://github.com/tauri-apps/create-tauri-app — licensed MIT OR Apache-2.0
(Copyright (c) 2017 - Present Tauri Apps Contributors). No other Tauri code is copied; Tauri
itself is a dependency (see the register in `docs/decisions.md`).

## Capacitor app templates (MIT)

`apps/mobile/android` and `apps/mobile/ios` were generated by `npx cap add android|ios` from the
templates in `@capacitor/cli` 8.6.3 and then edited (our code: `MolokoShellPlugin.java`,
`ShellRules.java`, `MolokoShell.swift`, `ShellRules.swift`, manifest/Info.plist entries).
Capacitor (`@capacitor/core`, `/android`, `/ios`, `/cli`) is a dependency, not copied.
https://github.com/ionic-team/capacitor

```
MIT License

Copyright (c) 2017-present Drifty Co.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

`apps/mobile/android/gradlew`, `gradlew.bat` and `gradle/wrapper/gradle-wrapper.jar` come from
Gradle (https://gradle.org), Apache License 2.0. The APK bundles AndroidX libraries (Apache
License 2.0, The Android Open Source Project).
