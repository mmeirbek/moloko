"""Builds provider adapters. The only place that knows which adapter serves which kind."""

from __future__ import annotations

import ipaddress
from typing import Literal

import httpx2

from app.core.config import Settings
from app.providers.anthropic_provider import AnthropicProvider
from app.providers.base import ModelProvider
from app.providers.claude_code_provider import ClaudeCodeProvider
from app.providers.codex_provider import CodexProvider
from app.providers.mock_provider import MockProvider
from app.providers.openai_provider import OpenAIProvider

ProviderKind = Literal["openai", "anthropic", "mock", "codex", "claude_code"]
PROVIDER_KINDS: tuple[ProviderKind, ...] = ("openai", "anthropic", "mock", "codex", "claude_code")


def available_kinds(settings: Settings) -> list[ProviderKind]:
    return [
        k
        for k in PROVIDER_KINDS
        if (k != "mock" or settings.enable_mock_provider)
        and (k != "codex" or settings.codex_url)
        and (k != "claude_code" or settings.claude_code_url)
        and (k != "anthropic" or settings.allow_paid_api_keys)
    ]


def runs_app_tools(kind: str) -> bool:
    """Whether moloko's own tools (chat memory tools) reach the model. Codex and Claude Code
    run their own agent with their own tools and ignore ours."""
    return kind not in ("codex", "claude_code")


_LOCAL_HOSTS = ("localhost", "127.0.0.1", "host.docker.internal", "ollama")
_TAILSCALE = ipaddress.ip_network("100.64.0.0/10")


def on_this_network(base_url: str) -> bool:
    """A model served on this machine or the owner's private network (e.g. Ollama): free, and
    the only kind of address that may use plain http://."""
    from urllib.parse import urlparse

    host = (urlparse(base_url).hostname or "").lower()
    if host in _LOCAL_HOSTS or host.endswith((".local", ".ts.net")):
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    # 100.64.0.0/10 is where Tailscale puts the owner's other devices (a Mac serving a model).
    return address.is_private or address in _TAILSCALE


_THIS_MACHINE = ("localhost", "127.0.0.1", "::1", "host.docker.internal", "ollama")
_DOCKER_BRIDGES = ipaddress.ip_network("172.16.0.0/12")


def on_this_machine(base_url: str) -> bool:
    """A model served on the machine moloko runs on: its own host, or the host seen from a
    container (a Docker bridge gateway, 172.16.0.0/12). Not the owner's other devices."""
    from urllib.parse import urlparse

    host = (urlparse(base_url).hostname or "").lower()
    if host in _THIS_MACHINE:
        return True
    try:
        return ipaddress.ip_address(host) in _DOCKER_BRIDGES
    except ValueError:
        return False


def served_here(kind: str, base_url: str | None) -> bool:
    """A model the owner serves on the machine moloko runs on (Ollama on the laptop)."""
    return kind == "openai" and bool(base_url) and on_this_machine(base_url or "")


def on_owners_hardware(kind: str, base_url: str | None) -> bool:
    """A model the owner serves himself (Ollama on his laptop or Mac): small and slow, so it is
    asked not to think first and the chat gives it a lean prompt (services/chat.py)."""
    return kind == "openai" and bool(base_url) and on_this_network(base_url or "")


def is_paid(kind: str, base_url: str | None, model: str | None = None) -> bool:
    """A provider billed per token through an API key: Anthropic, and the OpenAI-type
    API unless it is one of the free platforms or a model running on this network. With
    ``model``: on a free platform, a model outside its free list is paid too."""
    if kind == "anthropic":
        return True
    if kind != "openai":
        return False  # codex, claude_code (subscription sign-ins), mock
    if not base_url:
        return True  # the official OpenAI API
    from app.providers.free_catalog import is_free_model, preset_for

    if preset_for(base_url) is not None:
        return model is not None and not is_free_model(base_url, model)
    return not on_this_network(base_url)  # any public endpoint may bill


def paid_blocked(
    settings: Settings, kind: str, base_url: str | None, model: str | None = None
) -> bool:
    return not settings.allow_paid_api_keys and is_paid(kind, base_url, model)


def env_api_key(kind: str, settings: Settings) -> str | None:
    if not settings.allow_paid_api_keys:
        return None  # the fallback keys are for the paid APIs
    secret = {"openai": settings.openai_api_key, "anthropic": settings.anthropic_api_key}.get(kind)
    return secret.get_secret_value() if secret else None


def build_provider(
    kind: str,
    *,
    api_key: str | None,
    base_url: str | None,
    settings: Settings,
    http_client: httpx2.AsyncClient | None = None,
) -> ModelProvider:
    timeout = settings.provider_timeout_seconds
    if kind == "mock":
        return MockProvider()
    if kind == "codex":  # signed in with ChatGPT inside the codex service: no API key here
        return CodexProvider(settings)
    if kind == "claude_code":  # signed in with Claude inside the claude-code service: no key
        return ClaudeCodeProvider(settings)
    if not api_key:
        from app.providers.base import ProviderError

        raise ProviderError("auth_failed", "no API key configured", provider=kind)
    if kind == "openai":
        # Thinking first would cost 10-15 s before every answer of gemma4:12b on the Mac.
        return OpenAIProvider(
            api_key,
            base_url=base_url,
            timeout=timeout,
            http_client=http_client,
            thinking=not on_owners_hardware(kind, base_url),
        )
    if kind == "anthropic":
        return AnthropicProvider(
            api_key,
            base_url=base_url,
            timeout=timeout,
            http_client=http_client,
            prompt_cache=settings.anthropic_prompt_cache,
        )
    raise ValueError(f"unknown provider kind: {kind}")
