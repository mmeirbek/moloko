"""Free tiers of official APIs (presets taken from freellmapi's list)."""

from __future__ import annotations

from app.providers.base import ModelInfo
from app.providers.free_catalog import BY_KEY, FREE_PROVIDERS, free_models, preset_for


def ids(models: list[ModelInfo]) -> list[str]:
    return [m.id for m in models]


def test_presets_are_official_https_apis_with_a_key_page() -> None:
    assert {"google", "groq", "cerebras", "mistral", "openrouter"} <= set(BY_KEY)
    assert "cohere" not in BY_KEY  # its terms forbid personal use
    assert "github" not in BY_KEY  # GitHub Models retired 2026-07-30
    assert "ollama" not in BY_KEY  # Ollama Cloud bills per token now
    assert preset_for("https://ollama.com/v1") is None  # so it counts as paid
    for p in FREE_PROVIDERS:
        assert p.base_url.startswith("https://") and p.key_url.startswith("https://")
        assert preset_for(p.base_url.replace("{account_id}", "abc")) is p
    assert preset_for("https://api.openai.com/v1") is None
    assert preset_for(None) is None


def test_only_free_chat_models_are_imported() -> None:
    listed = [ModelInfo(i) for i in ("deepseek/deepseek-v3.1:free", "openai/gpt-5", "x/embed:free")]
    assert ids(free_models("https://openrouter.ai/api/v1", listed)) == [
        "deepseek/deepseek-v3.1:free"
    ]
    gemini = [ModelInfo(i) for i in ("models/gemini-2.5-pro", "models/text-embedding-004")]
    assert ids(free_models("https://generativelanguage.googleapis.com/v1beta/openai", gemini)) == [
        "gemini-2.5-pro"
    ]
    groq = [ModelInfo(i) for i in ("llama-3.3-70b-versatile", "whisper-large-v3")]
    assert ids(free_models("https://api.groq.com/openai/v1", groq)) == ["llama-3.3-70b-versatile"]
    # a platform that lists nothing: its known models
    assert "glm-4.5-flash" in ids(free_models("https://open.bigmodel.cn/api/paas/v4", []))
    # not a free platform: untouched
    assert ids(free_models("https://api.openai.com/v1", listed)) == ids(listed)
