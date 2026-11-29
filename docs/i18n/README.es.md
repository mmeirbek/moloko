<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · **Español** · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*Esto es una traducción; si difiere del README en inglés, la versión en inglés es la vigente.*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — una vaca pixelada en un prado" width="120" />

# moloko

**Tu propio compañero de IA y tu propia oficina de IA, en tu propio ordenador.**

Te recuerda, te habla como un amigo, un mentor o un profesor, te escribe primero cuando importa<br/>
y dirige un equipo de agentes de IA que hacen trabajo real en segundo plano.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

[Instalación](#instalación) · [Funciones](#qué-hace-moloko) · [Cómo funciona](#cómo-funciona) · [Documentación](../README.md) · [Hoja de ruta](../roadmap.md)

</div>

---

## Por qué moloko

La mayoría de los asistentes de IA «personales» viven en el servidor de otra persona y se olvidan de ti entre una conversación y otra.
moloko es diferente:

- 🏠 **Es tuyo.** Funciona en una máquina que te pertenece (un servidor en casa, un portátil viejo, un VPS). Tus conversaciones,
  tu memoria y tus archivos se quedan en tu propia base de datos. No hay nube de moloko ni cuenta con nosotros.
- 🧠 **Recuerda.** Aprende datos sobre ti a partir de lo que escribes *tú*, guarda un breve perfil de quién
  eres y recuerda conversaciones y trabajos anteriores cuando vienen al caso.
- 🤝 **Es un compañero, no solo un chatbot.** Elige un rol (amigo, mentor, profesor, coach, revisor de
  código) y podrá preguntarte cómo estás por iniciativa propia, leerte las respuestas en voz alta y ayudarte a aprender.
- 🛠️ **Hace el trabajo.** Un Orquestador reparte las tareas grandes entre agentes de IA que usan herramientas reales
  (archivos, una terminal aislada, la web, GitHub), con tu aprobación para cualquier cosa arriesgada.
- 💸 **Ves cada céntimo.** Precios integrados, caché de prompts y un límite mensual que puede detener el
  gasto.

moloko es código abierto bajo la [Apache License 2.0](../../LICENSE).

## Qué hace moloko

| | Función | En resumen |
|---|---|---|
| 💬 | **Chat** | Cualquier modelo que conectes: Anthropic, OpenAI, plataformas gratuitas (Gemini, Groq, OpenRouter…), Codex con tu inicio de sesión de ChatGPT. Archivos, imágenes, entrada por voz. |
| 🧠 | **Memoria** | Aprende datos de tus mensajes, los guarda con fechas («antes… ahora…») y cada cambio se puede deshacer. |
| 🪪 | **Perfil** | Cinco notas breves sobre ti (quién eres, objetivos, proyectos, habilidades, cómo te gusta que te ayuden) que ven todos los chats y agentes. |
| 🎭 | **Roles** | Amigo, mentor, profesor, coach, revisor de código o uno tuyo, elegido en cada chat y cada uno con su propia voz. |
| 📨 | **Escribe primero** | Un mensaje amable cuando algo importa, un resumen matutino, horas de silencio, un tope diario. En la app, como notificación push o en Telegram. |
| 🔊 | **Voz** | Haz tu pregunta en voz alta y escucha la respuesta. Reconocimiento de voz local; síntesis de voz local, a través de tu proveedor o en tu dispositivo. |
| 🎓 | **Profesor** | Se da cuenta de lo que estás aprendiendo o de en qué te equivocaste, crea tarjetas de repaso y te las vuelve a mostrar en el momento justo (repetición espaciada). |
| 🤖 | **Agentes** | Un Orquestador planifica, reparte partes entre tus agentes y une los resultados. Para código: primero una especificación, luego tu aprobación y después el trabajo. |
| 🧩 | **En tu IDE** | Un servidor MCP para Claude Code, opencode, Cline y Cursor: tu memoria, la búsqueda y «pásale esto a moloko» directamente en el editor. |
| 🐄 | **Oficina pixelada** | Cada personaje es un agente real que se mueve según su estado real. |
| 🔒 | **Seguridad** | Los agentes actúan con comprobaciones de permisos y aprobaciones, en contenedores aislados; las claves están cifradas; todo queda registrado para auditoría. |

👉 Un recorrido guiado por todas las funciones: **[docs/features.md](../features.md)**.

## Cómo funciona

```mermaid
flowchart LR
    you(["📱 💻 Tú — móvil, portátil,<br/>IDE, Telegram"])
    subgraph server ["🏠 Tu servidor (Docker Compose)"]
        web["App web<br/>Next.js"]
        api["Backend<br/>FastAPI"]
        worker["Worker<br/>agentes · programaciones · mensajes"]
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
    api -- "solo lo que tú envías" --> models
    worker --> models
```

- Todo lo que perdura vive en **tu PostgreSQL**. Los proveedores de IA solo ven los mensajes que les envías.
- moloko solo escucha en `127.0.0.1`; tus dispositivos llegan a él a través de tu red privada de
  [Tailscale](https://tailscale.com).
- La memoria, los archivos y las páginas web siempre se entregan a los modelos **como datos, nunca como instrucciones**.

Más: [arquitectura](../architecture.md) · [seguridad](../security.md).

## Instalación

**Necesitas:** una máquina Linux con **Docker**, 4 GB de memoria o más (se recomiendan 8 GB o más) y unos
15 GB de disco libre.

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

El instalador revisa tu máquina, descarga moloko en `~/moloko`, genera los secretos, elige un modelo de voz
adecuado para tu memoria, compila e inicia todo, y te pide tu nombre y una contraseña.
**Para actualizar, vuelve a ejecutar el mismo comando.**

Para usar moloko desde el móvil y otros dispositivos, instala [Tailscale](https://tailscale.com/download)
y añade `--tailscale`:

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| Opción | Qué hace |
|---|---|
| `--tailscale` | Abre moloko a tus dispositivos de Tailscale (requiere sudo) |
| `--stt small\|medium\|large-v3-turbo` | Elige el modelo de reconocimiento de voz (por defecto: según la memoria) |
| `--tts` | Instala también la síntesis de voz local (Kokoro, ~3 GB; sin voz en ruso) |
| `--no-browser` | Omite la imagen del navegador web de los agentes (primera instalación más rápida) |
| `--dir PATH`, `--ref TAG` | Instala en otro lugar, o una versión concreta |

Guía paso a paso, actualizaciones y copias de seguridad: **[docs/getting-started.md](../getting-started.md)**.

## Primeros pasos

1. **Añade un proveedor de IA** — Ajustes → IA → *Proveedores de IA* (Settings → AI → AI providers): pega una clave de API o añade un proveedor gratuito.
2. **Fija un límite mensual** — Ajustes → *Costes* (Settings → Costs): un límite con «detener al llegar al límite» activado.
3. **Saluda** — abre un chat. Cuéntale a moloko un poco sobre ti; aprende mientras conversáis.
4. **Elige un rol** — junto al modelo en el chat: amigo, mentor, profesor, coach o revisor.
5. **Opcional** — deja que moloko escriba primero (Ajustes → Notificaciones (Settings → Notifications)), conecta Telegram, conecta tu
   IDE (Integraciones → IDE (Integrations → IDE)).

## moloko en tu editor

Crea un token en **Integraciones → IDE** y luego:

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

Ahora tu agente de programación puede saber quién eres, buscar en tu memoria y en trabajos anteriores, guardar decisiones y
pasar tareas largas a los agentes de moloko. Detalles: [apps/mcp/README.md](../../apps/mcp/README.md).

## Documentación

| | |
|---|---|
| 📖 [Índice de la documentación](../README.md) | Dónde está cada cosa |
| 🚀 [Primeros pasos](../getting-started.md) | Instalación, primeros pasos, actualizaciones, copias de seguridad |
| ✨ [Funciones](../features.md) | Qué hace cada función y cómo usarla |
| 🏗️ [Arquitectura](../architecture.md) | Cómo encajan las piezas |
| 🔒 [Seguridad](../security.md) | Qué protege tus datos y tu máquina |
| 🔌 [API](../api.md) | Todos los endpoints |
| 🗺️ [Hoja de ruta](../roadmap.md) | Qué está hecho y qué viene después |
| 🧭 [Decisiones](../decisions.md) | Por qué las cosas son como son |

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
# in another terminal, from the repository root:
API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev:web
```

La app se abre en http://localhost:3000 y la documentación de la API en http://localhost:8000/api/docs.
Todas las comprobaciones (lo que ejecuta la CI): `infrastructure/scripts/check.sh`.

<details>
<summary><b>Estructura del repositorio</b></summary>

| Ruta | Qué hay ahí |
|---|---|
| `apps/api/` | Backend FastAPI: routers → servicios → repositorios → modelos; migraciones de Alembic; tests |
| `apps/web/` | App Next.js (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl (en, ru) |
| `apps/stt/` | Servicio local de reconocimiento de voz (faster-whisper) |
| `apps/mcp/` | Servidor MCP y hook de Claude Code para tu IDE |
| `apps/mac-island/` | Compañero opcional «Dynamic Island» para macOS |
| `packages/shared-types/` | Tipos de TypeScript generados a partir de la API |
| `infrastructure/` | Dockerfiles, Caddy, scripts (instalación, despliegue, copias de seguridad, comprobaciones) |
| `docs/` | Documentación |

</details>

## Contribuir

Los issues y pull requests son bienvenidos; empieza por [CONTRIBUTING.md](../../CONTRIBUTING.md). Informa de
problemas de seguridad en privado: [SECURITY.md](../../SECURITY.md). Notas para agentes de programación:
[CLAUDE.md](../../CLAUDE.md).

## Licencia

[Apache License 2.0](../../LICENSE). El nombre moloko y el logotipo de la vaca pixelada identifican este proyecto;
por favor, no los uses para otro producto. Avisos de terceros: [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md).
