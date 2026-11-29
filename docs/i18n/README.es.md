<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · **Español** · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*Esto es una traducción; si difiere del README en inglés, la versión en inglés es la vigente.*

# moloko

**Tu propio compañero de IA y tu propia oficina de IA, en tu propio ordenador.** moloko conversa contigo,
recuerda lo que te importa y dirige un equipo de agentes de IA que hacen trabajo real en segundo plano:
investigación, código, revisiones, traducciones. Todo se ejecuta en una máquina que te pertenece; accedes a ella
desde el móvil y el portátil a través de tu red privada.

moloko es de código abierto (Apache-2.0) y autoalojado: no hay nube de moloko ni cuenta con nosotros.
Usas tus propias claves de proveedores de IA, o proveedores gratuitos, y ves cuánto cuesta cada llamada.

## Qué hace hoy

- **Chat** con cualquier modelo que conectes: Anthropic, OpenAI, plataformas gratuitas (Gemini, Groq, OpenRouter
  y más) o Codex con tu inicio de sesión de ChatGPT. Streaming, historial, archivos e imágenes, entrada por voz.
- **Memoria**: datos fijados sobre ti, un resumen continuo de las conversaciones largas y búsqueda en todos tus
  chats, tareas y archivos anteriores. La memoria siempre se pasa a los modelos como datos, nunca como instrucciones.
- **Agentes**: un Orquestador reparte una tarea grande entre ayudantes temporales; tus propios agentes permanentes
  tienen su propio modelo, instrucciones, memoria, herramientas y presupuesto mensual.
- **Herramientas con control de permisos**: archivos, terminal en un sandbox aislado de Docker, web, navegador,
  GitHub y servidores MCP. Las acciones arriesgadas esperan tu aprobación; todo queda registrado para auditoría.
- **Oficina pixelada**: cada personaje es un agente real y se mueve según su estado real.
- **Funciona en todas partes**: empieza una tarea en el portátil y mira cómo termina en el móvil (aplicación web
  instalable, notificaciones push).
- **Costes bajo control**: precios integrados, caché de prompts y un límite mensual que puede detener el gasto.
- **Reconocimiento de voz local** (Whisper en tu CPU): entrada por voz sin enviar el audio a ninguna parte.

Próximamente ([hoja de ruta](../roadmap.md)): moloko aprenderá datos sobre ti por su cuenta, mantendrá un perfil
que actualiza él mismo, asumirá roles (amigo, mentor, profesor, coach), escribirá primero cuando importe,
responderá por voz, te ayudará a aprender con repetición espaciada y se conectará a tu IDE como servidor MCP.

## Instalación

Necesitas una máquina Linux (un servidor doméstico, un portátil viejo o un VPS) con **Docker**, 4 GB de memoria o
más (se recomiendan 8 GB o más) y unos 15 GB de disco libre.

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

El instalador revisa tu máquina, descarga moloko en `~/moloko`, genera los secretos, elige un modelo de voz
adecuado a tu memoria, compila e inicia todo y te pide un nombre de propietario y una contraseña.
Vuelve a ejecutar el mismo comando para actualizar.

Para usar moloko desde el móvil y otros dispositivos, instala [Tailscale](https://tailscale.com/download)
y añade `--tailscale`:

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

Otras opciones: `--stt small|medium|large-v3-turbo`, `--no-browser`, `--dir PATH`, `--ref TAG`.
Guía detallada (Ubuntu y Manjaro, copias de seguridad, reglas de acceso): [docs/deployment.md](../deployment.md).

Después de instalar: abre **Ajustes → Proveedores de IA (Settings → AI providers)** y añade una clave (o un
proveedor gratuito); luego, en **Ajustes → Costes (Settings → Costs)**, fija un límite mensual con «detener al
alcanzar el límite» ("stop at the limit").

## Privacidad y seguridad

- Tus datos se quedan en tu base de datos PostgreSQL, en tu máquina. Los proveedores de modelos solo ven lo que
  les envías.
- moloko solo escucha en `127.0.0.1`. El acceso remoto pasa por tu red privada de Tailscale.
- Los agentes ejecutan comandos en contenedores aislados con límites; las claves de API están cifradas y nunca
  llegan al navegador.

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

La aplicación se abre en http://localhost:3000 y la documentación de la API en http://localhost:8000/api/docs.
Todas las comprobaciones (lo que ejecuta la CI): `infrastructure/scripts/check.sh`. Notas para agentes de programación: [CLAUDE.md](../../CLAUDE.md).

```
apps/api/               FastAPI backend: routers → services → repositories → models; Alembic; tests
apps/web/               Next.js (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl
apps/stt/               local speech recognition service (faster-whisper)
apps/mac-island/        optional macOS "Dynamic Island" companion
packages/shared-types/  TypeScript types generated from the API
infrastructure/         Dockerfiles, Caddy, scripts
docs/                   architecture, API, database, security, deployment, decisions, roadmap
```

## Documentación

[Arquitectura](../architecture.md) · [API](../api.md) · [Base de datos](../database.md) ·
[Seguridad](../security.md) · [Despliegue](../deployment.md) · [Decisiones](../decisions.md) ·
[Hoja de ruta](../roadmap.md) · [Repositorios externos](../external-repositories.md) ·
[Licencias de terceros](../../THIRD_PARTY_NOTICES.md)

## Contribuir

Los issues y pull requests son bienvenidos: consulta [CONTRIBUTING.md](../../CONTRIBUTING.md). Informa de los
problemas de seguridad en privado: consulta [SECURITY.md](../../SECURITY.md).

## Licencia

[Apache License 2.0](../../LICENSE). El nombre moloko y el logotipo de la vaca pixelada identifican este proyecto;
por favor, no los uses para otro producto.
