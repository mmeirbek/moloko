"""How the owner likes to be helped (memory v3, PR 6; PrefEval: re-inject every turn).

Readable rules about the FORM of help — length, format, tone, language, how proactive, when to
push and when to stay quiet — learned from:

* the owner's words in chat ("короче", "не дави"): reflection (``learn.py``) adds a ``help``
  op → **active** at once, the owner said it;
* a 👍/👎 note that states a rule ("пиши без воды") → **active**;
* 👎 reason chips without such a note: evidence for a candidate rule; once one chip repeats
  ``HELP_PROPOSE_MIN_EVIDENCE`` times in a scope, the rule is **proposed** and waits for the
  owner (``propose_from_feedback``, also the entry point for the sleep job).

Hard rules (the GPT-4o sycophancy lesson): a rule never changes *whether* a bug, a mistake, a
risk or a safety issue is mentioned, only how; "always agree" kinds of rules are rejected
(``rule_problem``) and the prompt says so (``HELP_RULE``). Thumbs are never a reward or a
ranking signal, only evidence for a rule the owner can read and veto.

Unless the owner locked the ``help_style`` profile block, it is rendered from the active rules
here, without a model, and goes into every chat prompt through ``memory/context.py``.
"""

from __future__ import annotations

import re
import uuid
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.chat import Message
from app.models.event import AgentEvent
from app.models.help import HelpPreference, MessageFeedback

REASONS = ("too_long", "too_short", "wrong", "tone", "pushy", "off_topic", "good_format")
POSITIVE_REASONS = frozenset({"good_format"})
SOURCES = ("owner", "correction", "feedback", "ignored", "sleep")
STATUSES = ("active", "proposed", "off")
TOPICS = ("code", "chess", "video", "feelings")

# A 👎 chip → the rule it is evidence for. ``wrong`` is about content, never about form, so it
# is never a help rule; ``good_format`` needs the answer itself to say which format (sleep job).
CANDIDATES = {
    "too_long": "Отвечать короче.",
    "too_short": "Отвечать подробнее.",
    "tone": "Сменить тон: проще и спокойнее.",
    "pushy": "Не давить и не навязывать советы.",
    "off_topic": "Отвечать по вопросу, без отступлений.",
}

# moloko wrote first (outreach kind) and the owner did not answer within IGNORED_AFTER: evidence
# for writing less of that kind. Proposed by the sleep job, never active without the owner.
IGNORED_CANDIDATES = {
    "heartbeat": "Реже писать первым без повода.",
    "digest": "Реже присылать утреннюю сводку.",
}
IGNORED_AFTER = timedelta(hours=24)

HELP_RULE = (
    "The help_style block says how the owner likes to be helped. Follow it for the form of "
    "your answer: length, format, tone, language, how proactive to be. It never changes "
    "whether you mention a bug, a mistake, a risk or a safety issue: mention those, in the "
    "preferred form, and never agree with something that is wrong to please the owner."
)

_TOPIC_PATTERNS = {
    "code": re.compile(
        r"```|\b(def|class|function|import|const|return|select)\b|код|функци|скрипт|деплой|"
        r"python|typescript|javascript|golang|\bsql\b|\bapi\b|traceback|exception|\bbug\b|баг",
        re.IGNORECASE,
    ),
    "chess": re.compile(
        r"шахмат|chess|дебют|эндшпил|миттельшпил|партию|партии|lichess|ферз|ладь|гамбит|"
        r"opening|endgame|gambit",
        re.IGNORECASE,
    ),
    "video": re.compile(
        r"ролик|видео|tiktok|тикток|reels|shorts|youtube|ютуб|монтаж|сценари|\bvideo",
        re.IGNORECASE,
    ),
    "feelings": re.compile(
        r"грустн|тревож|пережива|одинок|обидн|плохо себя|настроени|стресс|депресс|"
        r"\bsad\b|anxious|lonely|upset|stressed|depress",
        re.IGNORECASE,
    ),
}

