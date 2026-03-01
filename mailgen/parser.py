import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Literal


Lang = Literal["en", "de", "uk", "auto"]


@dataclass
class MailParts:
    subject: str = ""
    greeting: str = ""         # extracted salutation line (Dear X, / Hi X,)
    summary: str = ""
    details: List[str] = field(default_factory=list)
    expected: Optional[str] = None
    actual: Optional[str] = None
    steps: List[str] = field(default_factory=list)
    logs: List[str] = field(default_factory=list)
    root_cause: List[str] = field(default_factory=list)
    proposed: List[str] = field(default_factory=list)
    ask: List[str] = field(default_factory=list)
    next_step: str = ""


# ==============================
# SECTION ALIASES
# ==============================

SECTION_ALIASES_EN = {
    "subject": ["subject", "topic", "title"],
    "summary": ["summary", "tl;dr", "tldr"],
    "details": ["details", "context", "background", "description"],
    "expected": ["expected", "expected behavior", "should be"],
    "actual": ["actual", "observed", "actual behavior"],
    "steps": ["steps", "repro", "reproduction", "how to reproduce"],
    "logs": ["logs", "log", "stacktrace", "trace", "output", "evidence"],
    "root_cause": ["root cause", "cause", "rca", "analysis"],
    "proposed": ["proposed", "solution", "fix", "proposal", "mitigation"],
    "ask": ["ask", "question", "need", "blocking", "request"],
    "next_step": ["next", "next step", "action", "todo", "plan"],
}

SECTION_ALIASES_DE = {
    "subject": ["betreff", "thema", "titel"],
    "summary": ["zusammenfassung", "kurzfassung", "kurz"],
    "details": ["details", "kontext", "hintergrund", "beschreibung"],
    "expected": ["erwartet", "erwartetes verhalten", "sollte sein", "soll"],
    "actual": ["tatsächlich", "beobachtet", "aktuelles verhalten"],
    "steps": ["schritte", "repro", "reproduktion"],
    "logs": ["logs", "log", "protokoll", "stacktrace", "ausgabe"],
    "root_cause": ["ursache", "grundursache", "analyse", "rca"],
    "proposed": ["vorschlag", "lösung", "maßnahme", "workaround"],
    "ask": ["frage", "bitte", "anfrage", "blockiert"],
    "next_step": ["nächster schritt", "weiter", "aktion", "plan"],
}

SECTION_ALIASES_UK = {
    "subject": ["тема", "заголовок"],
    "summary": ["резюме", "коротко", "підсумок", "короткий опис"],
    "details": ["деталі", "контекст", "опис", "передумови"],
    "expected": ["очікувано", "очікувана поведінка", "мало бути"],
    "actual": ["фактично", "спостерігається", "є", "поточна поведінка"],
    "steps": ["кроки", "відтворення", "як відтворити"],
    "logs": ["логи", "журнал", "вивід", "стек"],
    "root_cause": ["причина", "корінь проблеми", "аналіз", "першопричина"],
    "proposed": ["пропозиція", "рішення", "виправлення", "варіант"],
    "ask": ["питання", "прохання", "потрібно", "блокує"],
    "next_step": ["наступний крок", "далі", "план", "що робимо"],
}


LANG_ALIASES = {
    "en": SECTION_ALIASES_EN,
    "de": SECTION_ALIASES_DE,
    "uk": SECTION_ALIASES_UK,
}


# ==============================
# UTILITIES
# ==============================

def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


def _match_alias(title_norm: str, aliases: Dict[str, List[str]]) -> Optional[str]:
    for key, als in aliases.items():
        for a in als:
            if title_norm == _norm(a):
                return key
    return None


def _detect_language(raw: str) -> str:
    """
    Auto-detect language based on number of matched headings.
    """
    scores = {"en": 0, "de": 0, "uk": 0}
    lines = raw.split("\n")

    for line in lines:
        norm = _norm(line.strip(": -#*"))
        for lang, aliases in LANG_ALIASES.items():
            for key, als in aliases.items():
                for a in als:
                    if norm == _norm(a):
                        scores[lang] += 1

    # Pick language with highest score
    best_lang = max(scores, key=scores.get)
    return best_lang if scores[best_lang] > 0 else "en"


