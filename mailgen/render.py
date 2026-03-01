from typing import List
from .parser import MailParts
from .styles import Audience


def _bullets(items: List[str]) -> str:
    return "\n".join(f"- {x}" for x in items if x.strip())


def _numbered(items: List[str]) -> str:
    return "\n".join(f"{i+1}. {x}" for i, x in enumerate(items) if x.strip())


def render_email(parts: MailParts, audience: Audience, recipient: str, sender: str, mode: str = "normal") -> str:
    # Shared fields
    subj = parts.subject.strip()
    summary = parts.summary.strip()
    expected = (parts.expected or "").strip()
    actual = (parts.actual or "").strip()
    greeting = parts.greeting.strip() if parts.greeting else ""
    salutation = greeting if greeting else f"Dear {recipient},"

    # Normalize sections
    details = [d.strip() for d in parts.details if d.strip()]
    steps = [s.strip() for s in parts.steps if s.strip()]
    logs = [l.rstrip() for l in parts.logs if l.strip()]
    root = [r.strip() for r in parts.root_cause if r.strip()]
    proposed = [p.strip() for p in parts.proposed if p.strip()]
    ask = [a.strip() for a in parts.ask if a.strip()]
    next_step = parts.next_step.strip()
    if mode == "quick":
        # one-line ask if present
        ask = [a.strip() for a in parts.ask if a.strip()]
        tail = f"\n\nWhat I need from you:\n- {ask[0]}" if ask else ""
        return f"""Subject: {subj}
    
Hi {recipient},

{summary}{tail}

Regards,
{sender}
"""
    # Audience tuning knobs
    if audience == Audience.MANAGEMENT:
        # executive: bottom-line-up-front, no noise
        body = [f"Subject: {subj}\n", f"Hi {recipient},\n"]
        body.append("Issue:\n" + summary + "\n")

        if details and not expected and not actual:
            body.append("Context:\n" + _bullets(details) + "\n")

        impact_lines = []
        if actual:
            impact_lines.append(f"- Observed: {actual}")
        if expected:
            impact_lines.append(f"- Expected: {expected}")
        if impact_lines:
            body.append("Impact:\n" + "\n".join(impact_lines) + "\n")

        if proposed:
            body.append("Recommended action:\n" + _bullets(proposed) + "\n")
        elif next_step:
            body.append(f"Recommended action:\n- {next_step}\n")

        if ask:
            body.append("Decision needed:\n" + _bullets(ask) + "\n")

        if root:
            body.append("Root cause:\n" + _bullets(root) + "\n")

        body.append(f"Regards,\n{sender}\n")
        return "\n".join(body)

    if audience == Audience.LEAD:
        # short, decision-oriented
        body = [f"Subject: {subj}\n", f"Hi {recipient},\n"]
        body.append("Summary:\n" + summary + "\n")

        impact = []
        if expected:
            impact.append(f"- Expected: {expected}")
        if actual:
            impact.append(f"- Actual: {actual}")
        if impact:
            body.append("Impact / behavior:\n" + "\n".join(impact) + "\n")

        # include details when no structured impact/steps (unstructured input)
        if details and not expected and not actual and not steps:
            body.append("Details:\n" + _bullets(details) + "\n")

        if proposed:
            body.append("Proposed solution:\n" + _bullets(proposed) + "\n")

        if ask:
            body.append("Decision / input needed:\n" + _bullets(ask) + "\n")
        else:
            body.append("Decision / input needed:\n- OK to proceed with the fix?\n")

        if next_step:
            body.append("Next step:\n" + next_step + "\n")

        body.append(f"Regards,\n{sender}\n")
        return "\n".join(body)

    if audience == Audience.CROSS_TEAM:
        # formal + interface-oriented
        body = [f"Subject: {subj}\n", f"Hi {recipient},\n"]
        body.append("Summary:\n" + summary + "\n")

        if details and not expected and not actual:
            body.append("Details:\n" + _bullets(details) + "\n")

        impact_lines = []
        if actual:
            impact_lines.append(f"- Observed: {actual}")
        if expected:
            impact_lines.append(f"- Expected: {expected}")
        if impact_lines:
            body.append("Behavior:\n" + "\n".join(impact_lines) + "\n")

        if steps:
            body.append("Reproduction steps:\n" + _numbered(steps) + "\n")

        if root:
            body.append("Root cause:\n" + _bullets(root) + "\n")

        if proposed:
            body.append("Proposed solution:\n" + _bullets(proposed) + "\n")

        if ask:
            body.append("Request:\n" + _bullets(ask) + "\n")
        else:
            body.append("Request:\n- Please confirm whether this affects your component and any constraints on your side.\n")

        body.append(f"Regards,\n{sender}\n")
        return "\n".join(body)

    if audience == Audience.EXTERNAL_FORMAL:
        # Classic formal letter — no corporate headers, natural prose
        body = [f"Subject: {subj}\n", f"{salutation}\n"]

        # Opening paragraph: summary as prose
        if summary:
            body.append(summary + "\n")

        # Body paragraphs from details
        if details:
            body.append("\n".join(details) + "\n")
        elif expected or actual:
            para = []
            if actual:
                para.append(actual)
            if expected:
                para.append(expected)
            body.append(" ".join(para) + "\n")

        if proposed:
            body.append("\n".join(proposed) + "\n")

        if ask:
            body.append("\n".join(ask) + "\n")

        body.append(f"Yours sincerely,\n{sender}\n")
        return "\n".join(body)

    if audience == Audience.JUNIOR:
        # supportive + explanatory
        body = [f"Subject: {subj}\n", f"Hi {recipient},\n"]
        body.append("Summary:\n" + summary + "\n")

        if expected or actual:
            ea = []
            if expected:
                ea.append(f"- Expected: {expected}")
            if actual:
                ea.append(f"- Actual: {actual}")
            body.append("Expected vs actual:\n" + "\n".join(ea) + "\n")

        if root:
            body.append("Why this happens (high level):\n" + _bullets(root) + "\n")
        elif details:
            # keep short
            body.append("Context:\n" + _bullets(details[:6]) + ("\n" if len(details) <= 6 else "\n- (more in notes)\n"))

        if steps:
            body.append("How to reproduce:\n" + _numbered(steps) + "\n")

        if proposed:
            body.append("What we can do:\n" + _bullets(proposed) + "\n")

        body.append("If something is unclear — ping me and I’ll clarify.\n")
        body.append(f"Regards,\n{sender}\n")
        return "\n".join(body)

    # PEER default: full technical, but readable
    body = [f"Subject: {subj}\n", f"Hi {recipient},\n"]
    body.append("Summary:\n" + summary + "\n")

    det = []
    if expected:
        det.append(f"- Expected: {expected}")
    if actual:
        det.append(f"- Actual: {actual}")
    det.extend([f"- {d}" for d in details[:12]])  # limit to keep it readable
    if det:
        body.append("Details:\n" + "\n".join(det) + ("\n" if len(details) <= 12 else "\n- (more in notes)\n"))

    if steps:
        body.append("Reproduction steps:\n" + _numbered(steps) + "\n")

    if logs:
        # keep logs compact; user can paste code fences in notes if needed
        body.append("Logs / evidence:\n" + "\n".join(logs[:30]) + ("\n" if len(logs) <= 30 else "\n...(truncated)\n"))

    if root:
        body.append("Root cause (if known):\n" + _bullets(root) + "\n")

    if proposed:
        body.append("Proposed solution:\n" + _bullets(proposed) + "\n")

    if ask:
        body.append("Questions / needs:\n" + _bullets(ask) + "\n")

    if next_step:
        body.append("Next step:\n" + next_step + "\n")

    body.append(f"Regards,\n{sender}\n")
    return "\n".join(body)