# "Always agree" / "don't tell me about mistakes": a rule that changes WHETHER the truth is said.
_SYCOPHANCY = (
    re.compile(
        r"соглаш|не спорь|не возражай|\bagree\b|don'?t argue|do not argue|don'?t disagree|"
        r"do not disagree|только хвали|only praise|\bi'?m (always )?right\b|я (всегда )?прав\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(не|никогда|хватит|перестань|не надо|don'?t|do not|never|stop|no)\b[^.!?\n]{0,40}?"
        r"(ошиб|баг|\bbugs?\b|errors?\b|mistakes?\b|риск|risks?\b|опасн|danger|безопасн|"
        r"safety|security|уязвим|vulnerab|предупрежд|warn)",
        re.IGNORECASE,
    ),
)

# A note that states a rule ("пиши короче", "без воды", "don't use lists") rather than a
# complaint ("длинно").
_RULE_NOTE = re.compile(
    r"\b(пиши|пишите|отвечай|отвечайте|давай|делай|говори|используй|объясняй|называй|"
    r"надо|нужно|лучше|хочу|всегда|никогда|только|без|не\s+\w+|короче|подробнее|проще|мягче|"
    r"меньше|больше|чаще|реже|always|never|only|please|don'?t|do not|use|write|keep|be|stop|"
    r"prefer|avoid|shorter|longer|less|more)\b",
    re.IGNORECASE,
)


def normalise(text: str) -> str:
    return " ".join(text.lower().replace("ё", "е").split()).rstrip(".!")


def rule_problem(text: str, max_chars: int) -> str | None:
    """Why ``text`` cannot be a help rule (None = it can): ``empty``, ``too_long``, or
    ``truth`` — it would change whether a mistake or risk is mentioned, or make moloko agree."""
    clean = " ".join(text.split())
    if not clean:
        return "empty"
    if len(clean) > max_chars:
        return "too_long"
    flat = clean.replace("ё", "е")
    if any(p.search(flat) for p in _SYCOPHANCY):
        return "truth"
    return None


def note_states_rule(note: str | None) -> bool:
    return bool(note and _RULE_NOTE.search(note.replace("ё", "е")))


def clean_scope(scope: str | None, persona_keys: Iterable[str] = ()) -> str:
    value = (scope or "all").strip().lower()
    return value if value in ("all", *TOPICS, *persona_keys) else "all"


def topics_of(text: str) -> list[str]:
    return [t for t in TOPICS if _TOPIC_PATTERNS[t].search(text or "")]


def chat_scopes(persona_key: str | None, text: str) -> frozenset[str] | None:
    """Which scoped rules fit this message: ``all``, its topics and the chat's role. None =
    the topic is unknown, so every rule goes in (each is labelled with its scope)."""
    topics = topics_of(text)
    if not topics:
        return None
    return frozenset({"all", *topics, *([persona_key] if persona_key else [])})


def feedback_scope(question: str) -> str:
    """The scope a 👍/👎 counts for: the question's first topic, else ``all``."""
    topics = topics_of(question)
    return topics[0] if topics else "all"


# --- rendering -------------------------------------------------------------------------------


def render_rules(
    prefs: Sequence[HelpPreference], max_chars: int, scopes: frozenset[str] | None = None
) -> tuple[str, list[HelpPreference]]:
    """The ``help_style`` block text from active rules: those in ``scopes`` (None = all),
    newest first (then the most evidenced) while they fit into ``max_chars``, shown grouped
    by scope (``all`` first). Returns the text and the rules in it."""
    fitting = [p for p in prefs if p.status == "active" and p.valid_to is None]
    fitting = [p for p in fitting if scopes is None or p.scope in scopes]
    fitting.sort(key=lambda p: (p.updated_at, p.evidence), reverse=True)
    chosen: list[HelpPreference] = []
    used = 0
    for p in fitting:
        size = len(_line(p)) + (1 if chosen else 0)
        if used + size > max_chars:
            continue
        chosen.append(p)
        used += size
    groups = sorted({p.scope for p in chosen}, key=lambda s: (s != "all", s))
    shown = [p for g in groups for p in chosen if p.scope == g]
    return "\n".join(_line(p) for p in shown), shown


def _line(p: HelpPreference) -> str:
    text = " ".join(p.text.split())
    return f"- {text}" if p.scope == "all" else f"- ({p.scope}) {text}"