def _is_heading(line: str, aliases: Dict[str, List[str]]) -> Optional[str]:
    raw = line.strip()
    if not raw:
        return None

    # Markdown heading
    md = re.match(r"^\s{0,3}#{1,6}\s+(.*)$", raw)
    if md:
        title = _norm(md.group(1).strip(": -"))
        return _match_alias(title, aliases)

    # Bold heading
    bold = re.match(r"^\s*\*\*(.+?)\*\*\s*[:\-]?\s*$", raw)
    if bold:
        title = _norm(bold.group(1).strip(": -"))
        return _match_alias(title, aliases)

    # Plain heading
    plain = re.match(r"^\s*([A-Za-zÀ-ÿА-Яа-яІіЇїЄє0-9\s\/]+)\s*[:\-]\s*$", raw)
    if plain:
        title = _norm(plain.group(1).strip(": -"))
        return _match_alias(title, aliases)

    return None


def _split_sentences(text: str) -> List[str]:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


# ==============================
# MAIN PARSER
# ==============================

_GREETING_RE = re.compile(
    r"^(Dear|Hi|Hello|Good\s+\w+)\b[^\n]{0,80}[,.]?\s*$",
    re.IGNORECASE,
)


def parse_notes(raw: str, lang: Lang = "auto") -> MailParts:
    if lang == "auto":
        lang = _detect_language(raw)

    aliases = LANG_ALIASES.get(lang, SECTION_ALIASES_EN)

    # Extract greeting line (Dear X, / Hi X,) before splitting into sections
    raw_stripped = raw.replace("\r\n", "\n").replace("\r", "\n")
    parts_pre = MailParts()
    pre_lines = raw_stripped.split("\n")
    for i, line in enumerate(pre_lines):
        if line.strip() and _GREETING_RE.match(line.strip()):
            parts_pre.greeting = line.strip()
            pre_lines[i] = ""  # blank out so parser doesn't see it
            break
    raw_stripped = "\n".join(pre_lines)

    lines = raw_stripped.split("\n")

    parts = parts_pre  # already has greeting extracted
    current = "details"
    buffer: List[str] = []

    def flush(buf: List[str], section: str):
        text = "\n".join([l.rstrip() for l in buf]).strip()
        if not text:
            return

        if section in ("subject", "summary", "expected", "actual", "next_step"):
            setattr(parts, section, text)
            return

        items: List[str] = []
        for l in text.split("\n"):
            m = re.match(r"^\s*[-*•]\s+(.*)$", l)
            if m:
                items.append(m.group(1).strip())
            else:
                if l.strip():
                    items.append(l.strip())

        getattr(parts, section).extend([i for i in items if i])

    for line in lines:
        h = _is_heading(line, aliases)
        if h:
            flush(buffer, current)
            buffer = []
            current = h
            continue
        buffer.append(line)

    flush(buffer, current)

    # Smart fallback: must run first, before subject/summary fallbacks
    if not any([
        parts.expected,
        parts.actual,
        parts.steps,
        parts.logs,
        parts.root_cause,
        parts.proposed,
        parts.ask,
        parts.next_step
        ]):
        # No structured sections detected — treat first line as summary
        raw_lines = [l.strip() for l in raw.split("\n") if l.strip()]
        if len(raw_lines) > 1:
            parts.summary = raw_lines[0]
            parts.details = raw_lines[1:]
        else:
            parts.summary = raw.strip()
            parts.details = []

    # fallback summary (from details sentences)
    if not parts.summary:
        flat = " ".join(parts.details)
        sents = _split_sentences(flat)
        parts.summary = " ".join(sents[:2]) if sents else ""

    # fallback subject (derived from final summary)
    if not parts.subject:
        words = re.findall(r"[A-Za-zÀ-ÿА-Яа-яІіЇїЄє0-9_]+", parts.summary)
        parts.subject = " ".join(words[:10]) if words else "Technical update"

    return parts