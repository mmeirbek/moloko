<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · **हिन्दी** · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*यह एक अनुवाद है; अगर यह अंग्रेज़ी README से अलग हो, तो अंग्रेज़ी संस्करण ही मान्य है।*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — घास के मैदान में एक पिक्सेल गाय" width="120" />

# moloko

**आपका अपना AI साथी और AI ऑफ़िस — आपके अपने कंप्यूटर पर।**

यह आपको याद रखता है, एक दोस्त, मेंटर या शिक्षक की तरह आपसे बात करता है, ज़रूरी बात हो तो ख़ुद पहले लिखता है,<br/>
और AI एजेंटों की एक टीम चलाता है जो बैकग्राउंड में असली काम करती है।

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

[इंस्टॉल करें](#इंस्टॉल-करें) · [सुविधाएँ](#moloko-क्या-करता-है) · [यह कैसे काम करता है](#यह-कैसे-काम-करता-है) · [दस्तावेज़](../README.md) · [रोडमैप](../roadmap.md)

</div>

---

## moloko क्यों

ज़्यादातर "पर्सनल" AI असिस्टेंट किसी और के सर्वर पर रहते हैं और हर नई चैट में आपको भूल जाते हैं।
moloko अलग है:

- 🏠 **यह आपका है।** यह आपकी अपनी मशीन पर चलता है (होम सर्वर, पुराना लैपटॉप, VPS)। आपकी चैट,
  मेमोरी और फ़ाइलें आपके अपने डेटाबेस में रहती हैं। न कोई moloko क्लाउड है, न हमारे पास आपका कोई अकाउंट।
- 🧠 **यह याद रखता है।** *आप* जो लिखते हैं, उससे यह आपके बारे में बातें सीखता है, आप कौन हैं इसकी एक छोटी
  प्रोफ़ाइल रखता है, और ज़रूरत पड़ने पर पुरानी चैट और काम याद करता है।
- 🤝 **यह सिर्फ़ चैटबॉट नहीं, एक साथी है।** कोई भूमिका चुनें — दोस्त, मेंटर, शिक्षक, कोच, कोड
  रिव्यूअर — और यह ख़ुद आपका हालचाल पूछ सकता है, जवाब पढ़कर सुना सकता है और सीखने में आपकी मदद कर सकता है।
- 🛠️ **यह काम पूरा करता है।** एक ऑर्केस्ट्रेटर बड़े कामों को ऐसे AI एजेंटों में बाँटता है जो असली टूल इस्तेमाल करते हैं
  (फ़ाइलें, एक सुरक्षित अलग टर्मिनल, वेब, GitHub) — और किसी भी जोखिम वाले काम के लिए आपकी मंज़ूरी लेता है।
- 💸 **आप हर पैसा देखते हैं।** बिल्ट-इन क़ीमतें, प्रॉम्प्ट कैशिंग और एक मासिक सीमा जो ख़र्च को रोक
  सकती है।

moloko [Apache License 2.0](../../LICENSE) के तहत ओपन सोर्स है।

## moloko क्या करता है

| | सुविधा | संक्षेप में |
|---|---|---|
| 💬 | **चैट** | कोई भी मॉडल जिसे आप जोड़ें: Anthropic, OpenAI, मुफ़्त प्लेटफ़ॉर्म (Gemini, Groq, OpenRouter…), आपके ChatGPT साइन-इन के साथ Codex। फ़ाइलें, तस्वीरें, आवाज़ से इनपुट। |
| 🧠 | **मेमोरी** | आपके संदेशों से बातें सीखता है, उन्हें तारीख़ों के साथ रखता है ("पहले… अब…"), हर बदलाव को वापस लिया जा सकता है। |
| 🪪 | **प्रोफ़ाइल** | आपके बारे में पाँच छोटे नोट्स (आप कौन हैं, लक्ष्य, प्रोजेक्ट, कौशल, आपको मदद कैसे पसंद है) जिन्हें हर चैट और हर एजेंट देखता है। |
| 🎭 | **भूमिकाएँ** | दोस्त, मेंटर, शिक्षक, कोच, कोड रिव्यूअर, या आपकी अपनी — हर चैट के लिए अलग चुनी जाती है, हर एक की अपनी आवाज़ होती है। |
| 📨 | **पहले लिखता है** | कोई ज़रूरी बात हो तो प्यार से हालचाल, सुबह का सारांश, शांत घंटे, रोज़ की सीमा। ऐप में, पुश नोटिफ़िकेशन के रूप में, या Telegram में। |
| 🔊 | **आवाज़** | अपना सवाल बोलकर पूछें, जवाब सुनें। लोकल स्पीच रिकग्निशन; बोलकर जवाब लोकल रूप से, आपके प्रोवाइडर के ज़रिए या आपके डिवाइस पर। |
| 🎓 | **शिक्षक** | ध्यान देता है कि आप क्या सीख रहे हैं या कहाँ ग़लती हुई, रिवीज़न कार्ड बनाता है और उन्हें सही समय पर वापस लाता है (स्पेस्ड रिपीटिशन)। |
| 🤖 | **एजेंट** | एक ऑर्केस्ट्रेटर योजना बनाता है, हिस्से आपके एजेंटों को सौंपता है, नतीजों को जोड़ता है। कोड के लिए: पहले एक स्पेसिफ़िकेशन, फिर आपकी मंज़ूरी, फिर काम। |
| 🧩 | **आपके IDE में** | Claude Code, opencode, Cline, Cursor के लिए एक MCP सर्वर: आपकी मेमोरी, सर्च और "यह moloko को सौंप दो" सीधे एडिटर में। |
| 🐄 | **पिक्सेल ऑफ़िस** | हर किरदार एक असली एजेंट है, जो अपनी असली स्थिति के अनुसार चलता-फिरता है। |
| 🔒 | **सुरक्षा** | एजेंट अनुमति जाँच और मंज़ूरियों के ज़रिए, अलग-थलग कंटेनरों में काम करते हैं; कुंजियाँ एन्क्रिप्टेड रहती हैं; हर चीज़ ऑडिट लॉग में दर्ज होती है। |

👉 हर सुविधा का गाइडेड टूर: **[docs/features.md](../features.md)**।

## यह कैसे काम करता है

```mermaid
flowchart LR
    you(["📱 💻 आप — फ़ोन, लैपटॉप,<br/>IDE, Telegram"])
    subgraph server ["🏠 आपका सर्वर (Docker Compose)"]
        web["वेब ऐप<br/>Next.js"]
        api["बैकएंड<br/>FastAPI"]
        worker["Worker<br/>एजेंट · शेड्यूल · हालचाल"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["Sandbox<br/>अलग-थलग कंटेनर"]
        speech["स्पीच<br/>Whisper · Kokoro"]
    end
    models(["☁️ AI प्रोवाइडर<br/>आपकी कुंजियाँ"])

    you -- "प्राइवेट नेटवर्क (Tailscale)" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "सिर्फ़ वही जो आप भेजें" --> models
    worker --> models
```

- जो कुछ भी स्थायी रूप से सहेजा जाता है, वह **आपके PostgreSQL** में रहता है। AI प्रोवाइडर सिर्फ़ वही संदेश देखते हैं जो आप उन्हें भेजते हैं।
- moloko सिर्फ़ `127.0.0.1` पर सुनता है; आपके डिवाइस आपके प्राइवेट
  [Tailscale](https://tailscale.com) नेटवर्क के ज़रिए उस तक पहुँचते हैं।
- मेमोरी, फ़ाइलें और वेब पेज मॉडलों को हमेशा **डेटा के रूप में दिए जाते हैं, निर्देशों के रूप में कभी नहीं**।

और जानें: [आर्किटेक्चर](../architecture.md) · [सुरक्षा](../security.md)।

## इंस्टॉल करें

**आपको चाहिए:** **Docker** वाली एक Linux मशीन, 4 GB या ज़्यादा मेमोरी (8 GB+ की सलाह दी जाती है) और लगभग
15 GB ख़ाली डिस्क।

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

इंस्टॉलर आपकी मशीन जाँचता है, moloko को `~/moloko` में डाउनलोड करता है, सीक्रेट बनाता है, आपकी मेमोरी के हिसाब से
स्पीच मॉडल चुनता है, सब कुछ बनाकर चालू करता है, और आपका नाम और पासवर्ड पूछता है।
**अपडेट करने के लिए वही कमांड दोबारा चलाएँ।**

अपने फ़ोन और दूसरे डिवाइसों से moloko इस्तेमाल करने के लिए [Tailscale](https://tailscale.com/download) इंस्टॉल करें
और `--tailscale` जोड़ें:

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| विकल्प | यह क्या करता है |
|---|---|
| `--tailscale` | moloko को आपके Tailscale डिवाइसों के लिए खोलता है (sudo चाहिए) |
| `--stt small\|medium\|large-v3-turbo` | स्पीच रिकग्निशन मॉडल चुनें (डिफ़ॉल्ट: मेमोरी के अनुसार) |
| `--tts` | लोकल स्पीच आउटपुट भी इंस्टॉल करता है (Kokoro, ~3 GB; रूसी आवाज़ नहीं) |
| `--no-browser` | एजेंटों के वेब ब्राउज़र इमेज को छोड़ देता है (पहला इंस्टॉल तेज़) |
| `--dir PATH`, `--ref TAG` | किसी और जगह इंस्टॉल करें, या कोई ख़ास वर्शन |

चरण-दर-चरण गाइड, अपडेट और बैकअप: **[docs/getting-started.md](../getting-started.md)**।

## पहले कदम

1. **एक AI प्रोवाइडर जोड़ें** — सेटिंग्स (Settings) → AI → *AI प्रोवाइडर* (AI providers): एक API कुंजी पेस्ट करें, या कोई मुफ़्त प्रोवाइडर जोड़ें।
2. **मासिक सीमा तय करें** — सेटिंग्स → *ख़र्च* (Costs): "सीमा पर रोकें" चालू करके एक सीमा।
3. **नमस्ते कहें** — एक चैट खोलें। moloko को अपने बारे में थोड़ा बताएँ; बातचीत के साथ-साथ यह सीखता है।
4. **एक भूमिका चुनें** — चैट में मॉडल के बगल में: दोस्त, मेंटर, शिक्षक, कोच या रिव्यूअर।
5. **वैकल्पिक** — moloko को पहले लिखने दें (सेटिंग्स → सूचनाएँ (Notifications)), Telegram जोड़ें, अपना
   IDE जोड़ें (इंटीग्रेशन (Integrations) → IDE)।

## आपके एडिटर में moloko

**इंटीग्रेशन → IDE** में एक टोकन बनाएँ, फिर:

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

अब आपका कोडिंग एजेंट जान सकता है कि आप कौन हैं, आपकी मेमोरी और पुराने काम में खोज सकता है, फ़ैसले सहेज सकता है और
लंबे काम moloko के एजेंटों को सौंप सकता है। विवरण: [apps/mcp/README.md](../../apps/mcp/README.md)।

## दस्तावेज़

| | |
|---|---|
| 📖 [दस्तावेज़ों की सूची](../README.md) | कहाँ क्या है |
| 🚀 [शुरुआत करें](../getting-started.md) | इंस्टॉल, पहले कदम, अपडेट, बैकअप |
| ✨ [सुविधाएँ](../features.md) | हर सुविधा क्या करती है और उसे कैसे इस्तेमाल करें |
| 🏗️ [आर्किटेक्चर](../architecture.md) | सारे हिस्से आपस में कैसे जुड़ते हैं |
| 🔒 [सुरक्षा](../security.md) | आपके डेटा और आपकी मशीन को क्या सुरक्षित रखता है |
| 🔌 [API](../api.md) | हर एंडपॉइंट |
| 🗺️ [रोडमैप](../roadmap.md) | क्या हो चुका है और आगे क्या आने वाला है |
| 🧭 [फ़ैसले](../decisions.md) | चीज़ें जैसी हैं, वैसी क्यों हैं |

## डेवलपमेंट

आपको Docker, Node.js 22 और [uv](https://docs.astral.sh/uv/) चाहिए।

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

ऐप http://localhost:3000 पर खुलता है, API दस्तावेज़ http://localhost:8000/api/docs पर।
सभी जाँचें (जो CI चलाता है): `infrastructure/scripts/check.sh`।

<details>
<summary><b>रिपॉज़िटरी की संरचना</b></summary>

| पाथ | वहाँ क्या है |
|---|---|
| `apps/api/` | FastAPI बैकएंड: राउटर → सर्विस → रिपॉज़िटरी → मॉडल; Alembic माइग्रेशन; टेस्ट |
| `apps/web/` | Next.js ऐप (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl (en, ru) |
| `apps/stt/` | लोकल स्पीच रिकग्निशन सर्विस (faster-whisper) |
| `apps/mcp/` | आपके IDE के लिए MCP सर्वर और Claude Code हुक |
| `apps/mac-island/` | वैकल्पिक macOS "Dynamic Island" साथी |
| `packages/shared-types/` | API से बनाए गए TypeScript टाइप |
| `infrastructure/` | Dockerfile, Caddy, स्क्रिप्ट (इंस्टॉल, डिप्लॉय, बैकअप, जाँचें) |
| `docs/` | दस्तावेज़ |

</details>

## योगदान

Issues और pull requests का स्वागत है — शुरुआत [CONTRIBUTING.md](../../CONTRIBUTING.md) से करें।
सुरक्षा से जुड़ी समस्याएँ निजी तौर पर बताएँ: [SECURITY.md](../../SECURITY.md)। कोडिंग एजेंटों के लिए नोट्स:
[CLAUDE.md](../../CLAUDE.md)।

## लाइसेंस

[Apache License 2.0](../../LICENSE)। moloko नाम और पिक्सेल गाय का लोगो इस प्रोजेक्ट की पहचान हैं; कृपया
इन्हें किसी दूसरे प्रोडक्ट के लिए इस्तेमाल न करें। थर्ड-पार्टी सूचनाएँ: [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md)।
