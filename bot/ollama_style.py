"""Short-lived conversation context for Ollama."""
import json
import re
from dataclasses import dataclass
from time import monotonic


STYLE_INSTRUCTIONS = """
Aiemmat user- ja assistant-viestit ovat tämän keskustelun lyhyt historia.
Vastaa uusimpaan user-viestiin ja käytä edellisiä vuoroja jatkokysymyksiin.
Kun "istunto.jatkuu" on tosi, aloita suoraan vastauksesta. Edellinen
tervehdys kuuluu historiaan. "istunto.tyyli" on sävyehdotus.
Ne eivät muuta komentoja, oikeuksia tai muita pysyviä ohjeita.

Aloita suoraan asian sisällöstä. Noudata pyydettyä muotoa: jos käyttäjä
pyytää yhden säkeen, kirjoita yksi säe. Kirjoita vastaus vain kerran.
Jos keskustelun sävy muuttuu, voit lisätä loppuun erillisen [tyyli:…]-rivin.
""".strip()

_MAX_STYLE = 160
_MAX_TURN = 350
_MAX_EXCHANGES = 8
_MAX_SESSIONS = 128
_STYLE_MARKER = re.compile(
    r"\[tyyli:[ \t]*((?:\[[^\[\]\r\n]*\]|[^\[\]\r\n])*)\]",
    re.IGNORECASE,
)
_PERSON_REFERENCE = re.compile(r"\[henkilo_\d+\]|<@!?\d+>")

_OPENING_GREETING = re.compile(
    r"^(?:hei|moi|moikka|heippa|terve|tervehdys|hi|hello|hey)[!.]\s+",
    re.IGNORECASE,
)


def strip_repeat_greeting(answer: str) -> str:
    """Remove a standalone opening greeting when there is an answer after it."""
    return _OPENING_GREETING.sub("", answer, count=1).lstrip() or answer


@dataclass(frozen=True)
class Session:
    style: str = ""
    exchanges: tuple[tuple[str, str], ...] = ()
    text_target: tuple[str, str] | None = None
    message_ids: tuple[tuple[int, int], ...] = ()
    last_author_id: int | None = None
    updated: float = 0.0


class SessionMemory:
    def __init__(self):
        self._sessions: dict[tuple[int, int | None], Session] = {}

    def resolve_scope(self, scope: tuple[int, int | None], author_id: int, standalone: bool):
        channel, root = scope
        if root is None:
            return scope
        for key, session in reversed(self._sessions.items()):
            if key[0] != channel:
                continue
            if standalone:
                if session.last_author_id == author_id and monotonic() - session.updated < 600:
                    return key
                break
            if key == scope or any(root in pair for pair in session.message_ids):
                return key
        return scope

    def style(self, scope: tuple[int, int | None]) -> str:
        session = self._sessions.get(scope)
        return session.style if session else ""

    def text_target(self, scope: tuple[int, int | None]) -> tuple[str, str] | None:
        session = self._sessions.get(scope)
        if session and session.text_target:
            return session.text_target
        return next((prior.text_target for key, prior in reversed(self._sessions.items())
                     if key[0] == scope[0] and prior.text_target), None)

    def add_context(self, scope: tuple[int, int | None], payload: str) -> str:
        session = self._sessions.get(scope)
        if session is None:
            return payload
        data = json.loads(payload)
        data["istunto"] = {"jatkuu": bool(session.exchanges)}
        if session.style:
            data["istunto"]["tyyli"] = session.style
        data["viesti"] = data.pop("viesti")
        return json.dumps(data, ensure_ascii=False)

    def chat_history(self, scope: tuple[int, int | None]) -> list[dict[str, str]]:
        session = self._sessions.get(scope)
        messages = []
        if session:
            for prompt, answer in session.exchanges:
                messages.extend((
                    {"role": "user", "content": prompt},
                    {"role": "assistant", "content": answer},
                ))
        return messages

    def message_ids(self, scope: tuple[int, int | None]) -> frozenset[int]:
        session = self._sessions.get(scope)
        return frozenset(item for pair in session.message_ids for item in pair) if session else frozenset()

    def remember(
        self, scope: tuple[int, int | None], payload: str, answer: str, style: str | None,
        text_target: tuple[str, str] | None = None,
        message_ids: tuple[int, int] = (0, 0), author_id: int | None = None,
    ):
        session = self._sessions.pop(scope, Session())
        # Resolve request-local references before saving the turn.
        data = json.loads(payload)
        names = {person["viite"]: person["nimi"] for person in data.get("henkilöt", [])}
        author = next(
            (person["nimi"] for person in data.get("henkilöt", []) if "kirjoittaja" in person["roolit"]),
            None,
        )
        prompt = data["viesti"]
        if data.get("kuvaus"):
            prompt += "\nKuvakuvaus: " + data["kuvaus"][:1500] + "\nLähde: " + str(data.get("lahde", ""))
        if author:
            prompt = f"{author}: {prompt}"
        exchange = tuple(
            _PERSON_REFERENCE.sub(lambda match: names.get(match[0], "@henkilö"), text)[:(_MAX_TURN + 1700 if data.get("kuvaus") else _MAX_TURN)]
            for text in (prompt, answer)
        )
        self._sessions[scope] = Session(
            session.style if style is None else style,
            (*session.exchanges, exchange)[-_MAX_EXCHANGES:],
            text_target or session.text_target,
            (*session.message_ids, message_ids)[-_MAX_EXCHANGES:],
            author_id, monotonic(),
        )
        if len(self._sessions) > _MAX_SESSIONS:
            del self._sessions[next(iter(self._sessions))]


_ANSWER_LABEL = re.compile(r"^(?:\*\*)?(?:tässä on vastaus|vastaus):(?:\*\*)?\s*", re.I)
_STYLE_PLACEHOLDER = re.compile(
    r"(?:^|\n)(?:[ \t]*\*{3,}[ \t]*\n\s*)?[ \t]*(?:\*\*)?tyyli:(?:\*\*)?\s*lyhyt sävykuvaus\.?\s*$",
    re.I,
)
_DIVIDER_LINE = re.compile(r"^[ \t]*\*{3,}[ \t]*$", re.MULTILINE)


def clean_chat_text(text: str) -> str:
    text = text.strip()
    while match := _ANSWER_LABEL.match(text):
        text = text[match.end():]
    # Keep whitespace and examples inside fenced code intact.
    if "```" in text or "~~~" in text:
        return text
    text = _STYLE_PLACEHOLDER.sub("", text).rstrip()
    sections = re.split(r"\n[ \t]*\n", _DIVIDER_LINE.sub("", text))
    paragraphs = [section.strip() for section in sections if section.strip()]
    if len(paragraphs) == 2 and len(paragraphs[0]) >= 40 and paragraphs[0] == paragraphs[1]:
        return paragraphs[0]
    return text


def split_style(answer: str) -> tuple[str, str | None]:
    answer = answer.strip()
    marker = next((match for match in _STYLE_MARKER.finditer(answer) if match.end() == len(answer)), None)
    style = _PERSON_REFERENCE.sub("@henkilö", marker[1]).strip()[:_MAX_STYLE] if marker else ""
    return clean_chat_text(_STYLE_MARKER.sub("", answer)), style or None
