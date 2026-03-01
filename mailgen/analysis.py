import re
from dataclasses import dataclass, field
from typing import List, Optional, Tuple


@dataclass
class Signal:
    name: str
    severity: int  # 0..3
    evidence: str
    why: str
    fix: str


@dataclass
class AnalysisReport:
    score: int            # 0..100  — max of the three axes after audience multiplier
    level: str            # OK / WATCH / RISK / DANGER
    signals: List[Signal]
    ask_detected: bool
    ask_suggestion: Optional[str]
    phrase_suggestions: List[str] = None
    # ── three independent risk axes (0..100 each, before audience multiplier) ──
    axis_aggression: int = 0   # dismissive, defensive, profanity, imperatives, intensity
    axis_escalation: int = 0   # escalation phrases, missing ask
    axis_blame: int      = 0   # direct blame + structural blame (attribution)
    axis_aggression_reasons: List[str] = field(default_factory=list)
    axis_escalation_reasons: List[str] = field(default_factory=list)
    axis_blame_reasons: List[str]      = field(default_factory=list)

    def __post_init__(self):
        if self.phrase_suggestions is None:
            self.phrase_suggestions = []


# --- Heuristics dictionaries (editable) ---
DISMISSIVE = ["useless", "nonsense", "stupid", "whatever"]
DEFENSIVE = ["i'm not sure", "as i said", "obviously", "clearly"]
BLAME = ["you didn't", "you did not", "your fault", "because you"]
HARD_IMPERATIVES = ["do it", "just", "simply", "read the code", "you should know"]
POSITIVE = [
    "please",
    "could you",
    "i would like",
    "let's",
    "confirm",
]
PROFANITY = ["fuck", "f*ck", "wtf", "shit"]  # basic detector; keep small

ESCALATION = [
    "at risk",
    "blocking",
    "wasting time",
    "out of hand",
    "not sustainable",
    "a mess",
    "chaotic",
    "nobody seems",
    "not how we should",
    "impossible to estimate",
    "blocking development",
    # delivery / deadline pressure (common in structured I-group emails)
    "delivery risk",
    "confirmation required",
    "confirmation is required",
    "introduced regression",
    "introduces regression",
    "integration risk",
    "delivery date uncertain",
    "by eod",
    "friday eod",
    "thursday eod",
    "cut corners",
    "blocking implementation",
]

# Hard ultimatum phrases — per-phrase weights added directly to axis_esc
# (multiple phrases in one email accumulate, e.g. "not acceptable" + "needs to stop" = +40)
ESCALATION_ULTIMATUM: dict = {
    "not acceptable":            20,
    "needs to stop":             20,
    "i will not be responsible": 25,
    "i cannot commit":           25,
    "delivery will slip":        18,
    "unrealistic":               18,
    "please escalate":           12,
}

# Cold frustration / built-up anger without explicit profanity
COLD_AGGRESSION = [
    "frustrating",
    "makes no sense",
    "counterproductive",
    "not productive",
    "going nowhere",
    "seems pointless",
]

# Attribution / structural blame — axis 3
BLAME_STRUCTURAL = [
    "nobody seems",
    "nobody is reviewing",
    "nobody responded",
    "not how we should operate",
    "should have been communicated",
    "you should have",
    "they should have",
    "no one seems",
    "nobody cares",
    "seems to care",
    "adding new scope is counterproductive",
    "i will not be responsible",
    "not my fault",
]

# Maps a regex pattern to a ready-to-use neutral rewrite suggestion
PHRASE_REWRITES = [
    (
        r'calling (my|this|the) (flag|feature|solution|change|impl)[^.\n]*["\u201c]?useless["\u201d]?',
        'The implementation may not align with the current requirement. Please clarify the expected behavior.',
    ),
    (
        r"this is (getting )?out of hand",
        "The current pace / scope is creating delivery risk. I\'d like to align on priorities.",
    ),
    (
        r"wasting (hours|time|days)",
        "The overhead is significant. Could we align on a more efficient workflow?",
    ),
    (
        r"(blocking|blocked) (delivery|progress|me|us)",
        "This is currently blocking progress. Please confirm the next step / owner.",
    ),
    (
        r"scope keeps expanding",
        "The scope has grown beyond the original agreement. Please confirm which items are in scope for the current milestone.",
    ),
]


