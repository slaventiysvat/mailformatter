import streamlit as st
from mailgen import parse_notes, render_email, Audience
from mailgen.tone import scan_tone, rewrite_rules_with_ask
from mailgen.analysis import analyze_text

# ── page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Comms Review",
    page_icon="",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ── global styles ─────────────────────────────────────────────────────────────
st.markdown("""
<style>
.block-container { padding-top: 1.2rem; padding-bottom: 1rem; }

.badge {
    display: inline-block;
    padding: 2px 10px;
    border-radius: 4px;
    font-size: 0.78rem;
    font-weight: 600;
    letter-spacing: .04em;
    text-transform: uppercase;
}
.badge-ok      { background:#d1fae5; color:#065f46; border:1px solid #6ee7b7; }
.badge-watch   { background:#fef3c7; color:#92400e; border:1px solid #fcd34d; }
.badge-risk    { background:#ffedd5; color:#9a3412; border:1px solid #fdba74; }
.badge-danger  { background:#fee2e2; color:#7f1d1d; border:1px solid #fca5a5; }

.sig-row {
    padding: 6px 10px;
    margin: 4px 0;
    border-left: 3px solid #cbd5e1;
    border-radius: 0 4px 4px 0;
    background: #f8fafc;
    font-size: 0.85rem;
}
.sig-row.sev3 { border-left-color: #ef4444; }
.sig-row.sev2 { border-left-color: #f97316; }
.sig-row.sev1 { border-left-color: #eab308; }

.axis-label {
    font-size: 0.78rem;
    color: #64748b;
    margin-bottom: 2px;
    font-weight: 500;
}
.axis-value {
    font-size: 0.88rem;
    font-weight: 600;
    color: #1e293b;
}

.section-sep {
    border: none;
    border-top: 1px solid #e2e8f0;
    margin: 12px 0;
}

.phrase-box {
    background: #eff6ff;
    border: 1px solid #bfdbfe;
    border-radius: 4px;
    padding: 7px 11px;
    font-size: 0.83rem;
    color: #1e40af;
    margin: 4px 0;
}
</style>
""", unsafe_allow_html=True)


# ── helpers ───────────────────────────────────────────────────────────────────
_LEVEL_CSS  = {"OK": "badge-ok", "WATCH": "badge-watch", "RISK": "badge-risk", "DANGER": "badge-danger"}
_LEVEL_ICON = {"OK": "✓", "WATCH": "⚑", "RISK": "▲", "DANGER": "✕"}

def level_badge(level: str) -> str:
    css  = _LEVEL_CSS.get(level, "badge-ok")
    icon = _LEVEL_ICON.get(level, "")
    return f'<span class="badge {css}">{icon} {level}</span>'

def axis_bar(label: str, value: int, color: str, reasons: list = None) -> str:
    pct  = min(value, 100)
    rest = 100 - pct
    bar  = f'<span style="display:inline-block;width:{pct}%;height:8px;background:{color};border-radius:3px 0 0 3px;vertical-align:middle;"></span>'
    bg   = f'<span style="display:inline-block;width:{rest}%;height:8px;background:#e2e8f0;border-radius:0 3px 3px 0;vertical-align:middle;"></span>'
    reasons_html = ""
    if reasons and value > 0:
        items = "".join(f'<span style="display:inline-block;margin-right:8px;white-space:nowrap;">{r}</span>' for r in reasons)
        reasons_html = f'<div style="font-size:0.72rem;color:#94a3b8;margin-top:1px;line-height:1.4;">{items}</div>'
    return (
        f'<div class="axis-label">{label} <span class="axis-value">{value}</span></div>'
        f'<div style="line-height:8px;margin-bottom:3px;">{bar}{bg}</div>'
        f'{reasons_html}<div style="margin-bottom:6px;"></div>'
    )

SEV_COLOR = {3: "#ef4444", 2: "#f97316", 1: "#eab308"}
SEV_LABEL = {3: "high",    2: "medium",  1: "low"}

