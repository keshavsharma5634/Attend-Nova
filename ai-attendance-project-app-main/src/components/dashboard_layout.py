"""
Building blocks for the portal-style dashboards: sidebar navigation, the
greeting card, the ID-style card and the statistic tiles.
"""

import html

import streamlit as st

from src.components.header import header_dashboard
from src.components.profile_page import logout
from src.utils.time_utils import now_ist


def greeting():
    hour = now_ist().hour
    if hour < 12:
        return "Good Morning"
    if hour < 17:
        return "Good Afternoon"
    return "Good Evening"


def _go_to(state_key, page_id):
    """Button callback: runs before the page reruns, so no extra rerun is needed."""
    st.session_state[state_key] = page_id


def sidebar_nav(items, state_key, logout_role, default):
    """
    Draws the sidebar menu and returns the id of the selected page.
    items: list of (page_id, label, material_icon)
    """
    current = st.session_state.get(state_key, default)
    with st.sidebar:
        header_dashboard()
        st.markdown('<div class="sb-label">MENU</div>', unsafe_allow_html=True)
        with st.container(key="sidenav"):
            for page_id, label, icon in items:
                st.button(
                    label,
                    icon=icon,
                    key=f"nav_{state_key}_{page_id}",
                    type="primary" if page_id == current else "tertiary",
                    width="stretch",
                    on_click=_go_to,
                    args=(state_key, page_id),
                )
        with st.container(key="sidebottom"):
            st.markdown('<div class="sb-label">ACCOUNT</div>', unsafe_allow_html=True)
            with st.container(key="sidefoot"):
                if st.button("Logout", icon=":material/logout:", key=f"nav_logout_{state_key}", type="secondary", width="stretch"):
                    logout(logout_role)
    return current


def greeting_card(name, subtitle_parts):
    today = now_ist().strftime("%a, %d %b %Y")
    subtitle = '<span class="dot">•</span>'.join(html.escape(str(p)) for p in subtitle_parts if p)
    st.markdown(
        f"""<div class="dash-hero"><div>
<div class="dash-title">{greeting()}, <span>{html.escape(str(name).upper())}</span></div>
<div class="dash-sub">{subtitle}</div>
</div><div class="dash-date">{today}</div></div>""",
        unsafe_allow_html=True,
    )


def id_card(name, badge, rows, chip_text, metric_label, metric_value):
    """ID-style card. rows: list of (label, value)."""
    initials = "".join(word[0] for word in str(name).split()[:2]).upper() or "?"
    row_html = "".join(
        f'<div class="id-row"><span>{html.escape(str(label))}</span><span>{html.escape(str(value))}</span></div>'
        for label, value in rows
    )
    st.markdown(
        f"""<div class="id-card">
<div class="id-top"><span>ATTENDNOVA</span><span class="id-badge">{html.escape(str(badge))}</span></div>
<div class="id-main"><div class="id-avatar">{html.escape(initials)}</div><div class="id-name">{html.escape(str(name).upper())}</div></div>
<div class="id-rows">{row_html}</div>
<div class="id-foot"><span class="id-chip">{html.escape(str(chip_text))}</span>
<span class="id-metric"><small>{html.escape(str(metric_label))}</small><b>{html.escape(str(metric_value))}</b></span></div>
</div>""",
        unsafe_allow_html=True,
    )


def stat_tiles(tiles):
    """tiles: list of dicts with icon, label, value, hint (optional), color (optional)."""
    parts = ['<div class="stat-grid">']
    for tile in tiles:
        color = f' style="color:{tile["color"]}"' if tile.get("color") else ""
        hint = f'<div class="stat-hint">{html.escape(str(tile["hint"]))}</div>' if tile.get("hint") else ""
        parts.append(
            f'<div class="stat-tile"><div class="stat-ico">{tile["icon"]}</div>'
            f'<div class="stat-label">{html.escape(str(tile["label"]))}</div>'
            f'<div class="stat-value"{color}>{html.escape(str(tile["value"]))}</div>{hint}</div>'
        )
    parts.append("</div>")
    st.markdown("".join(parts), unsafe_allow_html=True)
