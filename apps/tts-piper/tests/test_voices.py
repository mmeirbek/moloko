"""Role voices (OpenAI names) → Piper voices per language."""

from __future__ import annotations

from dataclasses import replace

from tts_piper.config import Config
from tts_piper.voices import gender_of, pick

INSTALLED = {
    "ru_RU-denis-medium",
    "ru_RU-dmitri-medium",
    "ru_RU-irina-medium",
    "en_US-norman-medium",
    "en_US-ljspeech-medium",
}


def test_openai_names_map_to_genders() -> None:
    assert gender_of("coral", "male") == "female"
    assert gender_of("Nova", "male") == "female"
    assert gender_of("onyx", "female") == "male"
    assert gender_of("", "male") == "male"
    assert gender_of("af_heart", "female") == "female"  # unknown → default


def test_pick_by_language_and_role_voice() -> None:
    config = Config()
    assert pick(config, "coral", "ru", INSTALLED) == "ru_RU-irina-medium"
    assert pick(config, "coral", "en", INSTALLED) == "en_US-ljspeech-medium"
    assert pick(config, "onyx", "ru", INSTALLED) == "ru_RU-denis-medium"
    assert pick(config, "", "en", INSTALLED) == "en_US-norman-medium"
    assert pick(config, "auto", "ru", INSTALLED) == "ru_RU-denis-medium"


def test_a_piper_voice_id_is_used_for_its_own_language_only() -> None:
    config = Config()
    assert pick(config, "ru_RU-dmitri-medium", "ru", INSTALLED) == "ru_RU-dmitri-medium"
    # English text with a Russian voice requested: that language's default voice.
    assert pick(config, "ru_RU-dmitri-medium", "en", INSTALLED) == "en_US-norman-medium"
    # …and a configured female voice keeps its gender across languages.
    assert pick(config, "ru_RU-irina-medium", "en", INSTALLED) == "en_US-ljspeech-medium"
    # Not installed: treated as an unknown name.
    assert pick(config, "ru_RU-ruslan-medium", "ru", INSTALLED) == "ru_RU-denis-medium"


def test_default_gender_and_unknown_language() -> None:
    config = replace(Config(), default_gender="female")
    assert pick(config, "", "ru", INSTALLED) == "ru_RU-irina-medium"
    assert pick(config, "", "de", INSTALLED) == "ru_RU-irina-medium"


def test_config_from_env(monkeypatch) -> None:
    monkeypatch.setenv("PIPER_RU_MALE", "ru_RU-dmitri-medium")
    monkeypatch.setenv("PIPER_DEFAULT_GENDER", "Female")
    monkeypatch.setenv("PIPER_SPEED", "9")
    config = Config.from_env()
    assert config.voices["ru"]["male"] == "ru_RU-dmitri-medium"
    assert config.default_gender == "female"
    assert config.speed == 4.0
    monkeypatch.setenv("PIPER_DEFAULT_GENDER", "robot")
    try:
        Config.from_env()
    except ValueError:
        pass
    else:
        raise AssertionError("a wrong gender must fail")