def signal_html(s) -> str:
    color = SEV_COLOR.get(s.severity, "#94a3b8")
    label = SEV_LABEL.get(s.severity, "")
    return (
        f'<div class="sig-row sev{s.severity}">'
        f'<span style="font-weight:600;color:{color};">{s.name}</span>'
        f'<span style="color:#94a3b8;font-size:0.75rem;margin-left:6px;">({label})</span>'
        f'<span style="margin-left:8px;font-family:monospace;font-size:0.8rem;">{s.evidence}</span>'
        f'<br><span style="color:#64748b;">{s.fix}</span>'
        f'</div>'
    )


# ── session state ─────────────────────────────────────────────────────────────
for _k, _v in [("lang", "auto"), ("mode", "normal"), ("raw", "")]:
    if _k not in st.session_state:
        st.session_state[_k] = _v


# ── header ────────────────────────────────────────────────────────────────────
st.markdown("### Comms Review")

# ── settings bar ──────────────────────────────────────────────────────────────
s1, s2, s3 = st.columns([2, 2, 2])
with s1:
    audience = st.selectbox(
        "Recipient type",
        options=[a.value for a in Audience],
        index=1,
    )
with s2:
    recipient = st.text_input("Recipient", value="team")
with s3:
    sender = st.text_input("Sender", value="Sviat")

st.markdown('<hr class="section-sep">', unsafe_allow_html=True)

# ── main columns ──────────────────────────────────────────────────────────────
col1, col2 = st.columns([1, 1], gap="medium")

with col1:
    st.markdown("**Draft**")
    raw = st.text_area(
        label="draft_input",
        label_visibility="collapsed",
        value=st.session_state["raw"],
        height=480,
        placeholder=(
            "Paste your notes here.\n\n"
            "Markdown sections work:\n"
            "## Context\n## Steps\n## Proposed\n## Ask\n"
        ),
        key="raw_input",
    )
    st.session_state["raw"] = raw

    b1, b2, b3 = st.columns([2, 2, 2])
    with b1:
        if st.button("✦ Rewrite", use_container_width=True):
            st.session_state["raw"] = rewrite_rules_with_ask(raw)
            st.rerun()
    with b2:
        _report_pre = analyze_text(raw, audience=audience) if raw.strip() else None
        if st.button("+ Add Ask", use_container_width=True, disabled=(not raw.strip())):
            if _report_pre and not _report_pre.ask_detected and _report_pre.ask_suggestion:
                st.session_state["raw"] = raw.rstrip() + "\n\n" + _report_pre.ask_suggestion
            else:
                _rw = rewrite_rules_with_ask(raw)
                _rp = analyze_text(_rw, audience=audience)
                if not _rp.ask_detected and _rp.ask_suggestion:
                    _rw = _rw.rstrip() + "\n\n" + _rp.ask_suggestion
                st.session_state["raw"] = _rw
            st.rerun()
    with b3:
        if st.button("↺ Reset", use_container_width=True):
            st.session_state["raw"] = ""
            st.rerun()

with col2:
    st.markdown("**Generated email**")
    if raw.strip():
        _lang = st.session_state["lang"]
        _mode = st.session_state["mode"]
        parts = parse_notes(raw, lang=_lang)
        email_text = render_email(
            parts=parts,
            audience=Audience(audience),
            recipient=recipient.strip() or "team",
            sender=sender.strip() or "Sviat",
            mode=_mode,
        )

        st.text_area(
            label="email_output",
            label_visibility="collapsed",
            value=email_text,
            height=480,
        )

        dl1, dl2, dl3 = st.columns([2, 1, 1])
        with dl1:
            st.download_button(
                "⬇ Download .txt",
                data=email_text.encode("utf-8"),
                file_name="email.txt",
                mime="text/plain",
                use_container_width=True,
            )
        with dl2:
            st.selectbox(
                "Language",
                options=["auto", "en", "de", "uk"],
                index=["auto", "en", "de", "uk"].index(st.session_state["lang"]),
                key="lang",
                label_visibility="collapsed",
            )
        with dl3:
            st.selectbox(
                "Mode",
                options=["quick", "normal"],
                index=["quick", "normal"].index(st.session_state["mode"]),
                key="mode",
                label_visibility="collapsed",
            )
    else:
        st.markdown(
            '<div style="color:#94a3b8;font-size:0.88rem;margin-top:80px;text-align:center;">'
            'Paste your draft on the left to generate a formatted email.</div>',
            unsafe_allow_html=True,
        )

