"""Which Piper voice reads a part: the request's voice → a gender → that language's voice.

moloko's roles store an OpenAI voice name (coral, onyx…), so those names map to a gender.
A Piper voice id (``ru_RU-dmitri-medium``) is used as is for text in its own language.
"""

from __future__ import annotations

from tts_piper.config import Config

FEMALE = frozenset({"alloy", "coral", "nova", "sage", "shimmer", "marin", "female", "woman"})
MALE = frozenset({"ash", "ballad", "cedar", "echo", "fable", "onyx", "verse", "male", "man"})


def gender_of(voice: str, default: str, config: Config | None = None) -> str:
    name = voice.strip().lower()
    if config is not None:
        for genders in config.voices.values():
            for gender, voice_id in genders.items():
                if voice_id.lower() == name:
                    return gender
    if name in FEMALE:
        return "female"
    if name in MALE:
        return "male"
    return default


def pick(config: Config, voice: str, language: str, installed: set[str]) -> str:
    """The voice id for ``language``; ``installed`` = voice ids found on disk."""
    lang = language if language in config.voices else config.default_language
    requested = voice.strip()
    if requested in installed and requested.split("_", 1)[0].lower() == lang:
        return requested
    return config.voices[lang][gender_of(requested, config.default_gender, config)]