def _count_any(text: str, phrases: List[str]) -> List[str]:
    low = text.lower()
    hits = []
    for p in phrases:
        if p in low:
            hits.append(p)
    return hits


_ATTR_RE = re.compile(
    r"(marked as|described as|called|labeled as|tagged as|flagged as|regarded as|noted as)"
    r"\s+[\"\u201c]?\w+[\"\u201d]?",
    re.IGNORECASE,
)


def _attributed_only(text: str, word: str) -> bool:
    """Return True if every occurrence of *word* in *text* appears right after
    an attribution verb ('marked as', 'called', etc.) — i.e. it is a quoted
    label rather than a first-person dismissal."""
    low = text.lower()
    if word not in low:
        return False
    # Find all positions of word
    positions = [m.start() for m in re.finditer(re.escape(word), low)]
    attr_spans = [(m.start(), m.end()) for m in _ATTR_RE.finditer(low)]
    for pos in positions:
        covered = any(start <= pos <= end for start, end in attr_spans)
        if not covered:
            return False  # standalone usage found
    return True


def detect_ask(text: str) -> bool:
    """
    Detects whether message contains a clear request/question/action.
    """
    low = text.lower()
    if "?" in text:
        return True
    ask_verbs = ["please", "could you", "can you", "need", "i need", "i'd like", "request", "confirm", "approve"]
    return any(v in low for v in ask_verbs)


def suggest_ask(text: str) -> Optional[str]:
    """
    Very simple extraction: finds first question line or turns a vague line into a request.
    """
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    # If there is a question line, use it
    for l in lines:
        if "?" in l and len(l) <= 160:
            return "What I need from you: " + l

    # If there is "not sure" line, turn into clarification ask
    low = text.lower()
    if "not sure" in low or "unclear" in low or "don't understand" in low:
        return "What I need from you: Please clarify the exact requirement / expected behavior."

    # If mentions decision/merge/review, suggest
    if any(k in low for k in ["merge", "review", "approve", "gerrit", "branch"]):
        return "What I need from you: Please confirm the preferred workflow (Gerrit review vs integration branch) and who owns the decision."

    # If mentions deadline/scope
    if any(k in low for k in ["deadline", "april", "scope", "unit price", "64-bit", "64 bit", "64bit"]):
        return "What I need from you: Please confirm scope/priorities and whether we freeze additional changes until April."

    return "What I need from you: Please confirm the next step / owner / deadline."


# Score multipliers per audience sensitivity
AUDIENCE_MULTIPLIER = {
    "junior": 0.85,
    "peer": 0.90,
    "lead": 1.20,
    "management": 1.40,
    "cross_team": 1.30,
    "external_formal": 1.10,
}