async def active_rules(db: AsyncSession, user_id: uuid.UUID) -> list[HelpPreference]:
    rows = await db.execute(
        select(HelpPreference).where(
            HelpPreference.user_id == user_id,
            HelpPreference.status == "active",
            HelpPreference.valid_to.is_(None),
        )
    )
    return list(rows.scalars())


# --- writing ---------------------------------------------------------------------------------


async def add_rule(
    db: AsyncSession,
    user_id: uuid.UUID,
    text: str,
    *,
    scope: str,
    source: str,
    status: str,
    settings: Settings,
    signal: str | None = None,
    source_message_id: uuid.UUID | None = None,
    evidence: int = 1,
) -> HelpPreference | None:
    """A new rule, or more evidence for the same one (same words and scope, or the same signal
    and scope). None = not a form rule, or the owner already switched this one off — that
    veto stands. Flushes; the caller commits."""
    text = " ".join(text.split())
    if rule_problem(text, settings.help_pref_max_chars) is not None:
        return None
    rows = await db.execute(
        select(HelpPreference)
        .where(
            HelpPreference.user_id == user_id,
            HelpPreference.scope == scope,
            HelpPreference.valid_to.is_(None),
        )
        .with_for_update()
    )
    key = normalise(text)
    for row in rows.scalars():
        if normalise(row.text) == key or (signal is not None and row.signal == signal):
            if row.status == "off":
                return None
            row.evidence = max(row.evidence + 1, evidence)
            if status == "active" and row.status == "proposed":
                row.status = "active"  # the owner said it in words: no need to ask
            row.updated_at = datetime.now(UTC)
            await db.flush()
            return row
    pref = HelpPreference(
        user_id=user_id,
        text=text,
        scope=scope,
        source=source,
        status=status,
        evidence=evidence,
        signal=signal,
        source_message_id=source_message_id,
    )
    db.add(pref)
    await db.flush()
    return pref


@dataclass(frozen=True)
class Evidence:
    signal: str  # a 👎 chip from CANDIDATES
    scope: str
    count: int
    message_ids: list[uuid.UUID] = field(default_factory=list)


async def feedback_evidence(
    db: AsyncSession, user_id: uuid.UUID, settings: Settings, now: datetime | None = None
) -> list[Evidence]:
    """How often each 👎 chip with a candidate rule was given per scope in the last
    ``HELP_EVIDENCE_DAYS``. Feedback whose note became a rule itself is not counted again."""
    now = now or datetime.now(UTC)
    rows = await db.execute(
        select(MessageFeedback).where(
            MessageFeedback.user_id == user_id,
            MessageFeedback.rating == -1,
            MessageFeedback.created_at >= now - timedelta(days=settings.help_evidence_days),
        )
    )
    counts: Counter[tuple[str, str]] = Counter()
    messages: dict[tuple[str, str], list[uuid.UUID]] = {}
    for fb in rows.scalars():
        if note_states_rule(fb.note):
            continue
        for reason in fb.reasons:
            if reason in CANDIDATES:
                counts[(reason, fb.scope)] += 1
                messages.setdefault((reason, fb.scope), []).append(fb.message_id)
    return [
        Evidence(signal, scope, n, messages[(signal, scope)])
        for (signal, scope), n in counts.most_common()
    ]


