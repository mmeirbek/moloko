<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · **हिन्दी** · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*यह एक अनुवाद है; यदि यह अंग्रेजी रीडमे से भिन्न है, तो अंग्रेजी संस्करण प्राथमिक है।*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — एक मैदान पर पिक्सेल गाय" width="120" />

# moloko

**अपने कंप्यूटर पर अपना स्वयं का AI साथी और AI कार्यालय।**

यह आपको याद रखता है, एक मित्र, गुरु या शिक्षक की तरह आपसे बात करता है, जब मायने रखता है तो पहले लिखता है, और पृष्ठभूमि में वास्तविक काम करने वाले AI एजेंटों की एक टीम चलाता है।

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![GitHub last commit](https://img.shields.io/github/last-commit/mmeirbek/moloko?logo=github)
![GitHub contributors](https://img.shields.io/github/contributors/mmeirbek/moloko?logo=github)

[इंस्टॉल करें](#इंस्टॉल करें) · [विशेषताएं](#विशेषताएं) · [यह कैसे काम करता है](#यह-कैसे-काम-करता-है) · [दस्तावेज़](docs/README.md) · [रोडमैप](docs/roadmap.md)

</div>

---

## moloko क्या है

अधिकांश व्यक्तिगत AI सहायक किसी और के सर्वर पर रहते हैं और चैट के बीच आपको भूल जाते हैं। moloko उस मशीन पर चलता है जो आपका है (एक होम सर्वर, एक पुराना लैपटॉप या एक VPS)। आपकी चैट, मेमोरी और फाइलें आपके अपने डेटाबेस में रहती हैं। कोई moloko क्लाउड नहीं है और हमारे साथ कोई खाता नहीं है।

| | |
|---|---|
| 🏠 | **यह आपका है।** यह आपके अपने हार्डवेयर पर चलता है। आपका डेटा आपके अपने PostgreSQL में रहता है। कोई moloko क्लाउड नहीं है और हमारे साथ कोई खाता नहीं है। |
| 🧠 | **यह आपको याद रखता है।** यह आपके लिखे हुए से आपके बारे में तथ्य सीखता है, आपके बारे में एक छोटा प्रोफ़ाइल रखता है, और प्रासंगिक होने पर पुरानी चैट और काम को याद करता है। |
| 🤝 | **यह केवल एक चैटबॉट नहीं बल्कि एक साथी है।** एक भूमिका चुनें — मित्र, गुरु, शिक्षक, कोच, कोड समीक्षक — और यह स्वयं आपसे संपर्क कर सकता है, उत्तर ज़ोर से पढ़ सकता है और आपको सीखने में मदद कर सकता है। |
| 🛠️ | **यह काम पूरा करवाता है।** एक ऑर्केस्ट्रेटर बड़े कामों को AI एजेंटों के बीच विभाजित करता है जो वास्तविक उपकरणों (फ़ाइलें, अलग टर्मिनल, वेब, GitHub) का उपयोग करते हैं — कुछ भी जोखिम भरा होने पर आपकी मंजूरी के साथ। |
| 💸 | **आप हर पैसा देखते हैं।** अंतर्निहित मूल्य, प्रॉम्प्ट कैशिंग और एक मासिक सीमा जो खर्च रोक सकती है। |

## विशेषताएं

| | विशेषता | संक्षेप में |
|---|---|---|
| 💬 | **चैट** | कोई भी मॉडल जिसे आप कनेक्ट करें: Anthropic, OpenAI, मुफ़्त प्लेटफ़ॉर्म (Gemini, Groq, OpenRouter…), अपने ChatGPT साइन-इन के साथ Codex। फ़ाइलें, तस्वीरें, आवाज़ इनपुट। |
| 🧠 | **मेमोरी** | आपके संदेशों से तथ्य सीखता है, तारीखों के साथ रखता है ("पहले… अब…"), हर बदलाव को पूर्ववत किया जा सकता है। |
| 🪪 | **प्रोफ़ाइल** | आपके बारे में पाँच छोटे नोट (आप कौन हैं, लक्ष्य, परियोजनाएँ, कौशल, आपको कैसे मदद पसंद है) जो हर चैट और हर एजेंट देखते हैं। |
| 🎭 | **भूमिकाएँ** | मित्र, गुरु, शिक्षक, कोच, कोड समीक्षक, या अपनी स्वयं की — हर चैट के लिए चुनी जाती है, हर भूमिका की अपनी आवाज़ होती है। |
| 📨 | **पहले लिखता है** | जब कुछ मायने रखता है तो एक नरम जाँच, सुबह का सारांश, शांत घंटे, एक दैनिक सीमा। ऐप में, एक पुश नोटिफिकेशन के रूप में, या Telegram पर। |
| 🔊 | **आवाज़** | अपना सवाल बोलें, उत्तर सुनें। स्थानीय भाषण पहचान; भाषण आउटपुट स्थानीय, आपके प्रदाता के माध्यम से या आपके डिवाइस पर। |
| 🎓 | **शिक्षक** | पता चलता है कि आप क्या सीख रहे हैं या कहाँ गलती करते हैं, समीक्षा कार्ड बनाता है और उन्हें सही समय पर वापस लाता है (स्पेस्ड रिपीटिशन)। |
| 🤖 | **एजेंट** | एक ऑर्केस्ट्रेटर योजना बनाता है, अपने एजेंटों को भाग बाँटता है, परिणामों को मर्ज करता है। कोड के लिए: पहले एक विनिर्देश, आपकी मंज़ूरी, फिर काम। |
| 🧩 | **अपने एडिटर में** | Claude Code, opencode, Cline, Cursor के लिए एक MCP सर्वर: आपकी मेमोरी, खोज और "इसे moloko को सौंपें" सीधे आपके एडिटर में। |
| 🐄 | **पिक्सेल ऑफिस** | हर चरित्र एक वास्तविक एजेंट है, अपनी वास्तविक स्थिति के अनुसार चलता है। |
| 🔒 | **सुरक्षा** | एजेंट अनुमति जाँच और मंज़ूरियों के माध्यम से कार्य करते हैं, अलग कंटेनरों में; कुंजियाँ एन्क्रिप्टेड हैं; सब कुछ ऑडिट लॉग किया जाता है। |

👉 हर फीचर का गाइडेड टूर: **[docs/features.md](docs/features.md)**।

## यह कैसे काम करता है

```mermaid
flowchart LR
    you(["📱 💻 आप — फोन, लैपटॉप,<br/>एडिटर, Telegram"])
    subgraph server ["🏠 आपका सर्वर (Docker Compose)"]
        web["वेब ऐप<br/>Next.js"]
        api["बैकएंड<br/>FastAPI"]
        worker["वर्कर<br/>एजेंट · शेड्यूल · चेक-इन"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["सैंडबॉक्स<br/>अलग कंटेनर"]
        speech["आवाज़<br/>Whisper · Kokoro"]
    end
    models(["☁️ AI प्रोवाइडर<br/>आपकी कीज़"])

    you -- "प्राइवेट नेटवर्क (Tailscale)" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "सिर्फ़ आप जो भेजते हैं" --> models
    worker --> models
```

- हर स्थायी डेटा आपके **PostgreSQL** में रहता है। AI प्रोवाइडर केवल वही संदेश देखते हैं जो आप उन्हें भेजते हैं।
- moloko केवल `127.0.0.1` पर सुनता है; आपके डिवाइस आपके प्राइवेट [Tailscale](https://tailscale.com) नेटवर्क के ज़रिए इसे एक्सेस करते हैं।
- मेमोरी, फ़ाइलें और वेब पेज हमेशा मॉडल को **डेटा के रूप में, निर्देश के रूप में नहीं** दिए जाते।

और अधिक: [आर्किटेक्चर](docs/architecture.md) · [सुरक्षा](docs/security.md)।

## टेक स्टैक

| लेयर | टेक्नोलॉजी |
|---|---|
| बैकएंड | FastAPI, Python 3.12, SQLAlchemy (async), Alembic |
| डेटाबेस | PostgreSQL + pgvector, Valkey (Redis-संगत) |
| फ्रंटएंड | Next.js (App Router), Tailwind CSS, shadcn/ui, TanStack Query |
| आवाज़ | faster-whisper (STT), Kokoro (TTS, वैकल्पिक) |
| एजेंट | ARQ वर्कर क्यू, ऑर्केस्ट्रेटर, अलग कंटेनर |
| एडिटर इंटीग्रेशन | MCP सर्वर (stdio + HTTP), Claude Code, opencode, Cline, Cursor |
| इंफ्रास्ट्रक्चर | Docker Compose, Caddy, Tailscale Serve |

## इंस्टॉल करें

**आपको चाहिए:** एक Linux मशीन जिसमें **Docker** हो, 4 GB या अधिक मेमोरी (8 GB+ सुझाया गया) और लगभग 15 GB खाली डिस्क स्पेस।

### एक कमांड इंस्टॉल करें

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

इंस्टॉलर आपकी मशीन की जाँच करता है, moloko को `~/moloko` पर डाउनलोड करता है, सीक्रेट्स बनाता है, आपकी मेमोरी के हिसाब से स्पीच मॉडल चुनता है, सब कुछ बनाता और स्टार्ट करता है, और आपका नाम और पासवर्ड पूछता है। **उपडेट के लिए वही कमांड फिर से चलाएँ।**

### Tailscale के साथ इंस्टॉल करें (फ़ोन और दूसरे डिवाइस के लिए)

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| ऑप्शन | यह क्या करता है |
|---|---|
| `--tailscale` | moloko को आपके Tailscale डिवाइस पर खोलता है (sudo चाहिए) |
| `--stt small\|medium\|large-v3-turbo` | स्पीच रिकॉग्निशन मॉडल चुनें (डिफ़ॉल्ट: मेमोरी के हिसाब से) |
| `--tts` | लोकल स्पीच आउटपुट भी इंस्टॉल करें (Kokoro, ~3 GB; रूसी आवाज़ नहीं) |
| `--no-browser` | एजेंट के वेब ब्राउज़र इमेज को छोड़ें (पहली बार तेज़ इंस्टॉल) |
| `--yes` | कोई सवाल नहीं; बाद में ओनर अकाउंट खुद बनाएँ |
| `--dir PATH`, `--ref TAG` | दूसरी जगह इंस्टॉल करें, या कोई खास वर्जन |

स्टेप-बाय-स्टेप गाइड, अपडेट और बैकअप: **[docs/getting-started.md](docs/getting-started.md)**।

## पहले कदम

1. **AI प्रोवाइडर जोड़ें** — सेटिंग → AI → *AI प्रोवाइडर*: API की पेस्ट करें, या एक फ्री प्रोवाइडर जोड़ें।
2. **मंथली लिमिट सेट करें** — सेटिंग → *कॉस्ट*: "स्टॉप ऐट द लिमिट" के साथ एक लिमिट।
3. **हैलो कहें** — एक चैट खोलें। moloko को अपने बारे में थोड़ा बताएं; यह बात करते समय सीखता है।
4. **रोल चुनें** — चैट में मॉडल के बगल में: मित्र, गुरु, शिक्षक, कोच या कोड समीक्षक।
5. **ऑप्शनल** — moloko को पहले लिखने दें (सेटिंग → नोटिफिकेशन), Telegram कनेक्ट करें, अपना एडिटर कनेक्ट करें (इंटीग्रेशन → एडिटर)।

## अपने एडिटर में moloko

**इंटीग्रेशन → एडिटर** में एक टोकन बनाएँ, फिर:

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

आपका कोडिंग एजेंट अब जान सकता है कि आप कौन हैं, आपकी मेमोरी और पिछला काम खोज सकता है, निर्णय सेव कर सकता है और लंबे काम moloko के एजेंट को सौंप सकता है। डिटेल्स: [apps/mcp/README.md](apps/mcp/README.md)।

## डॉक्यूमेंटेशन

| | |
|---|---|
| 📖 [डॉक्यूमेंटेशन इंडेक्स](docs/README.md) | सब कुछ कहाँ है |
| 🚀 [शुरुआत](docs/getting-started.md) | इंस्टॉल, पहले कदम, अपडेट, बैकअप |
| ✨ [विशेषताएं](docs/features.md) | हर फीचर क्या करता है और कैसे इस्तेमाल करें |
| 🏗️ [आर्किटेक्चर](docs/architecture.md) | पार्ट्स कैसे फिट होते हैं |
| 🔒 [सुरक्षा](docs/security.md) | आपका डेटा और मशीन क्या सुरक्षित रखता है |
| 🔌 [API](docs/api.md) | हर एंडपॉइंट |
| 🗺️ [रोडमैप](docs/roadmap.md) | क्या किया गया और क्या आगे है |
| 🧭 [फैसले](docs/decisions.md) | चीजें ऐसी क्यों हैं |

## डेवलपमेंट

आपको चाहिए: Docker, Node.js 22 और [uv](https://docs.astral.sh/uv/)।

```bash
npm ci
infrastructure/scripts/init-env.sh
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d postgres redis
cd apps/api && cp .env.example .env   # put POSTGRES_PASSWORD from ../../.env into it
uv sync && uv run alembic upgrade head
uv run python -m app.cli create-owner --username dev
uv run uvicorn app.main:create_app --factory --reload --port 8000
# दूसरे टर्मिनल से, रिपो के रूट से:
API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev:web
```

ऐप http://localhost:3000 पर खुलेगा, API डॉक http://localhost:8000/api/docs पर।
सभी चेक्स (CI जो चलाता है): `infrastructure/scripts/check.sh`।

<details>
<summary><b>रिपो लेआउट</b></summary>

| पाथ | वहाँ क्या है |
|---|---|
| `apps/api/` | FastAPI बैकएंड: राउटर → सर्विसेज़ → रिपोजिटरी → मॉडल; Alembic माइग्रेशन; टेस्ट |
| `apps/web/` | Next.js ऐप (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl (en, ru) |
| `apps/stt/` | लोकल स्पीच रिकॉग्निशन सर्विस (faster-whisper) |
| `apps/mcp/` | MCP सर्वर और Claude Code हुक आपके एडिटर के लिए |
| `apps/mac-island/` | ऑप्शनल macOS "डायनामिक आइलैंड" साथी |
| `packages/shared-types/` | API से जनरेटेड TypeScript टाइप्स |
| `infrastructure/` | Dockerfiles, Caddy, स्क्रिप्ट्स (इंस्टॉल, डिप्लॉय, बैकअप, चेक) |
| `docs/` | डॉक्यूमेंटेशन |

</details>

## योगदान दें

इश्यू और पुल रिक्वेस्ट का स्वागत है — [CONTRIBUTING.md](CONTRIBUTING.md) से शुरू करें। सुरक्षा समस्याएं निजी तौर पर रिपोर्ट करें: [SECURITY.md](SECURITY.md)। कोडिंग एजेंट के लिए नोट्स: [CLAUDE.md](CLAUDE.md)।

## मदद लें

- 📖 **डॉक्यूमेंटेशन:** [docs/README.md](docs/README.md) — पूरा डॉक्यूमेंटेशन इंडेक्स
- 🐛 **बग और आइडियाज़:** [इश्यू खोलें](https://github.com/mmeirbek/moloko/issues)
- 🔒 **सुरक्षा:** निजी तौर पर रिपोर्ट करें: [SECURITY.md](SECURITY.md)
- 💬 **चर्चा:** [GitHub Discussions](https://github.com/mmeirbek/moloko/discussions)

## लाइसेंस

[Apache License 2.0](LICENSE)। moloko नाम और पिक्सेल गाय लोगो इस प्रोजेक्ट की पहचान हैं; कृपया इन्हें किसी दूसरे प्रोडक्ट के लिए इस्तेमाल न करें। थर्ड पार्टी नोटिस: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)।