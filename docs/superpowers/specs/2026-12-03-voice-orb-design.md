# Voice orb with emotion colours — design

Issue #104. Stacked on the hands-free voice mode (#94, PR #96).

## What the owner asked for

"Like ChatGPT's voice mode: not a little person, not a creature — something like a drop. No face, no
emotions on a face: it shows emotions with colours. Afraid → light blue, angry → red, happy → yellow,
grey by default, and a few more." Faces, VRM characters, low-poly people and a robot orb with a face
were rejected earlier.

## The orb

- One `<canvas>` with a small WebGL fragment shader, no new dependency. A sphere with a soft edge whose
  inside is a slowly flowing cloud: two-octave value noise, domain-warped once, mapped onto a
  three-colour palette (deep, base, light), with gentle shading for volume (lighter at the top left,
  a thin bright rim) and a faint halo outside.
- Motion comes from a handful of uniforms (`flow`, `warp`, `radius`, `glow`, `desat`) eased toward
  targets every frame. Targets come from a pure function of the state and the audio level:
  - idle / listening: slow flow, breathing ~0.2 Hz; the owner's voice swells it.
  - thinking (transcribing, waiting for the model): faster swirl, a soft shimmer, no swelling.
  - speaking: moloko's own voice level (an `AnalyserNode` on the shared `AudioContext`; the device
    voice has no level, so a soft synthetic one) swells it and stirs the inside.
  - paused: almost still and desaturated.
- iPhone 14: DPR capped at 2, two noise octaves, `mediump`, the loop stops when the page is hidden
  and when the screen closes. Lost WebGL context → the fallback.
- Fallback (no WebGL, or `prefers-reduced-motion`): Canvas2D radial gradients in the same palette;
  with reduced motion it is redrawn only while a colour fades.
- Off in settings → the previous simple circle from #94.

## Emotion colours (one table, `features/voice/orb/emotions.ts`)

| emotion | colour |
|---|---|
| neutral (default) | grey |
| joy | yellow |
| fear / anxiety | light blue |
| anger | red |
| sadness | violet |
| surprise | orange |
| care / warmth | green |

Each is three shades so the inside is never a flat fill. A change cross-fades in ~750 ms.

## Where the emotion comes from

- `POST /chats/{id}/messages` gets `emotion_tags: bool` (voice mode with colours on). The server adds
  one instruction to that answer's system prompt: start the reply with `[[emotion:<label>]]` from the
  fixed list, and put a new tag before a sentence when the feeling changes. No extra model call.
- The **server** strips the tags (`services/voice_emotions.py`): a streaming filter holds back text
  that could still become a tag (a tag split across chunks), passes the rest on, and turns each tag
  into an SSE event `message.emotion {message_id, emotion, at}` where `at` is the offset in the clean
  text. The saved content is stripped again as a whole. So a tag never reaches the message text, the
  history, the speech, other devices or Telegram. Unknown labels → neutral; a few synonyms are
  accepted (`happy` → joy).
- A message that waits in line (sent while another answer is written) is answered without tags:
  its colour stays grey. Rare in voice mode; not worth a column.
- The client keeps the marks of the answer, gives each sentence it queues for speech the emotion at
  the point where that sentence started, and the orb changes colour when that sentence starts to
  sound. Between answers (listening) the orb fades back to grey.

## Settings (Settings → AI → voice mode, per device)

- "Animated orb" (on by default); off = the simple circle.
- "Show emotion colours" (on by default); off = always grey and no tags are requested.
