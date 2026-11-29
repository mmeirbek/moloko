<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · **हिन्दी** · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*यह एक अनुवाद है; अगर यह अंग्रेज़ी README से अलग है, तो अंग्रेज़ी संस्करण ही मान्य है।*

# moloko

**आपका अपना AI साथी और AI ऑफ़िस, आपके अपने कंप्यूटर पर।** moloko आपसे बात करता है, याद रखता है कि आपके लिए
क्या मायने रखता है, और AI एजेंट्स की एक टीम चलाता है जो बैकग्राउंड में असली काम करती है: रिसर्च, कोड, रिव्यू,
अनुवाद। सब कुछ आपकी अपनी मशीन पर चलता है; आप अपने फ़ोन और लैपटॉप से अपने निजी नेटवर्क के ज़रिए उस तक पहुँचते हैं।

moloko ओपन सोर्स (Apache-2.0) और सेल्फ़-होस्टेड है: कोई moloko क्लाउड नहीं है और हमारे पास आपका कोई अकाउंट नहीं है।
आप अपने AI प्रोवाइडर की कुंजियाँ खुद लाते हैं, या मुफ़्त प्रोवाइडर इस्तेमाल करते हैं, और आप देखते हैं कि हर कॉल
की लागत कितनी है।

## आज यह क्या करता है

- किसी भी जोड़े गए मॉडल के साथ **चैट**: Anthropic, OpenAI, मुफ़्त प्लेटफ़ॉर्म (Gemini, Groq, OpenRouter
  और अन्य) या आपके ChatGPT साइन-इन के साथ Codex। स्ट्रीमिंग, इतिहास, फ़ाइलें और तस्वीरें, वॉइस इनपुट।
- **मेमोरी**: आपके बारे में पिन किए गए तथ्य, लंबी चैट का लगातार अपडेट होता सारांश, और आपकी सभी पिछली चैट, टास्क
  और फ़ाइलों में खोज। मेमोरी मॉडलों को हमेशा डेटा के रूप में दी जाती है, कभी निर्देशों के रूप में नहीं।
- **एजेंट्स**: एक ऑर्केस्ट्रेटर (Orchestrator) किसी बड़े टास्क को अस्थायी सहायकों में बाँटता है; आपके अपने स्थायी
  एजेंट्स का अपना मॉडल, निर्देश, मेमोरी, टूल्स और मासिक बजट होता है।
- **अनुमति-जाँच वाले टूल्स**: फ़ाइलें, अलग-थलग Docker सैंडबॉक्स में टर्मिनल, वेब, ब्राउज़र, GitHub और MCP सर्वर।
  जोखिम भरे काम आपकी मंज़ूरी का इंतज़ार करते हैं; हर चीज़ ऑडिट लॉग में दर्ज होती है।
- **पिक्सेल ऑफ़िस**: हर किरदार एक असली एजेंट है और अपनी असली स्थिति के अनुसार चलता-फिरता है।
- **हर जगह काम करता है**: लैपटॉप पर टास्क शुरू करें, फ़ोन पर उसे पूरा होते देखें (इंस्टॉल करने योग्य वेब ऐप,
  पुश नोटिफ़िकेशन)।
- **लागत नियंत्रण में**: बिल्ट-इन कीमतें, प्रॉम्प्ट कैशिंग, और एक मासिक सीमा जो ख़र्च रोक सकती है।
- **लोकल स्पीच रिकग्निशन** (आपके CPU पर Whisper): ऑडियो कहीं भेजे बिना वॉइस इनपुट।

आगे क्या आ रहा है ([रोडमैप](../roadmap.md)): moloko आपके बारे में तथ्य खुद सीखेगा, एक प्रोफ़ाइल रखेगा जिसे वह खुद
अपडेट करता है, भूमिकाएँ निभाएगा (दोस्त, मेंटर, शिक्षक, कोच), ज़रूरी होने पर खुद पहले लिखेगा, आवाज़ में जवाब देगा,
स्पेस्ड रिपीटिशन से सीखने में मदद करेगा, और MCP सर्वर के रूप में आपके IDE से जुड़ेगा।

## इंस्टॉल करें