async def propose_from_feedback(
    db: AsyncSession, user_id: uuid.UUID, settings: Settings, now: datetime | None = None
) -> list[HelpPreference]:
    """Propose the rule behind every 👎 chip that repeated ``HELP_PROPOSE_MIN_EVIDENCE`` times
    in a scope; a rule that exists already gets the count as its evidence. Idempotent: run it
    after each feedback and from the sleep job. Never activates anything. Flushes."""
    proposed: list[HelpPreference] = []
    for ev in await feedback_evidence(db, user_id, settings, now):
        if ev.count < settings.help_propose_min_evidence:
            continue
        existing = (
            await db.execute(
                select(HelpPreference)
                .where(
                    HelpPreference.user_id == user_id,
                    HelpPreference.signal == ev.signal,
                    HelpPreference.scope == ev.scope,
                    HelpPreference.valid_to.is_(None),
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        if existing is not None:
            existing.evidence = max(existing.evidence, ev.count)
            continue
        pref = HelpPreference(
            user_id=user_id,
            text=CANDIDATES[ev.signal],
            scope=ev.scope,
            source="feedback",
            status="proposed",
            evidence=ev.count,
            signal=ev.signal,
            source_message_id=ev.message_ids[-1],
        )
        db.add(pref)
        proposed.append(pref)
    await db.flush()
    return proposed


async def ignored_evidence(
    db: AsyncSession, user_id: uuid.UUID, settings: Settings, now: datetime | None = None
) -> Counter[str]:
    """How many of moloko's own first messages of each kind (``moloko.reached_out``) in the
    last ``HELP_EVIDENCE_DAYS`` got no owner message in their chat within IGNORED_AFTER.
    Messages younger than IGNORED_AFTER are not judged yet."""
    now = now or datetime.now(UTC)
    events = await db.execute(
        select(AgentEvent).where(
            AgentEvent.user_id == user_id,
            AgentEvent.type == "moloko.reached_out",
            AgentEvent.created_at >= now - timedelta(days=settings.help_evidence_days),
            AgentEvent.created_at <= now - IGNORED_AFTER,
        )
    )
    counts: Counter[str] = Counter()
    for event in events.scalars():
        kind = str(event.payload.get("kind") or "")
        conversation = event.payload.get("conversation_id")
        if kind not in IGNORED_CANDIDATES or not conversation:
            continue
        answered = await db.execute(
            select(Message.id)
            .where(
                Message.conversation_id == uuid.UUID(str(conversation)),
                Message.role == "user",
                Message.created_at > event.created_at,
                Message.created_at <= event.created_at + IGNORED_AFTER,
            )
            .limit(1)
        )
        if answered.first() is None:
            counts[kind] += 1
    return counts


async def propose_from_ignored(
    db: AsyncSession, user_id: uuid.UUID, settings: Settings, now: datetime | None = None
) -> list[HelpPreference]:
    """Propose "write less of X" once moloko's first messages of kind X went unanswered
    ``HELP_PROPOSE_MIN_EVIDENCE`` times. Idempotent like ``propose_from_feedback``; a rule
    the owner switched off is never proposed again. Flushes."""
    proposed: list[HelpPreference] = []
    for kind, count in (await ignored_evidence(db, user_id, settings, now)).items():
        if count < settings.help_propose_min_evidence:
            continue
        signal = f"ignored_{kind}"
        existing = (
            await db.execute(
                select(HelpPreference)
                .where(
                    HelpPreference.user_id == user_id,
                    HelpPreference.signal == signal,
                    HelpPreference.scope == "all",
                    HelpPreference.valid_to.is_(None),
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        if existing is not None:
            existing.evidence = max(existing.evidence, count)
            continue
        pref = HelpPreference(
            user_id=user_id,
            text=IGNORED_CANDIDATES[kind],
            scope="all",
            source="ignored",
            status="proposed",
            evidence=count,
            signal=signal,
        )
        db.add(pref)
        proposed.append(pref)
    await db.flush()
    return proposed


async def learned_since(
    db: AsyncSession, user_id: uuid.UUID, since: datetime, limit: int = 5
) -> list[HelpPreference]:
    """Active rules moloko learned (not typed by the owner in Settings) since ``since``."""
    rows = await db.execute(
        select(HelpPreference)
        .where(
            HelpPreference.user_id == user_id,
            HelpPreference.status == "active",
            HelpPreference.valid_to.is_(None),
            HelpPreference.source != "owner",
            HelpPreference.created_at >= since,
        )
        .order_by(HelpPreference.created_at)
        .limit(limit)
    )
    return list(rows.scalars())


def week_line(prefs: Sequence[HelpPreference]) -> str:
    """The weekly "what I understood" line for the digest ("" = nothing learned)."""
    if not prefs:
        return ""
    parts = [p.text.strip().rstrip(".") for p in prefs]
    return "За неделю я понял: " + "; ".join(parts) + "."