def analyze_text(text: str, audience: str = "peer") -> AnalysisReport:
    signals: List[Signal] = []
    low = text.lower()

    # ── signal detection (unchanged) ─────────────────────────────────────────

    # Signal: profanity
    prof_hits = _count_any(text, PROFANITY)
    if prof_hits:
        signals.append(Signal(
            name="profanity",
            severity=3,
            evidence=", ".join(prof_hits),
            why="Profanity increases conflict probability and escalations.",
            fix="Remove profanity and rewrite as a neutral request."
        ))

    # Signal: dismissive wording (skip words that appear only in attributed/quoted context)
    dis_hits = [w for w in _count_any(text, DISMISSIVE) if not _attributed_only(text, w)]
    if dis_hits:
        signals.append(Signal(
            name="dismissive",
            severity=3,
            evidence=", ".join(dis_hits),
            why="Dismissive terms sound contemptuous and trigger defensive reactions.",
            fix="Replace with factual wording: 'does not meet requirement X' / 'not needed given Y'."
        ))

    # Signal: defensive phrases
    def_hits = _count_any(text, DEFENSIVE)
    if def_hits:
        signals.append(Signal(
            name="defensive",
            severity=2,
            evidence=", ".join(def_hits),
            why="Defensive phrasing shifts focus from problem → interpersonal tension.",
            fix="Convert to clarification/constraint language: 'To proceed, I need…' / 'Please clarify…'."
        ))

    # Signal: direct blame
    blame_hits = _count_any(text, BLAME)
    if blame_hits:
        signals.append(Signal(
            name="blame",
            severity=3,
            evidence=", ".join(blame_hits),
            why="Blame statements escalate conflicts and reduce collaboration.",
            fix="Use neutral causality: 'The issue occurs when…' instead of 'you did…'."
        ))

    # Signal: structural blame (attribution without direct accusation)
    struct_hits = _count_any(text, BLAME_STRUCTURAL)
    if struct_hits:
        signals.append(Signal(
            name="blame_structural",
            severity=3,
            evidence=", ".join(struct_hits),
            why="Structural blame attributes fault indirectly — still triggers defensive reactions.",
            fix="Describe the gap factually: 'Ownership is currently undefined' instead of 'Nobody seems to care'."
        ))

    # Signal: hard imperatives
    imp_hits = _count_any(text, HARD_IMPERATIVES)
    if imp_hits:
        signals.append(Signal(
            name="imperatives",
            severity=2,
            evidence=", ".join(imp_hits),
            why="Hard imperatives can read as disrespectful, especially cross-team.",
            fix="Use polite requests: 'Please refer to…' / 'Could you check…'."
        ))

    # Signal: escalation language
    esc_hits = _count_any(text, ESCALATION)
    if esc_hits:
        signals.append(Signal(
            name="escalation_language",
            severity=2,
            evidence=", ".join(esc_hits),
            why="Escalation phrases signal delivery threat or frustration — can trigger management alarm.",
            fix="Keep the fact ('April deadline is at risk') but remove emotional framing. Add a concrete ask."
        ))

    # Signal: hard ultimatum / non-negotiable statements
    # Weights accumulate per phrase (see ESCALATION_ULTIMATUM dict)
    ult_matched = {p: w for p, w in ESCALATION_ULTIMATUM.items() if p in low}
    if ult_matched:
        signals.append(Signal(
            name="escalation_ultimatum",
            severity=3,  # severity shown in UI; actual axis weight = sum of phrase weights
            evidence=", ".join(ult_matched),
            why="Ultimatum statements ('not acceptable', 'I will not be responsible') signal a breakdown. "
                 "Recipients escalate or become defensive.",
            fix="Replace with boundary + ask: 'This puts the deadline at risk. Please confirm the decision owner.'"
        ))

    # Signal: cold frustration lexicon — accumulated low-level anger
    cold_hits = _count_any(text, COLD_AGGRESSION)
    if cold_hits:
        signals.append(Signal(
            name="cold_aggression",
            severity=1,
            evidence=", ".join(cold_hits),
            why="Words like 'frustrating' or 'makes no sense' signal built-up tension without explicit anger.",
            fix="State the concrete problem instead of the emotional reaction."
        ))

    # Signal: long unstructured
    length = len(text)
    unstructured = (length > 900 and "##" not in text and "\n- " not in text and "\n1." not in text)
    if unstructured:
        signals.append(Signal(
            name="unstructured_long",
            severity=2,
            evidence=f"{length} chars",
            why="Long unstructured messages increase cognitive load and irritation.",
            fix="Switch to Quick mode or add headings (Summary/Details/Ask)."
        ))

    # Signal: emotional intensity
    excls = text.count("!")
    caps_words = re.findall(r"\b[A-Z]{4,}\b", text)
    if excls >= 3 or len(caps_words) >= 3:
        signals.append(Signal(
            name="intensity",
            severity=2,
            evidence=f"! x{excls}, CAPS={len(caps_words)}",
            why="High-intensity markers look angry or impatient.",
            fix="Remove extra exclamation marks and avoid ALL CAPS."
        ))

    # Ask detection
    ask_ok   = detect_ask(text)
    ask_sugg = None if ask_ok else suggest_ask(text)

    # ── three-axis scoring ────────────────────────────────────────────────────
    # Each axis accumulates independently; score = max of all three.
    _W = {1: 6, 2: 12, 3: 20}  # severity → points (proportional; ultimatum weights added directly)

    def _axis(names: List[str]) -> int:
        total = 0
        for s in signals:
            if s.name in names:
                total += _W.get(s.severity, 0)
        return total

    # Axis 1 — Emotional aggression (dismissive tone, profanity, intensity, cold frustration)
    _AGG_NAMES = ["profanity", "dismissive", "defensive", "imperatives", "intensity", "cold_aggression"]
    axis_agg = _axis(_AGG_NAMES)
    agg_reasons = [f"{s.name}: {s.evidence}" for s in signals if s.name in _AGG_NAMES]

    # Axis 2 — Escalation / delivery threat
    # Regular ESCALATION phrases accumulate at 8 pts each (sev-2 split).
    # Ultimatum phrases add their per-phrase weights directly (heavier, 12–25 each).
    _ESC_PER_PHRASE = 8
    axis_esc = (
        len(esc_hits) * _ESC_PER_PHRASE
        + sum(ult_matched.values())
        + (_W.get(2, 0) if any(s.name == "unstructured_long" for s in signals) else 0)
    )
    esc_reasons: List[str] = []
    if esc_hits:
        esc_reasons.append(f"escalation phrases: {', '.join(esc_hits)}")
    if ult_matched:
        esc_reasons.append(f"ultimatum: {', '.join(ult_matched.keys())}")
    if any(s.name == "unstructured_long" for s in signals):
        esc_reasons.append("unstructured long text")

    # Axis 3 — Structural blame / attribution
    _BLM_NAMES = ["blame", "blame_structural"]
    axis_blm = _axis(_BLM_NAMES)
    blm_reasons = [f"{s.name}: {s.evidence}" for s in signals if s.name in _BLM_NAMES]

    # Ask bonus: reduces emotional/blame read — does NOT reduce escalation axis.
    # Delivery risk is factual; a polite framing doesn't remove the pressure signal.
    # Guard: only applies when there is actual risk (avoids subtracting from 0).
    if ask_ok and max(axis_agg, axis_esc, axis_blm) > 0:
        axis_agg = max(0, axis_agg - 3)
        axis_blm = max(0, axis_blm - 3)
        # axis_esc intentionally unchanged

    # POSITIVE discount: applies to aggression/blame only.
    # Escalation axis is a factual delivery-risk signal — politeness doesn't negate it.
    positive_hits = sum(1 for w in POSITIVE if w in low)
    positive_discount = min(10, positive_hits * 3)

    axis_agg = max(0, min(100, axis_agg - positive_discount))
    axis_blm = max(0, min(100, axis_blm - positive_discount))
    axis_esc = min(100, axis_esc)  # clamped, no discount

    # Composite = max of three axes, then audience multiplier
    raw_score = max(axis_agg, axis_esc, axis_blm)
    multiplier = AUDIENCE_MULTIPLIER.get(audience.lower(), 1.0)
    score = min(100, int(raw_score * multiplier))

    if score <= 13:
        level = "OK"
    elif score <= 29:
        level = "WATCH"
    elif score <= 49:
        level = "RISK"
    else:
        level = "DANGER"

    # Phrase-level rewrite suggestions
    phrase_suggestions = []
    for pattern, suggestion in PHRASE_REWRITES:
        if re.search(pattern, low, flags=re.IGNORECASE):
            phrase_suggestions.append(suggestion)

    return AnalysisReport(
        score=score,
        level=level,
        signals=signals,
        ask_detected=ask_ok,
        ask_suggestion=ask_sugg,
        phrase_suggestions=phrase_suggestions,
        axis_aggression=min(100, int(axis_agg * multiplier)),
        axis_escalation=min(100, int(axis_esc * multiplier)),
        axis_blame=min(100,      int(axis_blm * multiplier)),
        axis_aggression_reasons=agg_reasons,
        axis_escalation_reasons=esc_reasons,
        axis_blame_reasons=blm_reasons,
    )