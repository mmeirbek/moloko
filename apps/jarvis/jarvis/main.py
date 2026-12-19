"""Jarvis: hears «Джарвис …», does it, and speaks first when it matters (rules.py)."""

from __future__ import annotations

import logging
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import numpy as np

from jarvis import claude, desktop
from jarvis.brain import Brain, Decision
from jarvis.commands import Action, parse, site_in
from jarvis.config import Config
from jarvis.ears import Ears
from jarvis.face import Face
from jarvis.memory import Alarms, Diary, Moloko, about_text, live_text, today_summary
from jarvis.mouth import Mouth
from jarvis.rules import Observation, State, evaluate
from jarvis.voice_id import ENROLL_PHRASES, VoiceId
from jarvis.wake import addressed

log = logging.getLogger("jarvis")
ACK_AFTER = 1.2  # seconds of thinking before «Секунду.»
FOLLOW_UP = 8.0  # after a bare «Джарвис», the next phrase is the command
WATCH_EVERY = 30
ACKS = ("Секунду.", "Сейчас.", "Так, думаю.", "Минуту.")


class Jarvis:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.diary = Diary(cfg.diary_dir)
        self.alarms = Alarms(cfg.state_dir / "alarms.json")
        self.moloko = Moloko(cfg)
        self.brain = Brain(cfg)
        self.face = Face(cfg, self.diary, self.moloko)
        self.mouth = Mouth(cfg, on_state=lambda s: self.face.set(state=s))
        self.observer = desktop.Observer()
        self.window = ""
        self.awaiting_until = 0.0
        self.busy = threading.Lock()
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="brain")
        self.voice = VoiceId(cfg.speaker_model, cfg.state_dir / "voiceprint.npy", cfg.voice_match)
        self.enrolling: list[np.ndarray] | None = None  # phrases for «запомни мой голос»
        self.enroll_until = 0.0

    # --- speaking -------------------------------------------------------------------------
    def say(self, text: str, volume: float | None = None) -> None:
        text = text.strip()
        if not text:
            return
        log.info("jarvis says (%d chars)", len(text))
        self.diary.add("jarvis", text)
        self.face.set(line=text)
        self.mouth.say(text, volume)

    def about(self) -> str:
        return about_text(self.moloko.snapshot())

    def live(self) -> str:
        today = datetime.now().date().isoformat()
        return live_text(
            self.moloko.snapshot(), self.alarms.upcoming(), self.diary.day(today), self.window
        )

    # --- hearing --------------------------------------------------------------------------
    def heard(self, text: str, over_voice: bool = False, audio: np.ndarray | None = None) -> None:
        if self.enrolling is not None and not over_voice and audio is not None:
            self.learn_voice(audio)
            return
        command = addressed(text, over_voice, self.mouth.saying)
        if command is None:
            if over_voice or time.monotonic() > self.awaiting_until:
                return  # not for Jarvis (or its own voice, or the room, while it spoke)
            command = text
        if audio is not None and not self.voice.is_owner(audio):
            log.info("another voice; ignored")
            return
        if over_voice:
            self.mouth.stop()  # «Джарвис…» cuts it off
        self.awaiting_until = 0.0
        self.face.show()
        if not command:
            self.awaiting_until = time.monotonic() + FOLLOW_UP
            self.face.set(state="listening")
            self.say("Слушаю.")
            return
        self.diary.add("owner", command)
        self.face.set(state="thinking", line=command)
        threading.Thread(target=self.handle, args=(command,), daemon=True).start()

    def learn_voice(self, audio: np.ndarray) -> None:
        assert self.enrolling is not None
        if time.monotonic() > self.enroll_until:
            self.enrolling = None
            return
        self.enrolling.append(audio)
        if len(self.enrolling) < ENROLL_PHRASES:
            return
        phrases, self.enrolling = self.enrolling, None
        self.voice.remember(phrases)
        self.say("Запомнил твой голос. Теперь слушаюсь только тебя.")

    def handle(self, command: str) -> None:
        now = datetime.now()
        action = parse(command, now)
        if action is not None and action.kind == "stop":
            self.mouth.stop()
            self.face.set(state="idle")
            return
        if action is None:
            pending = self.pool.submit(self.brain.decide, command, self.about(), self.live(), now)
            try:
                decision = pending.result(timeout=ACK_AFTER)
            except TimeoutError:  # a slow answer: say something so he knows Jarvis heard
                self.say(random.choice(ACKS))  # noqa: S311
                decision = pending.result()
        else:
            decision = Decision("", action)
        self.act(decision)

    # --- doing ----------------------------------------------------------------------------
    def act(self, decision: Decision) -> None:
        a: Action | None = decision.action
        if a is None:
            self.say(decision.say or "Не расслышал. Повтори, пожалуйста.")
            return
        if a.kind == "volume":
            desktop.volume(a.value)
            self.say("Громче." if a.value == "+" else "Тише.")
        elif a.kind == "mute":
            desktop.mute(a.value == "on")
            if a.value == "off":
                self.say("Звук включён.")
        elif a.kind == "media":
            if not desktop.media(a.value):
                self.say("Сейчас ничего не играет.")
        elif a.kind == "today":
            self.say(today_summary(self.alarms.upcoming(), self.moloko.snapshot(), datetime.now()))
        elif a.kind == "enroll":
            self.enrolling, self.enroll_until = [], time.monotonic() + 90
            self.say("Скажи четыре любые фразы, по одной, с паузами. Я послушаю.")
        elif a.kind == "forget_voice":
            self.voice.forget()
            self.say("Забыл твой голос. Теперь слушаю всех.")
        elif a.kind == "time":
            self.say(f"Сейчас {datetime.now():%H:%M}.")
        elif a.kind == "open_url":
            desktop.open_url(a.value)
            self.say(decision.say or "Открываю.")
        elif a.kind == "youtube":
            self.say(decision.say or f"Ищу видео: {a.value}.")
            desktop.open_url(desktop.first_video(a.value))
        elif a.kind == "alarm":
            at = datetime.fromisoformat(a.value)
            self.alarms.add(a.value, a.label)
            day = "сегодня" if at.date() == datetime.now().date() else "завтра"
            what = f" — {a.label}" if a.label else ""
            self.say(f"Поставил на {at:%H:%M}, {day}{what}.")
        elif a.kind in ("desktop", "ask_claude"):
            self.say("Сейчас сделаю." if a.kind == "desktop" else "Спрошу Claude, это непросто.")
            if not self.busy.acquire(blocking=False):
                self.say("Я ещё занят прошлой задачей. Скажу, когда закончу.")
                return
            try:
                self.face.set(state="working" if a.kind == "desktop" else "thinking")
                if a.kind == "desktop" and (site := site_in(a.value)):
                    desktop.open_url(site)
                    time.sleep(3)
                where = f"Владелец сейчас в городе {self.cfg.city}. " if self.cfg.city else ""
                outcome = (
                    claude.desktop(self.cfg, a.value)
                    if a.kind == "desktop"
                    else claude.ask(self.cfg, where + a.value)
                )
                self.diary.add("event", f"{'готово' if outcome.ok else 'не вышло'}: {a.value}")
                self.say(outcome.say)
            finally:
                self.busy.release()

    # --- speaking first -------------------------------------------------------------------
    def watch(self) -> None:
        path = self.cfg.state_dir / "rules.json"
        state = State.load(path)
        while True:
            try:
                self.window, active = self.observer.look()
                for event in evaluate(
                    state, Observation(datetime.now(), self.window, active), self.cfg
                ):
                    state.save(path)
                    if event == "morning":
                        self.face.show()
                    text = self.brain.compose(
                        event, self.about(), self.live(), self.diary.jarvis_said(), datetime.now()
                    )
                    self.diary.add(
                        "event", {"morning": "утро", "sleep": "ночь", "break": "перерыв"}[event]
                    )
                    self.say(text)
                state.save(path)
                for alarm in self.alarms.due(datetime.now()):
                    desktop.mute(False)  # an alarm is heard even after «выключи звук»
                    self.face.show()
                    label = f" {alarm.label}." if alarm.label else ""
                    self.say(
                        f"Будильник! Сейчас {datetime.now():%H:%M}.{label} Пора вставать.",
                        volume=self.cfg.day_volume,
                    )
            except Exception:  # one bad look must not stop the loop
                log.exception("watch failed")
            time.sleep(WATCH_EVERY if not self.alarms.upcoming() else 10)

    def run(self) -> None:
        Ears(self.cfg, self.mouth.speaking, self.heard)
        threading.Thread(target=self.watch, name="watch", daemon=True).start()
        log.info("Jarvis is listening")
        threading.Event().wait()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    Jarvis(Config()).run()


if __name__ == "__main__":
    main()