आपको एक Linux मशीन (होम सर्वर, पुराना लैपटॉप या VPS) चाहिए जिसमें **Docker** हो, 4 GB या उससे ज़्यादा मेमोरी
(8 GB+ की सलाह दी जाती है) और लगभग 15 GB ख़ाली डिस्क हो।

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

इंस्टॉलर आपकी मशीन जाँचता है, moloko को `~/moloko` में डाउनलोड करता है, सीक्रेट्स बनाता है, आपकी मेमोरी के हिसाब
से स्पीच मॉडल चुनता है, सब कुछ बिल्ड करके शुरू करता है, और आपसे मालिक का नाम और पासवर्ड पूछता है। अपडेट करने के
लिए वही कमांड फिर से चलाएँ।

moloko को अपने फ़ोन और दूसरे डिवाइस से इस्तेमाल करने के लिए [Tailscale](https://tailscale.com/download) इंस्टॉल
करें और `--tailscale` जोड़ें:

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

अन्य विकल्प: `--stt small|medium|large-v3-turbo`, `--no-browser`, `--dir PATH`, `--ref TAG`।
विस्तृत गाइड (Ubuntu और Manjaro, बैकअप, एक्सेस नियम): [docs/deployment.md](../deployment.md)।

इंस्टॉल करने के बाद: **सेटिंग्स → AI प्रोवाइडर** (Settings → AI providers) खोलें और एक कुंजी (या कोई मुफ़्त
प्रोवाइडर) जोड़ें, फिर **सेटिंग्स → लागत** (Settings → Costs) में जाकर "सीमा पर रोकें" ("stop at the limit") के
साथ मासिक सीमा तय करें।

## निजता और सुरक्षा

- आपका डेटा आपकी मशीन पर आपके PostgreSQL डेटाबेस में रहता है। मॉडल प्रोवाइडर सिर्फ़ वही देखते हैं जो आप उन्हें
  भेजते हैं।
- moloko सिर्फ़ `127.0.0.1` पर सुनता है। रिमोट एक्सेस आपके निजी Tailscale नेटवर्क से होकर जाता है।
- एजेंट्स सीमाओं वाले अलग-थलग कंटेनरों में कमांड चलाते हैं; API कुंजियाँ एन्क्रिप्ट की जाती हैं और कभी ब्राउज़र
  तक नहीं पहुँचतीं।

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

ऐप http://localhost:3000 पर खुलता है, API डॉक्स http://localhost:8000/api/docs पर।
सभी जाँचें (जो CI चलाता है): `infrastructure/scripts/check.sh`। कोडिंग एजेंट्स के लिए नोट्स: [CLAUDE.md](../../CLAUDE.md)।

```
apps/api/               FastAPI backend: routers → services → repositories → models; Alembic; tests
apps/web/               Next.js (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl
apps/stt/               local speech recognition service (faster-whisper)
apps/mac-island/        optional macOS "Dynamic Island" companion
packages/shared-types/  TypeScript types generated from the API
infrastructure/         Dockerfiles, Caddy, scripts
docs/                   architecture, API, database, security, deployment, decisions, roadmap
```

## दस्तावेज़

[आर्किटेक्चर](../architecture.md) · [API](../api.md) · [डेटाबेस](../database.md) ·
[सुरक्षा](../security.md) · [डिप्लॉयमेंट](../deployment.md) · [निर्णय](../decisions.md) ·
[रोडमैप](../roadmap.md) · [बाहरी रिपॉज़िटरी](../external-repositories.md) ·
[थर्ड-पार्टी लाइसेंस](../../THIRD_PARTY_NOTICES.md)

## योगदान

Issues और pull requests का स्वागत है: [CONTRIBUTING.md](../../CONTRIBUTING.md) देखें। सुरक्षा से जुड़ी समस्याएँ
निजी तौर पर रिपोर्ट करें: [SECURITY.md](../../SECURITY.md) देखें।

## लाइसेंस

[Apache License 2.0](../../LICENSE)। moloko नाम और पिक्सेल गाय वाला लोगो इस प्रोजेक्ट की पहचान हैं; कृपया इन्हें
किसी दूसरे प्रोडक्ट के लिए इस्तेमाल न करें।
