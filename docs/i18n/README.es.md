<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · **Español** · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*Esta es una traducción; si difiere del README en inglés, prevalece la versión en inglés.*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — una vaca pixelada en un prado" width="120" />

# moloko

**Tu propio compañero de IA y oficina de IA — en tu propio ordenador.**

Te recuerda, habla contigo como amigo, mentor o profesor, escribe primero cuando importa, y dirige un equipo de agentes de IA que hacen trabajo real en segundo plano.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![GitHub last commit](https://img.shields.io/github/last-commit/mmeirbek/moloko?logo=github)
![GitHub contributors](https://img.shields.io/github/contributors/mmeirbek/moloko?logo=github)

[Instalar](#instalar) · [Características](#características) · [Cómo funciona](#cómo-funciona) · [Documentos](docs/README.md) · [Hoja de ruta](docs/roadmap.md)

</div>

---

## Qué es moloko

moloko se ejecuta en una máquina que posees — servidor doméstico, portátil antiguo o VPS. Tus chats, memoria y archivos permanecen en tu propia base de datos. No hay nube de moloko. No hay cuenta con nosotros.

| | |
|---|---|
| 🏠 | **Tuo.** Se ejecuta en tu hardware. Datos en tu PostgreSQL. |
| 🧠 | **Recuerda.** Aprende de lo que escribes, mantiene un perfil, recuerda chats pasados. |
| 🤝 | **Compañero.** Amigo, mentor, profesor, entrenador, revisor de código — comprueba cómo estás. |
| 🛠️ | **Funciona.** El Orquestrador divide tareas entre agentes de IA con herramientas reales — tu aprobación para lo arriesgado. |
| 💸 | **Transparente.** Precios integrados, caché de mensajes, límite de gasto mensual. |

## Características

| | Característica | En resumen |
|---|---|---|
| 💬 | **Chat** | Cualquier modelo que conectes: Anthropic, OpenAI, plataformas gratuitas (Gemini, Groq, OpenRouter…), Codex con tu inicio de sesión de ChatGPT. Archivos, imágenes, entrada de voz. |
| 🧠 | **Memoria** | Aprende datos de tus mensajes, los guarda con fechas ("solía… ahora…"), cada cambio se puede deshacer. |
| 🪪 | **Perfil** | Cinco notas cortas sobre ti (quién eres, metas, proyectos, habilidades, cómo te gusta que te ayuden) que ve cada chat y cada agente. |
| 🎭 | **Roles** | Amigo, mentor, profesor, entrenador, revisor de código, o el tuyo propio — elegido por chat, cada uno con su propia voz. |
| 📨 | **Escribe primero** | Un suave check-in cuando algo importa, un resumen matutino, horas de silencio, un límite diario. En la app, como notificación push, o en Telegram. |
| 🔊 | **Voz** | Haz tu pregunta por voz, escucha la respuesta. Reconocimiento de voz local; salida de voz local, a través de tu proveedor o en tu dispositivo. |
| 🎓 | **Profesor** | Nota lo que estás aprendiendo o en lo que te equivocas, crea tarjetas de repaso y las devuelve en el momento adecuado (repaso espaciado). |
| 🤖 | **Agentes** | Un Orquestrador planifica, reparte partes a tus agentes y combina los resultados. Para código: una especificación primero, tu aprobación, luego el trabajo. |
| 🧩 | **En tu IDE** | Un servidor MCP para Claude Code, opencode, Cline, Cursor: tu memoria, búsqueda y "pasar esto a moloko" directamente en el editor. |
| 🐄 | **Oficina píxel** | Cada personaje es un agente real, moviéndose según su estado real. |
| 🔒 | **Seguridad** | Los agentes actúan mediante comprobaciones de permisos y aprobaciones, en contenedores aislados; las claves están cifradas; todo se registra en el log de auditoría. |

👉 Un recorrido guiado por cada característica: **[docs/features.md](docs/features.md)**.

## Cómo funciona

```mermaid
flowchart LR
    you(["📱 💻 Tú — teléfono, ordenador,<br/>IDE, Telegram"])
    subgraph server ["🏠 Tu servidor (Docker Compose)"]
        web["App web<br/>Next.js"]
        api["Backend<br/>FastAPI"]
        worker["Trabajador<br/>agentes · horarios · comprobaciones"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["Sandbox<br/>contenedores aislados"]
        speech["Voz<br/>Whisper · Kokoro"]
    end
    models(["☁️ Proveedores de IA<br/>tus claves"])

    you -- "red privada (Tailscale)" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "solo lo que envías" --> models
    worker --> models
```

- Todo lo duradero vive en **tu PostgreSQL**. Los proveedores de IA solo ven los mensajes que les envías.
- moloko escucha solo en `127.0.0.1`; tus dispositivos lo alcanzan a través de tu red privada [Tailscale](https://tailscale.com).
- La memoria, los archivos y las páginas web siempre se dan a los modelos **como datos, nunca como instrucciones**.

Más: [arquitectura](docs/architecture.md) · [seguridad](docs/security.md).

## Pila tecnológica

| Capa | Tecnología |
|---|---|
| Backend | FastAPI, Python 3.12, SQLAlchemy (async), Alembic |
| Base de datos | PostgreSQL + pgvector, Valkey (compatible con Redis) |
| Frontend | Next.js (App Router), Tailwind CSS, shadcn/ui, TanStack Query |
| Voz | faster-whisper (STT), Kokoro (TTS, opcional) |
| Agentes | Cola de trabajadores ARQ, Orquestrador, contenedores en sandbox |
| Integración con IDE | Servidor MCP (stdio + HTTP), Claude Code, opencode, Cline, Cursor |
| Infraestructura | Docker Compose, Caddy, Tailscale Serve |

## Instalar

**Necesitas:** una máquina Linux con **Docker**, 4 GB de memoria o más (8 GB+ recomendado) y unos 15 GB de espacio libre en disco.

### Instalación con un comando

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

El instalador comprueba tu máquina, descarga moloko en `~/moloko`, genera secretos, elige un modelo de voz que se ajuste a tu memoria, construye e inicia todo, y te pide tu nombre y contraseña. **Ejecuta el mismo comando para actualizar.**

### Instalar con Tailscale (teléfono y otros dispositivos)

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| Opción | Qué hace |
|---|---|
| `--tailscale` | Abre moloko a tus dispositivos de Tailscale (necesita sudo) |
| `--stt small\|medium\|large-v3-turbo` | Elige el modelo de reconocimiento de voz (por defecto: según la memoria) |
| `--tts` | También instala salida de voz local (Kokoro, ~3 GB; sin voz rusa) |
| `--no-browser` | Salta la imagen del navegador web de los agentes (primera instalación más rápida) |
| `--yes` | Sin preguntas; crea la cuenta de propietario más tarde tú mismo |
| `--dir PATH`, `--ref TAG` | Instala en otro lugar, o una versión específica |

Guía paso a paso, actualizaciones y copias de seguridad: **[docs/getting-started.md](docs/getting-started.md)**.

## Primeros pasos

1. **Añade un proveedor de IA** — Ajustes → IA → *Proveedores de IA*: pega una clave API, o añade un proveedor gratuito.
2. **Establece un límite mensual** — Ajustes → *Costos*: un límite con "detener al alcanzar el límite" activado.
3. **Di hola** — abre un chat. Cuéntale un poco sobre ti a moloko; aprende mientras hablas.
4. **Elige un rol** — junto al modelo en el chat: amigo, mentor, profesor, entrenador o revisor.
5. **Opcional** — deja que moloko escriba primero (Ajustes → Notificaciones), conecta Telegram, conecta tu IDE (Integraciones → IDE).

## moloko en tu editor

Crea un token en **Integraciones → IDE**, luego:

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

Tu agente de programación ahora puede leer quién eres, buscar tu memoria y trabajo pasado, guardar decisiones y entregar tareas largas a los agentes de moloko. Detalles: [apps/mcp/README.md](apps/mcp/README.md).

## Documentación

| | |
|---|---|
| 📖 [Índice de documentación](docs/README.md) | Dónde está todo |
| 🚀 [Primeros pasos](docs/getting-started.md) | Instalar, primeros pasos, actualizaciones, copias de seguridad |
| ✨ [Características](docs/features.md) | Qué hace cada característica y cómo usarla |
| 🏗️ [Arquitectura](docs/architecture.md) | Cómo encajan las piezas |
| 🔒 [Seguridad](docs/security.md) | Qué protege tus datos y tu máquina |
| 🔌 [API](docs/api.md) | Cada endpoint |
| 🗺️ [Hoja de ruta](docs/roadmap.md) | Qué está hecho y qué viene |
| 🧭 [Decisiones](docs/decisions.md) | Por qué las cosas son como son |

## Desarrollo

Necesitas Docker, Node.js 22 y [uv](https://docs.astral.sh/uv/).

```bash
npm ci
infrastructure/scripts/init-env.sh
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d postgres redis
cd apps/api && cp .env.example .env   # put POSTGRES_PASSWORD from ../../.env into it
uv sync && uv run alembic upgrade head
uv run python -m app.cli create-owner --username dev
uv run uvicorn app.main:create_app --factory --reload --port 8000
# en otra terminal, desde la raíz del repositorio:
API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev:web
```

La app se abre en http://localhost:3000, la documentación de la API en http://localhost:8000/api/docs.
Todas las comprobaciones (lo que ejecuta CI): `infrastructure/scripts/check.sh`.

<details>
<summary><b>Distribución del repositorio</b></summary>

| Ruta | Qué hay |
|---|---|
| `apps/api/` | Backend FastAPI: routers → servicios → repositorios → modelos; migraciones Alembic; tests |
| `apps/web/` | App Next.js (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl (en, ru) |
| `apps/stt/` | Servicio local de reconocimiento de voz (faster-whisper) |
| `apps/mcp/` | Servidor MCP y hook de Claude Code para tu IDE |
| `apps/mac-island/` | Compañero opcional de "Dynamic Island" para macOS |
| `packages/shared-types/` | Tipos TypeScript generados desde la API |
| `infrastructure/` | Dockerfiles, Caddy, scripts (instalar, desplegar, copias de seguridad, comprobaciones) |
| `docs/` | Documentación |

</details>

## Contribuir

Los problemas y pull requests son bienvenidos — empieza con [CONTRIBUTING.md](CONTRIBUTING.md). Reporta problemas de seguridad de forma privada: [SECURITY.md](SECURITY.md). Notas para agentes de código: [CLAUDE.md](CLAUDE.md).

## Obtener ayuda

- 📖 **Documentación:** [docs/README.md](docs/README.md) — índice completo de documentación
- 🐛 **Errores e ideas:** [Abrir un issue](https://github.com/mmeirbek/moloko/issues)
- 🔒 **Seguridad:** Reporta de forma privada a través de [SECURITY.md](SECURITY.md)
- 💬 **Discutir:** [GitHub Discussions](https://github.com/mmeirbek/moloko/discussions)

## Licencia

[Apache License 2.0](LICENSE). El nombre de moloko y el logotipo de la vaca pixelada identifican este proyecto; por favor no los uses para un producto diferente. Avisos de terceros: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).