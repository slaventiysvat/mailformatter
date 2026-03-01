import re
from dataclasses import dataclass
from typing import List, Tuple
from .analysis import detect_ask, suggest_ask

@dataclass
class ToneIssue:
    kind: str
    snippet: str
    suggestion: str


# Simple phrase-level rewrites (expand over time)
REWRITES: List[Tuple[str, str]] = [
    (r"\bi'm not sure what you need( exactly)?\b", "Could you clarify the exact requirement?"),
    (r"\bobviously\b", ""),
    (r"\bclearly\b", ""),
    (r"\bas i said\b", "As mentioned earlier"),
    (r"\bwhatever\b", ""),
    (r"\bthis is useless\b", "This is currently used for the following cases"),
    (r"\bread the code\b", "Please refer to the implementation details in the code"),
    (r"\byou should know\b", "Just to align on the context"),
]

# Detectors that should NOT auto-rewrite (only warn)
WARN_PATTERNS = [
    (r"\b(useless|stupid|nonsense)\b", "Contains dismissive wording. Consider neutral phrasing."),
    (r"\bwtf\b", "Contains profanity/abbreviation. Consider removing."),
]


def scan_tone(text: str) -> List[ToneIssue]:
    issues: List[ToneIssue] = []
    low = text.lower()

    for pat, msg in WARN_PATTERNS:
        if re.search(pat, low, flags=re.IGNORECASE):
            m = re.search(pat, text, flags=re.IGNORECASE)
            snippet = m.group(0) if m else ""
            issues.append(ToneIssue(kind="warning", snippet=snippet, suggestion=msg))

    # defensive smell: "I'm not sure" / "you didn't" / "as I said"
    if re.search(r"\bi'm not sure\b", low):
        issues.append(ToneIssue(
            kind="defensive",
            snippet="I'm not sure",
            suggestion="Prefer: 'Could you clarify…' or 'Please confirm…'"
        ))

    # long unstructured text
    if len(text) > 800 and "##" not in text and "\n- " not in text:
        issues.append(ToneIssue(
            kind="structure",
            snippet=f"{len(text)} chars",
            suggestion="Long unstructured message. Switch to Quick mode or add headings (Summary/Details/Ask)."
        ))

    return issues

def rewrite_rules_with_ask(text: str) -> str:
    out = rewrite_rules(text)
    if not detect_ask(out):
        sugg = suggest_ask(out)
        if sugg:
            out = out.strip() + "\n\n" + sugg
    return out

def rewrite_rules(text: str) -> str:
    out = text
    for pat, repl in REWRITES:
        out = re.sub(pat, repl, out, flags=re.IGNORECASE)

    # Cleanup repeated spaces caused by deletions
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = re.sub(r"\n{3,}", "\n\n", out).strip()
    return out