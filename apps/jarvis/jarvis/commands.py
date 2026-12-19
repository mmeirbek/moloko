"""Fast path: commands Jarvis understands without a model (owner: «простое локально»).
``parse`` turns a spoken command into an Action or None (then the local model decides)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.parse import quote_plus

SITES = {
    "ютуб": "https://www.youtube.com",
    "youtube": "https://www.youtube.com",
    "гитхаб": "https://github.com",
    "github": "https://github.com",
    "почту": "https://mail.google.com",
    "почта": "https://mail.google.com",
    "gmail": "https://mail.google.com",
    "телеграм": "https://web.telegram.org",
    "chatgpt": "https://chatgpt.com",
    "чат gpt": "https://chatgpt.com",
    "чатгпт": "https://chatgpt.com",
    "шахматы": "https://www.chess.com",
    "chess.com": "https://www.chess.com",
    "чесском": "https://www.chess.com",
    "чес ком": "https://www.chess.com",
    "молоко": "http://127.0.0.1:8080",
    "moloko": "http://127.0.0.1:8080",
    "тикток": "https://www.tiktok.com",
    "переводчик": "https://translate.google.com",
}
NUMBERS = {
    "ноль": 0,
    "один": 1,
    "одну": 1,
    "одна": 1,
    "два": 2,
    "две": 2,
    "три": 3,
    "четыре": 4,
    "пять": 5,
    "шесть": 6,
    "семь": 7,
    "восемь": 8,
    "девять": 9,
    "десять": 10,
    "одиннадцать": 11,
    "двенадцать": 12,
    "пятнадцать": 15,
    "двадцать": 20,
    "тридцать": 30,
    "сорок": 40,
    "сорок пять": 45,
    "пятьдесят": 50,
    "полчаса": 30,
    "час": 60,
}


@dataclass(frozen=True)
class Action:
    kind: str  # open_url youtube alarm time stop desktop ask_claude enroll forget_voice
    # volume mute media today
    value: str = ""
    label: str = ""


def _num(word: str) -> int | None:
    word = word.strip()
    if word.isdigit():
        return int(word)
    return NUMBERS.get(word)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().replace("ё", "е")).strip(" .,!?")


_YT = re.compile(
    r"^(?:открой|включи|покажи|найди|запусти)\s+(?:мне\s+)?(?:на\s+)?(?:ютуб[еа]?|youtube)?"
    r"\s*(?:и\s+)?(?:открой|включи|найди|покажи)?\s*(?:видео|ролик|видос)\s+(?:про|о|об|по)?\s*(.+)$"
)
_MUSIC = re.compile(
    r"^(?:включи|поставь)\s+(?:мне\s+)?(.*(?:музык|песн|трек|плейлист|подкаст|послушать|радио).*)$"
)
_YT_SEARCH = re.compile(r"^(?:найди|поищи)\s+(?:на\s+)?(?:ютубе|youtube)\s+(.+)$")
_OPEN = re.compile(r"^(?:открой|зайди на|перейди на|запусти)\s+(.+)$")
_DOMAIN = re.compile(r"^([a-z0-9-]+(?:\.[a-z0-9-]+)+)(?:/\S*)?$")
_ALARM_AT = re.compile(
    r"будильник\s+(?:на|в)\s+(\d{1,2}|[а-я]+)"
    r"(?:[:.\s]+(?!утра|вечера|дня|ночи)(\d{2}|[а-я]+(?: (?!утра|вечера|дня|ночи)[а-я]+)?))?"
    r"(?:\s+(утра|вечера|дня|ночи))?"
)
_ALARM_IN = re.compile(
    r"(?:будильник|напомн\w*|напомин\w*|разбуди)(\D*?)\s*через\s+(?:(\d+|[а-я]+(?: [а-я]+)?)\s+)?"
    r"(минут|час)\w*\s*(.*)$"
)
_CHESS_GAME = re.compile(r"(партию|партия|игру|сыграть|сыграем)")


def _alarm_at(match: re.Match[str], now: datetime) -> datetime | None:
    hour = _num(match.group(1))
    minute = _num(match.group(2)) if match.group(2) else 0
    if hour is None or minute is None or hour > 23 or minute > 59:
        return None
    part = match.group(3)
    if part in ("вечера", "дня") and hour < 12:
        hour += 12
    at = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if at <= now:
        at += timedelta(days=1)
    return at


_LOUDER = re.compile(r"^(?:сделай\s+)?(?:громче|погромче|прибавь(?:\s+(?:громкость|звук))?)$")
_QUIETER = re.compile(r"^(?:сделай\s+)?(?:тише|потише|убавь(?:\s+(?:громкость|звук))?)$")
_MUTE = re.compile(r"^(?:выключи звук|без звука|отключи звук|замьють)$")
_UNMUTE = re.compile(r"^(?:включи звук|верни звук)$")
_PAUSE = re.compile(r"^(?:пауза|поставь на паузу|останови(?: видео| музыку)?|стоп видео)$")
_PLAY = re.compile(r"^(?:продолжи|играй|сними с паузы|продолжай)$")
_NEXT = re.compile(r"^(?:следующ\w+(?: видео| трек| песн\w+)?|дальше|переключи)$")
_PREV = re.compile(r"^(?:предыдущ\w+(?: видео| трек| песн\w+)?|назад)$")
_TODAY = re.compile(
    r"(?:что у меня сегодня|какие (?:у меня )?планы|что на сегодня|план на сегодня)"
)
_WEATHER = re.compile(r"погод")


def _instant(text: str) -> Action | None:
    """Sound, media and «what's today»: answered at once, without any model."""
    for pattern, kind, value in (
        (_LOUDER, "volume", "+"),
        (_QUIETER, "volume", "-"),
        (_MUTE, "mute", "on"),
        (_UNMUTE, "mute", "off"),
        (_PAUSE, "media", "Pause"),
        (_PLAY, "media", "Play"),
        (_NEXT, "media", "Next"),
        (_PREV, "media", "Previous"),
    ):
        if pattern.match(text):
            return Action(kind, value)
    if _TODAY.search(text):
        return Action("today")
    if _WEATHER.search(text):
        return Action(
            "ask_claude", "Какая сейчас погода и что будет сегодня? Одно-два предложения."
        )
    return None


