"""The Codex and Claude Code services go out only through the `egress-cli` proxy
(docker-compose.yml): their networks, their proxy settings, and the proxy's tunnels."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml  # type: ignore[import-untyped]

from app.sandbox.egress import EgressProxy, serve

COMPOSE: dict[str, Any] = yaml.safe_load(
    (Path(__file__).resolve().parents[3] / "docker-compose.yml").read_text()
)
SERVICES: dict[str, Any] = COMPOSE["services"]
NETWORKS: dict[str, Any] = COMPOSE["networks"]
CLI_SERVICES = ("codex", "claude-code")
PROXY = "http://egress-cli:3128"


def members(network: str) -> set[str]:
    return {name for name, spec in SERVICES.items() if network in (spec.get("networks") or [])}


def backend_default(name: str) -> str:
    """The default of a backend setting in x-backend-env (``${NAME-default}``)."""
    match = re.fullmatch(r"\$\{\w+:?-(.*)\}", COMPOSE["x-backend-env"][name])
    assert match, name
    return match.group(1)


def test_cli_services_have_no_way_out_but_the_proxy() -> None:
    for name in CLI_SERVICES:
        for network in SERVICES[name]["networks"]:
            spec = NETWORKS[network] or {}
            assert spec.get("internal") is True, (name, network)
            # no address of the host on it: its bridge address would answer (its SSH server)
            options = spec.get("driver_opts") or {}
            assert options.get("com.docker.network.bridge.inhibit_ipv4") == "true", network
            assert members(network) - {name} <= {"backend", "worker", "egress-cli"}
    proxy = SERVICES["egress-cli"]
    assert proxy["command"] == ["python", "-m", "app.sandbox.egress"]
    assert "edge" in proxy["networks"]
    assert proxy["environment"]["EGRESS_ALLOWED_HOSTS"] == "${CLI_EGRESS_HOSTS:-}"
    # the two CLIs never share a network (one cannot reach the other's service)
    codex, claude = (set(SERVICES[n]["networks"]) for n in CLI_SERVICES)
    assert not codex & claude


def test_cli_services_use_the_proxy_but_reach_moloko_directly() -> None:
    backend_hosts = {
        urlsplit(backend_default(setting)).hostname for setting in ("AGENT_GIT_URL", "CHAT_MCP_URL")
    }
    for name in CLI_SERVICES:
        env = SERVICES[name]["environment"]
        for var in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy"):
            assert env[var] == PROXY, (name, var)
        for var in ("NO_PROXY", "no_proxy"):
            bypass = set(env[var].split(","))
            assert backend_hosts | {"localhost", "127.0.0.1"} <= bypass, (name, var)
            assert "egress-cli" not in bypass


async def test_a_tunnel_without_a_byte_limit_carries_a_long_two_way_stream() -> None:
    """What a CLI does through the proxy: one CONNECT tunnel (a websocket, an HTTP/2
    connection) that goes back and forth for a whole run, past the browser's byte limit."""

    async def echo(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        while data := await reader.read(65_536):
            writer.write(data)
            await writer.drain()
        writer.close()

    origin = await asyncio.start_server(echo, "127.0.0.1", 0)
    port = origin.sockets[0].getsockname()[1]
    proxy = EgressProxy(
        allowed_ports=(port,),
        max_bytes=0,
        resolver=lambda h, p: asyncio.sleep(0, ["127.0.0.1"]),
        allow_private=True,  # the test origin is on loopback
    )
    server = await serve(proxy, "127.0.0.1", 0)
    reader, writer = await asyncio.open_connection("127.0.0.1", server.sockets[0].getsockname()[1])
    try:
        writer.write(f"CONNECT api.test:{port} HTTP/1.1\r\n\r\n".encode())
        assert b" 200 " in await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 5)
        chunk = b"x" * 1_000_000
        for _ in range(40):  # 80 MB both ways, more than any per-connection limit we set
            writer.write(chunk)
            await writer.drain()
            assert await asyncio.wait_for(reader.readexactly(len(chunk)), 5) == chunk
    finally:
        writer.close()
        server.close()
        origin.close()