# ── metrics strip (full width, computed after textarea sets raw) ──────────────
report = analyze_text(raw, audience=audience) if raw.strip() else None

if raw.strip() and report:
    st.markdown('<hr class="section-sep">', unsafe_allow_html=True)
    ms1, ms2, ms3, ms4, ms5, ms6 = st.columns([0.7, 1.1, 1.1, 2.4, 2.4, 2.4])
    with ms1:
        st.metric("Score", report.score)
    with ms2:
        st.markdown(
            f'<div style="padding-top:4px"><div style="font-size:0.75rem;color:#9ca3af;margin-bottom:4px;">Level</div>'
            f'{level_badge(report.level)}</div>',
            unsafe_allow_html=True,
        )
    with ms3:
        if report.ask_detected:
            lbl = '<span style="font-size:0.78rem;color:#065f46;background:#d1fae5;padding:3px 8px;border-radius:4px;border:1px solid #6ee7b7;">✓ Ask</span>'
        else:
            lbl = '<span style="font-size:0.78rem;color:#92400e;background:#fef3c7;padding:3px 8px;border-radius:4px;border:1px solid #fcd34d;">⚑ Ask</span>'
        st.markdown(
            f'<div style="padding-top:4px"><div style="font-size:0.75rem;color:#9ca3af;margin-bottom:4px;">Ask</div>{lbl}</div>',
            unsafe_allow_html=True,
        )
    with ms4:
        st.markdown(axis_bar(" Aggression", report.axis_aggression, "#ef4444", report.axis_aggression_reasons), unsafe_allow_html=True)
    with ms5:
        st.markdown(axis_bar(" Escalation", report.axis_escalation, "#f97316", report.axis_escalation_reasons), unsafe_allow_html=True)
    with ms6:
        st.markdown(axis_bar(" Blame", report.axis_blame, "#8b5cf6", report.axis_blame_reasons), unsafe_allow_html=True)

# ── bottom panel: signals, suggestions, tone flags ───────────────────────────
if report:
    has_signals  = bool(report.signals)
    has_phrases  = bool(report.phrase_suggestions)
    has_ask_tip  = not report.ask_detected and bool(report.ask_suggestion)
    has_tone     = bool(scan_tone(raw))
    has_anything = has_signals or has_phrases or has_ask_tip or has_tone

    exp_label = "Signals & suggestions" if has_anything else "No issues"
    with st.expander(exp_label, expanded=(report.level not in ("OK",))):
        st.markdown(level_badge(report.level), unsafe_allow_html=True)
        if has_signals:
            sig_html = "".join(
                signal_html(s) for s in sorted(report.signals, key=lambda x: -x.severity)
            )
            st.markdown(sig_html, unsafe_allow_html=True)

        if has_phrases:
            for suggestion in report.phrase_suggestions:
                st.markdown(f'<div class="phrase-box"> {suggestion}</div>', unsafe_allow_html=True)

        if has_ask_tip:
            st.markdown(
                f'<div class="phrase-box" style="background:#fefce8;border-color:#fde68a;color:#78350f;">'
                f' {report.ask_suggestion}</div>',
                unsafe_allow_html=True,
            )

        if has_tone:
            issues = scan_tone(raw)
            st.markdown(
                '<div style="margin-top:10px;font-size:0.78rem;font-weight:600;color:#9a3412;'
                'text-transform:uppercase;letter-spacing:.05em;">Tone flags</div>',
                unsafe_allow_html=True,
            )
            for it in issues:
                st.markdown(
                    f'<div class="sig-row sev2"><span style="font-weight:600;">{it.kind}</span>'
                    f'<span style="font-family:monospace;margin-left:6px;">{it.snippet}</span>'
                    f'<br><span style="color:#64748b;">{it.suggestion}</span></div>',
                    unsafe_allow_html=True,
                )

        with st.expander("Parsed structure", expanded=False):
            if raw.strip():
                _p = parse_notes(raw, lang=st.session_state["lang"])
                st.json({
                    "subject":   _p.subject,
                    "summary":   (_p.summary or "")[:80],
                    "steps":     len(_p.steps),
                    "proposed":  len(_p.proposed),
                    "ask":       len(_p.ask),
                    "next_step": bool(_p.next_step),
                    "expected":  bool(_p.expected),
                    "actual":    bool(_p.actual),
                })
