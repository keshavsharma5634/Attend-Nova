import html

import streamlit as st


def _percent_color(value):
    if value is None:
        return "#94a3b8"
    if value >= 75:
        return "#16a34a"
    if value >= 60:
        return "#d97706"
    return "#dc2626"


def subject_card(name, code, section, stats=None, footer_callback=None, percent=None, percent_label="Attendance"):
    """
    Draws one subject card. The footer (action buttons) is drawn inside the card.

    percent:       int 0-100 for the progress bar, or None for "No classes yet".
    percent_label: text above the bar. Pass None to hide the bar completely.
    """
    safe_name = html.escape(str(name))
    safe_code = html.escape(str(code))
    safe_section = html.escape(str(section))
    card_key = "subjectcard_" + "".join(c if c.isalnum() else "_" for c in f"{code}_{name}")

    parts = [
        '<div class="sc-body">',
        '<div class="sc-head">',
        f'<div class="sc-title">{safe_name}</div>',
        '<div class="sc-meta">',
        f'<span class="sc-chip sc-code">{safe_code}</span>',
        f'<span class="sc-chip">Section {safe_section}</span>',
        "</div></div>",
    ]

    if percent_label is not None:
        color = _percent_color(percent)
        shown = "No classes yet" if percent is None else f"{percent}%"
        width = 0 if percent is None else max(0, min(100, percent))
        parts += [
            '<div class="sc-pct">',
            f'<div class="sc-pct-row"><span>{html.escape(str(percent_label))}</span><b style="color:{color}">{shown}</b></div>',
            f'<div class="sc-bar"><div style="width:{width}%;background:{color}"></div></div>',
            "</div>",
        ]

    if stats:
        parts.append('<div class="sc-stats">')
        for icon, label, value in stats:
            parts.append(f'<span class="sc-stat">{icon} <b>{html.escape(str(value))}</b> {html.escape(str(label))}</span>')
        parts.append("</div>")

    parts.append("</div>")

    with st.container(key=card_key):
        st.markdown("".join(parts), unsafe_allow_html=True)
        if footer_callback:
            footer_callback()