def parse(command: str, now: datetime) -> Action | None:
    text = _clean(command)
    if not text:
        return None
    if action := _instant(text):
        return action
    if re.fullmatch(r"(стоп|хватит|замолчи|отмена)", text):
        return Action("stop")
    if re.search(r"(запомни|выучи)\s+(мой\s+)?голос", text):
        return Action("enroll")
    if re.search(r"забудь\s+(мой\s+)?голос", text):
        return Action("forget_voice")
    if re.search(r"(сколько времени|который час|сколько сейчас времени)", text):
        return Action("time")
    if m := _ALARM_IN.search(text):
        amount = _num(m.group(2)) if m.group(2) else 1
        if amount is not None:
            minutes = amount * 60 if m.group(3).startswith("час") else amount
            said = (
                m.group(1).strip() or m.group(4).strip()
            )  # «напомни X через…» or «…через 10 минут X»
            label = re.sub(r"^(?:мне|меня)$|^(?:мне|меня)\s+", "", said)
            at = (now + timedelta(minutes=minutes)).isoformat(timespec="minutes")
            return Action("alarm", at, label)
    if m := _ALARM_AT.search(text):
        at = _alarm_at(m, now)
        if at is not None:
            return Action("alarm", at.isoformat(timespec="minutes"))
    if ("chess" in text or "шахмат" in text or "чес" in text) and _CHESS_GAME.search(text):
        return Action("desktop", command.strip())
    if m := _MUSIC.match(text):
        return Action("youtube", m.group(1).strip())
    if m := _YT.match(text) or _YT_SEARCH.match(text):
        return Action("youtube", m.group(1).strip())
    if m := _OPEN.match(text):
        target = m.group(1).strip()
        if target in SITES:
            return Action("open_url", SITES[target])
        if d := _DOMAIN.match(target.replace(" точка ", ".").replace(" ", "")):
            return Action("open_url", f"https://{d.group(0)}")
    return None


def youtube_search_url(query: str) -> str:
    return f"https://www.youtube.com/results?search_query={quote_plus(query)}"


_ANY_DOMAIN = re.compile(
    r"\b([a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|org|net|ru|kz|io|ai|app|dev|tv))\b"
)


def site_in(task: str) -> str | None:
    """The site a desktop task is about, to open before Claude starts (focus on Hyprland is
    unreliable for an agent, a fresh tab is not)."""
    text = _clean(task)
    if m := _ANY_DOMAIN.search(text):
        domain = m.group(1)
        return "https://www.chess.com/play/online" if domain == "chess.com" else f"https://{domain}"
    if "chess" in text or "шахмат" in text or "чес" in text:
        return "https://www.chess.com/play/online"
    for name, url in SITES.items():
        if re.search(rf"\b{re.escape(name)}\b", text):
            return url
    return None
