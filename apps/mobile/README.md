# moloko для телефона (`apps/mobile`)

Нативное приложение-оболочка вокруг веб-приложения moloko: iPhone (основной) и Android. Внутри —
тот же moloko с вашего сервера, без вкладок браузера; приложение добавляет экран адреса сервера,
микрофон для записи голоса в видеостудии, «Поделиться → moloko» и строку состояния в цвет темы.
Сделано на [Capacitor](https://capacitorjs.com) 8 (MIT). Почему так и какие есть ограничения —
`docs/superpowers/specs/2026-12-03-mobile-wrapper-design.md`.

> **Главное ограничение iPhone без платного аккаунта Apple:** в приложении **нет уведомлений**
> (ни Web Push, ни нативных). Уведомления «moloko написал первым» на iPhone приходят только в
> **PWA** (Safari → «Поделиться» → «На экран Домой», дальше «Настройки → Уведомления» в moloko).
> Держите на экране оба: приложение — для работы, PWA — для уведомлений. Нативные push появятся,
> только если оплатить Apple Developer Program ($99 в год).

## Что нужно заранее

- Телефон в вашей сети **Tailscale** (приложение Tailscale включено), если адрес вида `…ts.net`.
- Адрес сервера. По умолчанию приложение предлагает `https://manjaro-server.tailcccf0b.ts.net`.
- Вход — паролем moloko. **Passkeys в приложении не работают** (для них Apple требует
  «связанные домены», а их нет у бесплатной подписи) — в PWA они работают как раньше.

## iPhone — бесплатно (Apple ID, переподпись раз в 7 дней)

Без Mac приложение собирает GitHub Actions (macOS, бесплатно для публичного репозитория), а
подписывает **SideStore** на самом телефоне вашим Apple ID. Ограничения бесплатного Apple ID:
подпись живёт **7 дней** (SideStore продлевает её сам), не больше **3** таких приложений на
телефоне (SideStore — одно из них), без push-уведомлений.

### 1. Скачать `.ipa`

1. GitHub → репозиторий `mmeirbek/moloko` → **Actions** → **Mobile app**.
2. Либо откройте последний зелёный запуск, либо нажмите **Run workflow** (ветка `main`) и
   подождите ~10–15 минут.
3. Внизу запуска — **Artifacts** → `moloko-ios-<коммит>`. Скачается zip; внутри
   `moloko-unsigned.ipa`, `moloko-simulator.app.zip` и `SHA256SUMS`.
4. Проверьте файл: `sha256sum -c SHA256SUMS` (строка `moloko-unsigned.ipa: OK`).

### 2. Один раз: поставить SideStore через ноутбук с Linux (Manjaro)

1. `sudo pacman -S usbmuxd && sudo systemctl start usbmuxd`
2. Скачайте **iloader** (AppImage) со страницы
   [github.com/nab138/iloader/releases](https://github.com/nab138/iloader/releases),
   `chmod +x iloader*.AppImage` и запустите.
3. Подключите iPhone кабелем, разблокируйте, нажмите «Доверять этому компьютеру».
4. В iloader войдите своим Apple ID (лучше отдельным, не основным) → **Install SideStore**.
   iloader сам положит на телефон файл сопряжения.
5. На iPhone: **Настройки → Основные → VPN и управление устройством** → ваш Apple ID →
   «Доверять». **Настройки → Конфиденциальность и безопасность → Режим разработчика** →
   включить (телефон перезагрузится).
6. Из App Store поставьте **LocalDevVPN** — через него SideStore продлевает подписи без
   компьютера.

### 3. Поставить moloko

1. Перекиньте `moloko-unsigned.ipa` на телефон в «Файлы» (например, в Telegram «Избранное» →
   «Сохранить в Файлы»).
2. Откройте **SideStore** → **My Apps** → **+** → выберите `moloko-unsigned.ipa`. SideStore
   подпишет его вашим Apple ID и установит.
3. Откройте moloko → адрес сервера (оставьте предложенный) → **Сохранить и открыть** → вход.
4. Запись голоса для видео при первом использовании спросит доступ к микрофону — разрешите.

### 4. Раз в 7 дней

Включите LocalDevVPN, откройте SideStore → **My Apps** → **Refresh All**. Если пропустить срок,
moloko перестанет открываться до обновления (данные не пропадают — всё на сервере, на телефоне
только адрес). Новую версию ставят так же, как в шаге 3, поверх старой.

### Поделиться в moloko (iPhone)

Своё меню «Поделиться» (share-extension) iOS разрешает только с общей группой приложений, а её
нет у бесплатной подписи. Поэтому — «Быстрая команда», она появляется в том же меню:

1. **Быстрые команды** → **+** → вверху ⓘ → включить **«Показывать в общем доступе»**, типы —
   *Текст*, *URL*, *Веб-страницы Safari*. Назвать «В moloko».
2. Действия по порядку:
   1. **«Кодировать URL»** (Encode URL) — вход: *Ввод быстрой команды*.
   2. **«Текст»**: `moloko://share?text=` и сразу после — переменная *Закодированный URL-текст*.
   3. **«Открыть URL-адреса»** — вход: *Текст*.
3. Теперь в Safari, Заметках и т. п.: «Поделиться» → «В moloko» — откроется новый чат с этим
   текстом в поле ввода; остаётся нажать «Отправить».

Ссылка `moloko://setup` открывает экран адреса сервера; его же открывает кнопка в moloko:
**Настройки → Тема и язык → Адрес сервера в приложении** (видна только в приложении).

## iPhone — платно ($99 в год, по желанию)

Apple Developer Program даёт: подпись на год, установку через **TestFlight** (без SideStore и
кабеля), **нативные push-уведомления** (APNs) и настоящий пункт в меню «Поделиться». Для этого
нужно будет: создать App ID `kz.moloko.app`, ключ APNs, сертификат и профиль, положить их в
секреты репозитория — и доделать подпись в workflow и отправку push с сервера (отдельная задача).

## Android

1. Возьмите APK: из запуска **Mobile app** в GitHub Actions (артефакт `moloko-android-<коммит>`)
   или собранный на сервере (`/home/moloko/moloko-night/mobile/moloko-debug.apk`; там же `ios/moloko-unsigned.ipa` из CI). Проверьте:
   `sha256sum -c SHA256SUMS`.
2. Перекиньте `moloko-debug.apk` на телефон, откройте его из «Файлов» и разрешите этому
   приложению «Установку неизвестных приложений».
3. Первый запуск — адрес сервера, дальше как в браузере. «Назад» — назад по страницам, на
   первой — свернуть приложение.
4. «Поделиться» → **moloko** в любом приложении — новый чат с текстом или ссылкой.

Это debug-сборка (подписана отладочным ключом). Обновление ставится поверх, только если APK
собран тем же ключом: сборки с сервера — одним, из GitHub Actions — другим. Если Android пишет
«приложение не установлено», удалите старое и поставьте новое (на телефоне хранится только адрес).
Уведомления на Android, как и раньше, — PWA в Chrome (Web Push).

## Как это устроено

```
apps/mobile/
├── www/                     вшитые страницы: адрес сервера (index.html), «нет связи» (offline.html)
├── capacitor.config.json    appId kz.moloko.app, User-Agent «MolokoApp/0.1», errorPath
├── android/                 проект Android (Gradle); свой код — app/src/main/java/kz/moloko/app/
├── ios/App/                 проект Xcode (Swift Package Manager, без CocoaPods); свой код —
│                            App/MolokoShell.swift, App/ShellRules.swift
├── ios/tests/               тесты ShellRules на Swift (swiftc, без XCTest)
├── Dockerfile.android       образ сборки: Node 22.23.4, OpenJDK 21, Android SDK 36 (пины)
└── scripts/build-android.sh сборка APK в Docker
```

- **Плагин `MolokoShell`** (Java и Swift, одно и то же): хранит адрес (`saveServer`, `getServer`
  для вшитых страниц), решает, что открывать в окне (`ShellRules`: только origin сервера и
  вшитые страницы; прочие `http(s)`, `mailto:`, `tel:` — в систему; остальные схемы
  отбрасываются), открывает `moloko://` ссылки и общий доступ Android.
- **Канал `molokoShell`** — единственное, что доступно странице сервера: `{"type":"theme","dark":…}`
  (цвет значков строки состояния) и `{"type":"setup"}` (экран адреса). Принимается только из
  главного фрейма сохранённого origin. Веб-сторона — `apps/web/lib/shell.ts`.
- **Общий доступ** открывает `/chat/new?title=…&text=…`; веб (`features/chat/shared-draft.ts`)
  подставляет текст в поле ввода. Тот же адрес — `share_target` в манифесте PWA.
- **Микрофон** (запись голоса для видео): iOS `NSMicrophoneUsageDescription`, Android `RECORD_AUDIO`; работает, пока
  приложение на экране (в фоне WKWebView микрофон не держит).

## Сборка

```bash
# Android: тесты правил + debug APK (всё в Docker, ~3 ГБ кэша в build/)
OUT=/home/moloko/moloko-night/mobile apps/mobile/scripts/build-android.sh
CHECK_ONLY=1 apps/mobile/scripts/build-android.sh     # только тесты

# iOS: только на macOS со свежим Xcode (или в GitHub Actions, workflow .github/workflows/mobile.yml)
cd apps/mobile && npm ci && npx cap sync ios && ios/tests/run.sh
open ios/App/App.xcodeproj
```

После правок в `www/` или `capacitor.config.json` нужен `npx cap sync` (копирует страницы и
конфиг в нативные проекты; эти копии в git не хранятся).
