"""
One shared look for every screen: translucent "glass" cards that float over a
soft aurora background, a teal-cyan accent, and a phone layout.

Colours live in the :root block below, so changing the whole palette means
editing those variables only.

Call apply_theme() once at the top of each screen, AFTER style_base_layout().
Rules are scoped to "html body" (not ".stApp") on purpose: popovers and
dialogs are drawn outside .stApp, and they need the same styling.
"""

import streamlit as st


THEMES = {
    # Light glass, teal accent
    "aurora": {
        "backdrop": "radial-gradient(620px 460px at 6% 4%, rgba(45,212,191,.42), transparent 62%), radial-gradient(640px 480px at 96% 6%, rgba(167,139,250,.38), transparent 62%), radial-gradient(700px 520px at 88% 96%, rgba(251,191,36,.26), transparent 62%), radial-gradient(640px 480px at 0% 94%, rgba(56,189,248,.30), transparent 62%), #eef3fa",
        "ink": "#0b1b2b", "ink-2": "#1f3347", "muted": "#51647a",
        "accent-1": "#0f766e", "accent-2": "#0d9488", "accent-3": "#0891b2",
        "accent-text": "#0f766e", "accent-soft": "rgba(13,148,136,.14)", "accent-glow": "rgba(13,148,136,.45)",
        "glass": "rgba(255,255,255,.50)", "glass-strong": "rgba(255,255,255,.80)", "edge": "rgba(255,255,255,.80)",
        "chip": "rgba(255,255,255,.65)", "chip-hover": "rgba(255,255,255,.92)", "input": "rgba(255,255,255,.62)",
        "glow": "rgba(255,255,255,.95)", "shadow-color": "rgba(11,27,43,.30)", "rule": "rgba(11,27,43,.10)", "track": "rgba(11,27,43,.09)",
        "good": "#059669", "warn": "#d97706", "bad": "#dc2626",
        "cal-cell": "rgba(255,255,255,.75)", "cal-text": "#1e293b", "cal-edge": "rgba(11,27,43,.10)",
        "cal-off": "rgba(255,255,255,.35)", "cal-off-text": "#94a3b8", "cal-today": "#0b1b2b", "cal-today-text": "#ffffff",
    },
    # Light glass, violet accent on a warm backdrop
    "sunset": {
        "backdrop": "radial-gradient(640px 480px at 4% 6%, rgba(253,186,116,.50), transparent 62%), radial-gradient(640px 480px at 96% 4%, rgba(196,181,253,.50), transparent 62%), radial-gradient(700px 520px at 90% 96%, rgba(251,207,232,.40), transparent 62%), radial-gradient(640px 480px at 0% 96%, rgba(165,180,252,.34), transparent 62%), #fbf5f1",
        "ink": "#241437", "ink-2": "#3a2754", "muted": "#6b5a82",
        "accent-1": "#5b21b6", "accent-2": "#7c3aed", "accent-3": "#9333ea",
        "accent-text": "#5b21b6", "accent-soft": "rgba(124,58,237,.13)", "accent-glow": "rgba(124,58,237,.45)",
        "glass": "rgba(255,255,255,.52)", "glass-strong": "rgba(255,255,255,.82)", "edge": "rgba(255,255,255,.85)",
        "chip": "rgba(255,255,255,.68)", "chip-hover": "rgba(255,255,255,.94)", "input": "rgba(255,255,255,.66)",
        "glow": "rgba(255,255,255,.95)", "shadow-color": "rgba(60,25,90,.30)", "rule": "rgba(36,20,55,.10)", "track": "rgba(36,20,55,.09)",
        "good": "#059669", "warn": "#d97706", "bad": "#dc2626",
        "cal-cell": "rgba(255,255,255,.78)", "cal-text": "#241437", "cal-edge": "rgba(36,20,55,.10)",
        "cal-off": "rgba(255,255,255,.35)", "cal-off-text": "#a595b8", "cal-today": "#241437", "cal-today-text": "#ffffff",
    },
    # Dark glass, cyan-indigo accent. Also set base = "dark" under [theme] in .streamlit/config.toml.
    "midnight": {
        "backdrop": "radial-gradient(620px 460px at 6% 4%, rgba(6,182,212,.30), transparent 62%), radial-gradient(640px 480px at 96% 6%, rgba(99,102,241,.34), transparent 62%), radial-gradient(700px 520px at 88% 96%, rgba(168,85,247,.22), transparent 62%), radial-gradient(640px 480px at 0% 94%, rgba(20,184,166,.20), transparent 62%), #070b16",
        "ink": "#e8eefc", "ink-2": "#cbd7ee", "muted": "#93a4c0",
        "accent-1": "#0e7490", "accent-2": "#0891b2", "accent-3": "#4f46e5",
        "accent-text": "#67e8f9", "accent-soft": "rgba(34,211,238,.14)", "accent-glow": "rgba(34,211,238,.40)",
        "glass": "rgba(255,255,255,.07)", "glass-strong": "rgba(17,24,39,.82)", "edge": "rgba(255,255,255,.15)",
        "chip": "rgba(255,255,255,.08)", "chip-hover": "rgba(255,255,255,.16)", "input": "rgba(255,255,255,.07)",
        "glow": "rgba(255,255,255,.10)", "shadow-color": "rgba(0,0,0,.65)", "rule": "rgba(255,255,255,.10)", "track": "rgba(255,255,255,.12)",
        "good": "#34d399", "warn": "#fbbf24", "bad": "#f87171",
        "cal-cell": "rgba(255,255,255,.07)", "cal-text": "#e8eefc", "cal-edge": "rgba(255,255,255,.14)",
        "cal-off": "rgba(255,255,255,.03)", "cal-off-text": "#5f7190", "cal-today": "#e8eefc", "cal-today-text": "#0b1220",
    },
}

# Change this one word to switch the look of the whole app: "aurora", "sunset" or "midnight".
ACTIVE_THEME = "aurora"

STATIC_VARS = """
  --an-blur: blur(18px) saturate(160%);
  --an-float: 0 22px 48px -20px var(--an-shadow-color), 0 3px 8px rgba(0,0,0,.05);
  --an-float-hover: 0 30px 60px -22px var(--an-accent-glow), 0 4px 10px rgba(0,0,0,.06);
"""


def _theme_name():
    try:
        name = st.secrets["ui"]["theme"]
    except Exception:
        name = ACTIVE_THEME
    return name if name in THEMES else ACTIVE_THEME


def _root_block(name):
    values = THEMES[name]
    lines = [f"  --an-{key}: {value};" for key, value in values.items()]
    return ":root {\n" + "\n".join(lines) + STATIC_VARS + "}\n"


BODY_CSS = """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

/* ---------- Page: aurora backdrop that stays put while scrolling ---------- */
html body .stApp,
html body [data-testid="stAppViewContainer"] {
  background: var(--an-backdrop) !important;
  background-attachment: fixed !important;
}
html body [data-testid="stHeader"] { background: transparent !important; }

html body .stApp [data-testid="stMainBlockContainer"],
html body .stApp .block-container {
  max-width: 100% !important;
  padding: 1.25rem clamp(1rem, 3vw, 3rem) 3rem !important;
}

/* ---------- Fonts (icons keep their own font) ---------- */
html body, html body p, html body label, html body li, html body span,
html body input, html body textarea, html body select, html body button,
html body th, html body td, html body [data-testid="stCaptionContainer"] {
  font-family: 'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif;
}
html body [data-testid="stIconMaterial"] { font-family: 'Material Symbols Rounded' !important; }
html body .stApp, html body .stApp p, html body .stApp label, html body .stApp li, html body .stApp span { color: var(--an-ink); }
html body input, html body textarea { color: var(--an-ink) !important; -webkit-text-fill-color: var(--an-ink) !important; }
html body input::placeholder, html body textarea::placeholder { color: var(--an-muted) !important; -webkit-text-fill-color: var(--an-muted) !important; opacity: .8; }

/* ---------- Headings ---------- */
html body h1, html body h2, html body h3, html body h4, html body h5,
html body [data-testid="stHeading"] h1,
html body [data-testid="stHeading"] h2,
html body [data-testid="stHeading"] h3 {
  font-family: 'Inter', system-ui, sans-serif !important;
  font-weight: 700 !important;
  letter-spacing: -0.02em !important;
  line-height: 1.25 !important;
  color: var(--an-ink) !important;
  text-transform: none !important;
  padding: 0 !important;
  -webkit-text-fill-color: currentColor !important;
  background: none !important;
}
html body h1 { font-size: 1.9rem !important; }
html body h2 { font-size: 1.5rem !important; }
html body h3 { font-size: 1.15rem !important; }
html body [data-testid="stCaptionContainer"] { color: var(--an-muted) !important; }
html body hr { border-color: var(--an-rule) !important; margin: 1.1rem 0 !important; }

/* ---------- Buttons ---------- */
html body button[data-testid^="stBaseButton"] {
  border-radius: 14px !important;
  font-weight: 600 !important;
  min-height: 2.65rem;
  margin-top: 0 !important;
  transition: transform .18s ease, box-shadow .18s ease, background .18s ease, border-color .18s ease;
}
html body button[data-testid^="stBaseButton"] p {
  color: inherit !important; margin: 0 !important; font-weight: 600 !important;
}
/* Primary: teal-cyan gradient */
html body button[data-testid="stBaseButton-primary"],
html body button[data-testid="stBaseButton-primaryFormSubmit"] {
  background: linear-gradient(135deg, var(--an-accent-1) 0%, var(--an-accent-2) 55%, var(--an-accent-3) 100%) !important;
  color: #fff !important; border: 1px solid rgba(255,255,255,.35) !important;
  box-shadow: 0 12px 24px -12px var(--an-accent-glow), inset 0 1px 0 rgba(255,255,255,.35) !important;
}
html body button[data-testid="stBaseButton-primary"]:hover,
html body button[data-testid="stBaseButton-primaryFormSubmit"]:hover {
  transform: translateY(-2px); filter: brightness(1.07);
}
/* Secondary: frosted glass */
html body button[data-testid="stBaseButton-secondary"],
html body button[data-testid="stBaseButton-secondaryFormSubmit"] {
  background: var(--an-chip) !important; color: var(--an-ink) !important;
  border: 1px solid var(--an-edge) !important;
  backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px);
  box-shadow: 0 6px 16px -10px var(--an-shadow-color), inset 0 1px 0 var(--an-glow) !important;
}
html body button[data-testid="stBaseButton-secondary"]:hover {
  background: var(--an-chip-hover) !important; color: var(--an-accent-text) !important;
  border-color: var(--an-accent-glow) !important; transform: translateY(-1px);
}
/* Tertiary: plain text */
html body button[data-testid="stBaseButton-tertiary"] {
  background: transparent !important; color: var(--an-muted) !important;
  border: none !important; box-shadow: none !important;
}
html body button[data-testid="stBaseButton-tertiary"]:hover {
  background: var(--an-accent-soft) !important; color: var(--an-accent-text) !important;
}
html body button:disabled { opacity: .5 !important; cursor: not-allowed !important; transform: none !important; }

/* Profile (avatar) popover trigger */
html body [data-testid="stPopover"] button {
  background: linear-gradient(135deg, var(--an-accent-1), var(--an-accent-3)) !important;
  color: #fff !important; border: 1px solid rgba(255,255,255,.4) !important; border-radius: 14px !important;
  min-height: 2.5rem;
}
html body [data-testid="stPopover"] button [data-testid="stIconMaterial"] { display: none !important; }

/* Logout buttons read as a warning, not as the main action */
html body [class*="st-key-loginbackbtn_pop"] button,
html body [class*="st-key-student_logoutbtn_pop"] button {
  color: var(--an-bad) !important; border-color: rgba(220,38,38,.35) !important;
}
html body [class*="st-key-unsub_"] button { color: var(--an-bad) !important; }
html body [class*="st-key-unsub_"] button:hover { background: rgba(220,38,38,.10) !important; color: var(--an-bad) !important; }

/* ---------- Inputs ---------- */
html body [data-baseweb="input"],
html body [data-baseweb="textarea"],
html body [data-baseweb="select"] > div {
  border-radius: 14px !important;
  border: 1px solid var(--an-edge) !important;
  background: var(--an-input) !important;
  backdrop-filter: blur(8px);
}
html body [data-baseweb="input"]:focus-within,
html body [data-baseweb="textarea"]:focus-within {
  border-color: var(--an-accent-2) !important;
  box-shadow: 0 0 0 3px var(--an-accent-soft) !important;
}
html body [data-testid="stTextInput"] div[data-baseweb="input"]::after { display: none !important; }

/* ---------- Popover panel and dialogs (drawn outside .stApp) ---------- */
html body [data-testid="stPopoverBody"],
html body div[data-baseweb="popover"] > div {
  background: var(--an-glass-strong) !important;
  backdrop-filter: blur(22px) saturate(170%); -webkit-backdrop-filter: blur(22px) saturate(170%);
  border: 1px solid var(--an-edge) !important;
  border-radius: 20px !important;
  box-shadow: var(--an-float) !important;
}
html body [data-testid="stDialog"] { backdrop-filter: blur(6px); -webkit-backdrop-filter: blur(6px); }
html body [data-testid="stDialog"] [role="dialog"] {
  background: var(--an-glass-strong) !important;
  backdrop-filter: blur(24px) saturate(170%); -webkit-backdrop-filter: blur(24px) saturate(170%);
  border: 1px solid var(--an-edge) !important;
  border-radius: 26px !important;
  box-shadow: 0 40px 90px -24px var(--an-shadow-color) !important;
}

/* ---------- Other widgets ---------- */
html body [data-baseweb="menu"], html body [data-baseweb="popover"] ul {
  background: var(--an-glass-strong) !important; border-radius: 14px !important;
}
html body [data-baseweb="menu"] li { color: var(--an-ink) !important; }
html body [data-testid="stExpander"] {
  background: var(--an-chip) !important; border: 1px solid var(--an-edge) !important;
  border-radius: 14px !important; backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px);
  box-shadow: 0 6px 16px -10px var(--an-shadow-color), inset 0 1px 0 var(--an-glow);
  margin: .4rem 0 .55rem; transition: border-color .18s ease, background .18s ease;
}
html body [data-testid="stExpander"]:hover { border-color: var(--an-accent-glow) !important; background: var(--an-chip-hover) !important; }
html body [data-testid="stExpander"] details { border: none !important; background: transparent !important; }
html body [data-testid="stExpander"] summary { font-weight: 600; color: var(--an-ink); padding: .7rem 1rem; }
html body [data-testid="stHeading"] { margin-bottom: .45rem; }
html body [data-testid="stDataFrame"] { border-radius: 16px; overflow: hidden; box-shadow: var(--an-float); }
html body [data-testid="stAlert"] { border-radius: 16px !important; backdrop-filter: blur(8px); }

/* ---------- Top navigation (teacher tabs) ---------- */
html body [class*="st-key-topnav"] button { min-height: 3rem; }
html body [class*="st-key-topnav"] button[data-testid="stBaseButton-tertiary"] {
  background: var(--an-chip) !important; border: 1px solid var(--an-edge) !important;
  color: var(--an-ink-2) !important; backdrop-filter: blur(10px);
  box-shadow: 0 8px 18px -12px var(--an-shadow-color) !important;
}
html body [class*="st-key-topnav"] button[data-testid="stBaseButton-tertiary"]:hover {
  background: var(--an-chip-hover) !important; color: var(--an-accent-text) !important;
}

/* ---------- Subject card: floating glass ---------- */
html body [class*="st-key-subjectcard_"] {
  background: var(--an-glass);
  backdrop-filter: var(--an-blur); -webkit-backdrop-filter: var(--an-blur);
  border: 1px solid var(--an-edge);
  border-radius: 26px;
  padding: 1.35rem 1.35rem 1.25rem;
  box-shadow: var(--an-float), inset 0 1px 0 var(--an-glow);
  gap: 1rem !important;
  margin-bottom: .9rem;
  transition: transform .25s ease, box-shadow .25s ease;
}
html body [class*="st-key-subjectcard_"]:hover { transform: translateY(-4px); box-shadow: var(--an-float-hover), inset 0 1px 0 var(--an-glow); }

.sc-body { padding-bottom: .35rem; display: flex; flex-direction: column; gap: 14px; }
.sc-title { font-size: 1.22rem; font-weight: 700; color: var(--an-ink); line-height: 1.3; margin: 0 0 8px; word-break: break-word; }
.sc-meta { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.sc-chip { background: var(--an-chip); border: 1px solid var(--an-edge); color: var(--an-ink-2); font-size: .76rem; font-weight: 600; padding: 3px 11px; border-radius: 999px; }
.sc-code { background: var(--an-accent-soft); border-color: var(--an-accent-glow); color: var(--an-accent-text); }
.sc-pct-row { display: flex; justify-content: space-between; align-items: baseline; font-size: .82rem; color: var(--an-muted); margin-bottom: 7px; }
.sc-pct-row b { font-size: 1.05rem; }
.sc-bar { background: var(--an-track); border-radius: 999px; height: 9px; overflow: hidden; }
.sc-bar > div { height: 9px; border-radius: 999px; }
.sc-stats { display: flex; flex-wrap: wrap; gap: 8px; }
.sc-stat { background: var(--an-chip); border: 1px solid var(--an-edge); padding: 5px 12px; border-radius: 12px; font-size: .84rem; color: var(--an-ink-2); }

/* Action buttons inside a card: never wrap, equal height */
html body [class*="st-key-subjectcard_"] [data-testid="stHorizontalBlock"] { gap: .55rem !important; }
html body [class*="st-key-subjectcard_"] button { min-height: 2.6rem; white-space: nowrap; }
html body [class*="st-key-subjectcard_"] [data-testid="stColumn"] button { padding: 0 .5rem; }
html body [class*="st-key-subjectcard_"] [data-testid="stColumn"] button p { font-size: .84rem !important; white-space: nowrap !important; }


/* ---------- Header bar: logo on the left, one button flush right ---------- */
html body [class*="st-key-headerbar"] [data-testid="stHorizontalBlock"] {
  flex-wrap: nowrap !important; align-items: center !important; justify-content: space-between !important; gap: .75rem !important;
}
html body [class*="st-key-headerbar"] [data-testid="stColumn"] { min-width: 0 !important; width: auto !important; flex: 0 1 auto !important; }
html body [class*="st-key-headerbar"] [data-testid="stColumn"]:first-child { flex: 1 1 auto !important; }
html body [class*="st-key-headerbar"] [data-testid="stColumn"]:last-child { flex: 0 0 auto !important; display: flex; justify-content: flex-end; }

/* ---------- Card grid: as many cards per row as fit, filling the full width ---------- */
html body [class*="st-key-cardgrid"] {
  display: grid !important;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 400px), 1fr));
  gap: 1.25rem !important; align-items: start;
}
html body [class*="st-key-cardgrid"] > * { min-width: 0; }
html body [class*="st-key-cardgrid"] [class*="st-key-subjectcard_"] { margin-bottom: 0; }

/* ---------- Profile page panels ---------- */
html body [class*="st-key-panel_"] {
  background: var(--an-glass); backdrop-filter: var(--an-blur); -webkit-backdrop-filter: var(--an-blur);
  border: 1px solid var(--an-edge); border-radius: 24px; padding: 1.4rem 1.5rem;
  box-shadow: var(--an-float), inset 0 1px 0 var(--an-glow);
  gap: .9rem !important; max-width: 760px; width: 100%; margin: 0 auto 1.1rem;
}

/* ---------- Dialog close button: round, accent colour, visible cross ---------- */
html body [data-testid="stDialog"] button[aria-label="Close"],
html body [data-testid="stDialog"] [data-testid="stBaseButton-headerNoPadding"] {
  width: 2.4rem !important; height: 2.4rem !important; min-height: 0 !important; padding: 0 !important;
  border-radius: 50% !important; display: inline-flex !important; align-items: center; justify-content: center;
  background: linear-gradient(135deg, var(--an-accent-1), var(--an-accent-3)) !important;
  border: 1px solid rgba(255,255,255,.4) !important; color: #fff !important;
  box-shadow: 0 8px 18px -10px var(--an-accent-glow) !important;
}
html body [data-testid="stDialog"] button[aria-label="Close"] *,
html body [data-testid="stDialog"] [data-testid="stBaseButton-headerNoPadding"] * {
  color: #fff !important; fill: #fff !important; opacity: 1 !important; visibility: visible !important;
  font-size: 1.25rem !important; line-height: 1 !important;
}

/* ---------- Note box (used instead of the default blue info box) ---------- */
.an-note {
  display: flex; gap: 10px; align-items: flex-start;
  background: var(--an-accent-soft); border: 1px solid var(--an-accent-glow); border-left: 4px solid var(--an-accent-2);
  border-radius: 14px; padding: .75rem 1rem; color: var(--an-ink); font-size: .92rem; margin: .4rem 0 .8rem;
}

/* ---------- Page text blocks ---------- */
.page-welcome { text-align: center; margin: .5rem 0 1.5rem; }
.page-welcome h2 { font-size: 1.45rem !important; margin: 0 0 4px !important; }
.page-welcome p { color: var(--an-muted); margin: 0; font-size: 1rem; }
.page-hero { text-align: center; margin: .5rem 0 1rem; }
.page-hero h1 { font-size: clamp(1.6rem, 5vw, 2.2rem) !important; margin: 0 0 6px !important; }
.page-hero p { color: var(--an-muted); margin: 0; }

/* ---------- Home screen ---------- */
.an-nav {
  display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap;
  padding: .9rem 1.4rem; border-radius: 22px; margin-bottom: 1.8rem;
  background: var(--an-glass); backdrop-filter: var(--an-blur); -webkit-backdrop-filter: var(--an-blur);
  border: 1px solid var(--an-edge); box-shadow: var(--an-float), inset 0 1px 0 var(--an-glow);
}
.an-brand { font-size: 1.45rem; font-weight: 800; letter-spacing: -0.03em;
  background: linear-gradient(135deg, var(--an-ink) 45%, var(--an-accent-3)); -webkit-background-clip: text; background-clip: text; color: transparent; }
.an-pills { display: flex; gap: 8px; flex-wrap: wrap; }
.an-pill { background: var(--an-chip); border: 1px solid var(--an-edge); color: var(--an-ink-2); font-size: .8rem; font-weight: 600; padding: 6px 12px; border-radius: 999px; }
.an-hero { text-align: center; padding: 1.2rem 0 2rem; }
html body .an-hero h1 { font-size: clamp(2.2rem, 7vw, 3.8rem) !important; font-weight: 800 !important; letter-spacing: -0.035em !important;
  background: linear-gradient(135deg, var(--an-ink) 30%, var(--an-accent-3) 100%) !important; -webkit-background-clip: text !important; background-clip: text !important;
  -webkit-text-fill-color: transparent !important; margin: 0 0 .6rem !important; }
.an-hero p { color: var(--an-ink-2); font-size: clamp(.95rem, 2.8vw, 1.15rem); margin: 0 auto; max-width: 620px; }
.an-hero .an-sub { font-size: .9rem; color: var(--an-muted); margin-top: 10px; font-weight: 500; }

html body [class*="st-key-portal_"] {
  background: var(--an-glass); backdrop-filter: var(--an-blur); -webkit-backdrop-filter: var(--an-blur);
  border: 1px solid var(--an-edge); border-radius: 30px; padding: 1.9rem 1.5rem 1.6rem;
  box-shadow: var(--an-float), inset 0 1px 0 var(--an-glow);
  align-items: center; text-align: center; gap: .7rem !important;
  transition: transform .25s ease, box-shadow .25s ease;
}
html body [class*="st-key-portal_"]:hover { transform: translateY(-6px); box-shadow: var(--an-float-hover), inset 0 1px 0 var(--an-glow); }
.an-portal-img { height: 100px; object-fit: contain; display: block; margin: 0 auto; }
.an-portal-emoji { height: 100px; display: grid; place-items: center; font-size: 4.2rem; line-height: 1; }
.an-portal-title { font-size: 1.5rem; font-weight: 800; color: var(--an-ink); margin-top: 6px; letter-spacing: -0.02em; }
.an-portal-desc { color: var(--an-muted); line-height: 1.7; font-size: .95rem; }

.an-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 18px; margin-top: 1rem; }
.an-feature { background: var(--an-glass); backdrop-filter: var(--an-blur); -webkit-backdrop-filter: var(--an-blur);
  border: 1px solid var(--an-edge); border-radius: 24px; padding: 1.4rem 1.1rem; text-align: center;
  box-shadow: var(--an-float), inset 0 1px 0 var(--an-glow); }
.an-feature .an-emoji { font-size: 2rem; line-height: 1; }
.an-feature h3 { margin: 8px 0 4px !important; font-size: 1.05rem !important; }
.an-feature p { margin: 0; color: var(--an-muted); font-size: .9rem; }
.an-section-title { text-align: center; font-size: 1.6rem !important; margin: 2.6rem 0 .6rem !important; }
.an-metrics { display: flex; justify-content: center; gap: 16px; flex-wrap: wrap; margin-top: 2.6rem; }
.an-metric { background: var(--an-glass); backdrop-filter: var(--an-blur); -webkit-backdrop-filter: var(--an-blur);
  border: 1px solid var(--an-edge); border-radius: 22px; padding: 1rem 1.6rem; min-width: 200px; text-align: center;
  box-shadow: var(--an-float), inset 0 1px 0 var(--an-glow); }
.an-metric-value { font-size: 1.6rem; font-weight: 800; background: linear-gradient(135deg, var(--an-accent-text), var(--an-accent-3)); -webkit-background-clip: text; background-clip: text; color: transparent; }
.an-metric-label { color: var(--an-muted); font-size: .85rem; margin-top: 2px; }

/* The home portals must be a single card: reset any wrapper styling around them */
html body [class*="st-key-portalgrid"] [data-testid="stColumn"],
html body [class*="st-key-portalgrid"] [data-testid="stColumn"] > div:not([class*="st-key-portal_"]),
html body [class*="st-key-portalgrid"] [data-testid="stVerticalBlockBorderWrapper"] {
  background: transparent !important; border: 0 !important; box-shadow: none !important;
  padding: 0 !important; backdrop-filter: none !important; border-radius: 0 !important;
}
.an-portal-body { padding-bottom: 1.1rem; }

/* ---------- Phones ---------- */

/* ---------- Portal layout: sidebar, greeting card, ID card, stat tiles ---------- */
html body [data-testid="stSidebar"] {
  background: var(--an-glass-strong) !important;
  backdrop-filter: blur(22px) saturate(1.4); -webkit-backdrop-filter: blur(22px) saturate(1.4);
  border-right: 1px solid var(--an-edge);
}
html body [data-testid="stSidebar"] > div { background: transparent !important; }
/* Keep the sidebar open on wide screens; on phones it uses the normal slide-in menu */
@media (min-width: 900px) {
  html body [data-testid="stSidebar"] {
    display: flex !important; visibility: visible !important; opacity: 1 !important;
    transform: none !important; min-width: 270px !important; width: 270px !important;
    margin-left: 0 !important;
  }
  html body [data-testid="stSidebarContent"] { display: block !important; visibility: visible !important; }
  html body [data-testid="stSidebarCollapseButton"],
  html body [data-testid="stSidebarCollapsedControl"],
  html body [data-testid="stExpandSidebarButton"] { display: none !important; }
}
@media (max-width: 899px) {
  html body [data-testid="stSidebarCollapsedControl"],
  html body [data-testid="stExpandSidebarButton"] {
    display: flex !important; visibility: visible !important; position: fixed !important;
    top: .6rem; left: .6rem; z-index: 1000;
  }
}
html body [data-testid="stSidebarContent"] { padding: .5rem .4rem 1rem; }
.sb-label { font-size: .68rem; letter-spacing: .14em; font-weight: 700; color: var(--an-muted); margin: 1.1rem .5rem .4rem; }
html body [class*="st-key-sidenav"] { gap: .25rem; }
html body [class*="st-key-sidenav"] button { justify-content: flex-start !important; height: 2.7rem; border-radius: 12px; text-align: left; }
html body [class*="st-key-sidenav"] button[data-testid="stBaseButton-tertiary"] { color: var(--an-ink-2) !important; }
html body [class*="st-key-sidenav"] button[data-testid="stBaseButton-tertiary"]:hover { background: var(--an-chip-hover) !important; }
html body [class*="st-key-sidefoot"] button { justify-content: flex-start !important; }

.dash-hero {
  display: flex; justify-content: space-between; align-items: center; gap: 1rem; flex-wrap: wrap;
  background: var(--an-glass); border: 1px solid var(--an-edge); border-radius: 20px;
  padding: 1.2rem 1.5rem; box-shadow: 0 12px 34px var(--an-shadow-color);
  backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px); margin-bottom: 1rem;
}
.dash-title { font-size: clamp(1.25rem, 2.4vw, 1.9rem); font-weight: 800; color: var(--an-ink); letter-spacing: -.01em; }
.dash-title span { background: linear-gradient(90deg, var(--an-accent-1), var(--an-accent-2)); -webkit-background-clip: text; background-clip: text; color: transparent; }
.dash-sub { color: var(--an-muted); font-size: .88rem; margin-top: .25rem; }
.dash-sub .dot { margin: 0 .5rem; opacity: .6; }
.dash-date { font-size: .8rem; font-weight: 600; color: var(--an-ink-2); background: var(--an-chip); border: 1px solid var(--an-edge); padding: .4rem .8rem; border-radius: 999px; }

.id-card {
  background: linear-gradient(135deg, var(--an-accent-1), var(--an-accent-2)); color: #fff;
  border-radius: 20px; padding: 1.2rem 1.3rem; box-shadow: 0 16px 38px var(--an-accent-glow);
  height: 100%; min-height: 250px; display: flex; flex-direction: column; gap: .8rem;
}
.id-top { display: flex; justify-content: space-between; align-items: center; font-size: .7rem; letter-spacing: .16em; font-weight: 700; opacity: .9; }
.id-badge { background: rgba(255,255,255,.22); padding: .2rem .6rem; border-radius: 999px; letter-spacing: .08em; }
.id-main { display: flex; align-items: center; gap: .9rem; }
.id-avatar { width: 56px; height: 56px; border-radius: 16px; background: rgba(255,255,255,.22); display: grid; place-items: center; font-weight: 800; font-size: 1.2rem; flex: none; }
.id-name { font-weight: 800; font-size: 1.05rem; line-height: 1.2; word-break: break-word; }
.id-rows { display: grid; gap: .35rem; font-size: .82rem; }
.id-row { display: flex; justify-content: space-between; gap: .8rem; border-bottom: 1px dashed rgba(255,255,255,.28); padding-bottom: .3rem; }
.id-row span:first-child { opacity: .8; }
.id-row span:last-child { font-weight: 600; text-align: right; word-break: break-all; }
.id-foot { margin-top: auto; display: flex; justify-content: space-between; align-items: flex-end; gap: .6rem; }
.id-chip { background: rgba(255,255,255,.2); border-radius: 999px; padding: .3rem .7rem; font-size: .75rem; font-weight: 600; }
.id-metric { display: grid; text-align: right; }
.id-metric small { font-size: .65rem; letter-spacing: .1em; opacity: .85; text-transform: uppercase; }
.id-metric b { font-size: 1.5rem; line-height: 1.1; }

.stat-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .8rem; height: 100%; }
.stat-tile {
  background: var(--an-glass); border: 1px solid var(--an-edge); border-radius: 18px; padding: 1rem 1.1rem;
  box-shadow: 0 10px 28px var(--an-shadow-color); backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);
}
.stat-ico { font-size: 1.3rem; }
.stat-label { color: var(--an-muted); font-size: .74rem; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; margin-top: .35rem; }
.stat-value { font-size: 1.7rem; font-weight: 800; color: var(--an-ink); line-height: 1.15; }
.stat-hint { color: var(--an-muted); font-size: .76rem; margin-top: .15rem; }

/* Read-only detail panels */
.kv-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: .7rem 1.2rem; }
.kv-item { display: flex; flex-direction: column; gap: .15rem; min-width: 0; }
.kv-item span { font-size: .72rem; letter-spacing: .06em; text-transform: uppercase; color: var(--an-muted); font-weight: 600; }
.kv-item b { font-size: .95rem; color: var(--an-ink); font-weight: 600; word-break: break-word; }

/* ---------- Green controls (tabs, camera, password toggle, form accents) ---------- */
html body { accent-color: var(--an-accent-2); --primary-color: var(--an-accent-2); }
html body [data-baseweb="tab-list"] { gap: .5rem; }
html body [data-baseweb="tab-list"] button[role="tab"] {
  background: var(--an-chip) !important; color: var(--an-ink-2) !important; border: 1px solid var(--an-edge) !important;
  border-radius: 999px !important; padding: .35rem 1rem !important; box-shadow: none !important;
}
html body [data-baseweb="tab-list"] button[role="tab"]:hover { background: var(--an-chip-hover) !important; }
html body [data-baseweb="tab-list"] button[role="tab"][aria-selected="true"] {
  background: linear-gradient(135deg, var(--an-accent-1), var(--an-accent-2)) !important; color: #fff !important; border-color: transparent !important;
  box-shadow: 0 6px 16px var(--an-accent-glow) !important;
}
html body [data-baseweb="tab-list"] button[role="tab"] p { color: inherit !important; }
html body [data-baseweb="tab-highlight"] { background: transparent !important; }
html body [data-baseweb="tab-border"] { background: var(--an-rule) !important; }

html body [data-testid="stCameraInput"] button {
  background: linear-gradient(135deg, var(--an-accent-1), var(--an-accent-2)) !important; color: #fff !important;
  border: none !important; border-radius: 12px !important; box-shadow: 0 6px 16px var(--an-accent-glow) !important;
}
html body [data-testid="stCameraInput"] button svg, html body [data-testid="stCameraInput"] button p { color: #fff !important; fill: #fff !important; }
html body [data-testid="stCameraInput"] { max-width: 520px; margin-left: auto; margin-right: auto; }
html body [data-testid="stCameraInput"] video,
html body [data-testid="stCameraInput"] img { max-height: 340px; width: 100%; object-fit: cover; border-radius: 14px; }

html body [data-testid="stTextInputRootElement"] button {
  background: transparent !important; color: var(--an-muted) !important; box-shadow: none !important; border: none !important;
}
html body [data-testid="stTextInputRootElement"] button:hover { color: var(--an-accent-2) !important; background: var(--an-chip-hover) !important; }

/* ---------- Left aligned sidebar menu ---------- */
html body [class*="st-key-sidenav"] button,
html body [class*="st-key-sidefoot"] button {
  justify-content: flex-start !important; text-align: left !important; padding-left: 1rem !important; padding-right: .8rem !important; gap: .7rem;
}
html body [class*="st-key-sidenav"] button > div,
html body [class*="st-key-sidefoot"] button > div { justify-content: flex-start !important; text-align: left !important; flex: 0 1 auto !important; width: auto !important; }
html body [class*="st-key-sidenav"] button p,
html body [class*="st-key-sidefoot"] button p { text-align: left !important; }
html body [class*="st-key-sidenav"] button [data-testid="stMarkdownContainer"],
html body [class*="st-key-sidefoot"] button [data-testid="stMarkdownContainer"] { flex: 0 1 auto !important; width: auto !important; }

/* ---------- Login card ---------- */
html body [class*="st-key-loginbox"] {
  max-width: 640px; margin: 1.5rem auto 0; padding: 1.5rem 1.6rem 1.2rem;
  background: var(--an-glass); border: 1px solid var(--an-edge); border-radius: 22px;
  box-shadow: 0 18px 44px var(--an-shadow-color); backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
}
html body [class*="st-key-loginbox"] .page-hero { margin-bottom: .8rem; }
html body [class*="st-key-loginbox"] .page-hero h1 { font-size: 1.7rem; }
html body [class*="st-key-loginbox"] [data-testid="stCameraInput"] { max-width: 100%; }

/* ---------- Dropdowns are pick-only, and clickable things show the hand cursor ---------- */
html body [data-baseweb="select"] input { caret-color: transparent !important; pointer-events: none !important; user-select: none; }
html body [data-baseweb="select"],
html body [data-baseweb="select"] *,
html body [data-baseweb="popover"] li,
html body [data-baseweb="radio"],
html body [data-baseweb="radio"] *,
html body [data-baseweb="checkbox"],
html body [data-baseweb="checkbox"] *,
html body [data-testid="stRadio"] label,
html body [data-testid="stCheckbox"] label,
html body [data-testid="stToggle"] label,
html body [data-baseweb="tab"],
html body button,
html body summary,
html body [role="button"] { cursor: pointer !important; }
html body [data-baseweb="select"] [disabled], html body button:disabled { cursor: not-allowed !important; }

/* ---------- Tables, tags and number steppers ---------- */
.an-sec { font-size: 1.3rem; font-weight: 700; line-height: 1.3; color: var(--an-ink); margin: 1.6rem 0 .7rem; }
.an-sec:first-of-type { margin-top: .6rem; }
.an-table-wrap { margin-bottom: 1.2rem; }
.an-table-wrap {
  overflow: auto; border-radius: 16px; border: 1px solid var(--an-edge); background: var(--an-glass);
  box-shadow: 0 12px 30px var(--an-shadow-color); backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);
  margin: .2rem 0 .6rem;
}
.an-table { width: 100%; border-collapse: separate; border-spacing: 0; font-size: .88rem; color: var(--an-ink); }
.an-table th {
  position: sticky; top: 0; z-index: 1; text-align: left; white-space: nowrap; padding: .7rem .9rem;
  font-size: .72rem; letter-spacing: .06em; text-transform: uppercase; font-weight: 700; color: var(--an-muted);
  background: var(--an-glass-strong); border-bottom: 1px solid var(--an-edge);
}
.an-table td { padding: .62rem .9rem; border-bottom: 1px solid var(--an-rule); vertical-align: middle; }
.an-table tbody tr:last-child td { border-bottom: none; }
.an-table tbody tr:hover td { background: var(--an-accent-soft); }
.an-table .an-num { text-align: right; font-variant-numeric: tabular-nums; }
.an-table .an-muted, .an-muted { color: var(--an-muted); }
.an-table .an-row-low td { background: rgba(220, 38, 38, .07); }
.an-pill { display: inline-block; padding: .12rem .6rem; border-radius: 999px; font-size: .74rem; font-weight: 700; border: 1px solid transparent; white-space: nowrap; }
.an-pill-ok { background: rgba(16, 185, 129, .15); color: #047857; border-color: rgba(16, 185, 129, .3); }
.an-pill-bad { background: rgba(220, 38, 38, .12); color: #b91c1c; border-color: rgba(220, 38, 38, .28); }
.an-pill-warn { background: rgba(245, 158, 11, .15); color: #b45309; border-color: rgba(245, 158, 11, .3); }
.an-pill-info { background: var(--an-accent-soft); color: var(--an-accent-text); border-color: var(--an-edge); }
.an-pct-ok { color: var(--an-good); font-weight: 700; }
.an-pct-bad { color: var(--an-bad); font-weight: 700; }

/* Selected items in multi-select boxes: soft glass instead of the default red */
html body [data-baseweb="tag"] {
  background: var(--an-accent-soft) !important; color: var(--an-ink) !important;
  border: 1px solid var(--an-edge) !important; border-radius: 10px !important;
}
html body [data-baseweb="tag"] span, html body [data-baseweb="tag"] svg { color: var(--an-ink) !important; fill: var(--an-ink) !important; }

/* Number input + and - buttons */
html body [data-testid="stNumberInput"] button,
html body [data-testid="stNumberInputStepUp"],
html body [data-testid="stNumberInputStepDown"] {
  background: var(--an-chip) !important; color: var(--an-accent-text) !important;
  border: 1px solid var(--an-edge) !important; box-shadow: none !important;
}
html body [data-testid="stNumberInput"] button:hover:not(:disabled) {
  background: linear-gradient(135deg, var(--an-accent-1), var(--an-accent-2)) !important; color: #fff !important; border-color: transparent !important;
}
html body [data-testid="stNumberInput"] button svg { color: inherit !important; fill: currentColor !important; }

@media (max-width: 640px) {
  html body .stApp [data-testid="stMainBlockContainer"],
  html body .stApp .block-container { padding: 1rem .8rem 2.5rem !important; }
  html body h1 { font-size: 1.5rem !important; }
  html body h2 { font-size: 1.25rem !important; }

  /* Teacher tabs: two per row */
  html body [class*="st-key-topnav"] [data-testid="stHorizontalBlock"] { flex-wrap: wrap !important; gap: .5rem !important; }
  html body [class*="st-key-topnav"] [data-testid="stColumn"] { min-width: calc(50% - .5rem) !important; flex: 1 1 calc(50% - .5rem) !important; width: auto !important; }

  /* Home portals stack into one column */
  html body [class*="st-key-portalgrid"] [data-testid="stColumn"] {
    min-width: 100% !important; flex: 1 1 100% !important; width: 100% !important;
  }

  /* Student action bar: title on its own line, two buttons side by side */
  html body [class*="st-key-actionbar"] [data-testid="stHorizontalBlock"] { flex-wrap: wrap !important; gap: .5rem !important; }
  html body [class*="st-key-actionbar"] [data-testid="stColumn"] { min-width: calc(50% - .5rem) !important; flex: 1 1 calc(50% - .5rem) !important; width: auto !important; }
  html body [class*="st-key-actionbar"] [data-testid="stColumn"]:first-child { min-width: 100% !important; flex-basis: 100% !important; }

  /* Card action buttons stay side by side (more specific than the grid rule above) */
  html body div[class*="st-key-subjectcard_"] { padding: 1.1rem 1rem 1rem; }
  html body div[class*="st-key-subjectcard_"] div[data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; }
  html body div[class*="st-key-subjectcard_"] div[data-testid="stColumn"] { min-width: 0 !important; flex: 1 1 0 !important; width: auto !important; }
  html body div[class*="st-key-subjectcard_"] div[data-testid="stColumn"] button { padding: 0 .3rem; }
  html body div[class*="st-key-subjectcard_"] div[data-testid="stColumn"] button p { font-size: .76rem !important; }
  html body div[class*="st-key-subjectcard_"] div[data-testid="stColumn"] [data-testid="stIconMaterial"] { display: none !important; }

  .an-nav { padding: .8rem 1rem; justify-content: center; }
  .an-pills { justify-content: center; }
  .an-metric { width: 100%; }
  html body [data-testid="stDialog"] [role="dialog"] { width: 96vw !important; max-width: 96vw !important; }
}

/* ---------- Home: larger portal cards ---------- */
html body [class*="st-key-portalgrid"] { max-width: 1500px; margin: 0 auto; }
html body [class*="st-key-portal_"] { min-height: 430px; padding: 2.4rem 2rem 2rem; justify-content: space-between; }
.an-portal-img, .an-portal-emoji { height: 130px; }
.an-portal-emoji { font-size: 5.2rem; }
.an-portal-title { font-size: 1.75rem; }
.an-portal-desc { font-size: 1.02rem; line-height: 1.95; }

/* ---------- Smoothness: no dimming of the old screen while a rerun is running ---------- */
html body [data-stale="true"],
html body .stale-element,
html body [data-testid="stElementContainer"][data-stale="true"],
html body [data-testid="stMain"] [data-stale="true"] { opacity: 1 !important; transition: none !important; filter: none !important; }
html body [data-testid="stAppViewContainer"] { transition: none !important; }
html body [data-testid="stStatusWidget"] { opacity: .85; }

/* ---------- Attendance review rows ---------- */
html body [class*="st-key-reviewlist"] [data-testid="stHorizontalBlock"] {
  background: var(--an-glass); border: 1px solid var(--an-edge); border-radius: 14px;
  padding: .35rem .8rem; margin-bottom: .35rem; align-items: center;
}
html body [class*="st-key-reviewlist"] [data-testid="stCheckbox"] { margin: 0; }
.an-rv-name { font-weight: 700; color: var(--an-ink); }
.an-rv-meta { color: var(--an-muted); font-size: .82rem; }

/* ---------- Sidebar: no scrolling, Logout pinned to the bottom ---------- */
html body [data-testid="stSidebar"] { contain: layout; }
html body [data-testid="stSidebar"] [data-testid="stSidebarContent"],
html body [data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {
  overflow-x: visible !important; overflow-y: clip !important; scrollbar-width: none;
}
html body [data-testid="stSidebar"] [data-testid="stSidebarContent"]::-webkit-scrollbar,
html body [data-testid="stSidebar"] [data-testid="stSidebarUserContent"]::-webkit-scrollbar { display: none; }
html body [data-testid="stSidebar"] [class*="st-key-sidebottom"] {
  position: fixed !important; left: .8rem; right: .8rem; top: calc(100vh - 6rem); bottom: auto; width: auto !important; z-index: 5;
}
@media (max-height: 760px) {
  html body [class*="st-key-sidenav"] button { height: 2.3rem; }
  html body [class*="st-key-sidenav"] { gap: .1rem; }
  .sb-label { margin-top: .6rem; }
}
/* Phones: the browser bars hide the bottom of the screen, so Logout follows the menu and the sidebar scrolls */
@media (max-width: 768px) {
  html body [data-testid="stSidebar"] [data-testid="stSidebarContent"],
  html body [data-testid="stSidebar"] [data-testid="stSidebarUserContent"] { overflow-y: auto !important; }
  html body [data-testid="stSidebar"] [class*="st-key-sidebottom"] { position: static !important; top: auto; left: auto; right: auto; margin-top: 1rem; padding-bottom: 1.5rem; }
  html body [data-testid="stSidebar"] [data-testid="stVerticalBlock"]:has([class*="st-key-sidebottom"]) { min-height: 0; }
}
/* ---------- Footer: always at the very bottom of the page ---------- */
html body [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] { min-height: calc(100dvh - 5rem); }
html body [data-testid="stElementContainer"]:has(.an-footer) { margin-top: auto; }
.an-footer { text-align: center; padding: 1.4rem 0 .6rem; color: var(--an-muted); font-size: .85rem; font-weight: 600; }
.an-footer b { color: #2563eb; letter-spacing: .02em; }
.an-footer-heart { color: #ec4899; }
/* Instant press feedback on every button */
html body .stButton > button:active { transform: scale(.97); transition: transform .05s ease; }
html body [data-testid="stSidebar"] [data-testid="stVerticalBlock"]:has([class*="st-key-sidebottom"]) { min-height: calc(100vh - 9rem); }
html body [data-testid="stSidebar"] [class*="st-key-sidebottom"],
html body [data-testid="stSidebar"] [data-testid="stElementContainer"]:has(> [class*="st-key-sidebottom"]) { margin-top: auto; }

/* ---------- Streaks, badges, today's classes ---------- */
.an-streaks { display: flex; gap: .8rem; flex-wrap: wrap; margin: .2rem 0 1rem; }
.an-streak { flex: 1 1 140px; background: var(--an-glass); border: 1px solid var(--an-edge); border-radius: 16px; padding: .8rem 1rem; display: flex; flex-direction: column; }
.an-streak b { font-size: 1.8rem; color: var(--an-accent-text); line-height: 1.1; }
.an-streak span { color: var(--an-muted); font-size: .82rem; }
.an-badges { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: .8rem; }
.an-badge { background: var(--an-glass-strong); border: 1px solid var(--an-edge); border-radius: 18px; padding: .9rem 1rem; display: flex; flex-direction: column; gap: .15rem; }
.an-badge-ico { font-size: 1.8rem; }
.an-badge b { color: var(--an-ink); }
.an-badge small { color: var(--an-muted); line-height: 1.3; }
.an-badge em { font-style: normal; font-size: .78rem; font-weight: 700; color: var(--an-accent-text); margin-top: .25rem; }
.an-badge.locked { opacity: .6; filter: grayscale(.85); }
.an-badge.locked em { color: var(--an-muted); }
.an-today { background: var(--an-glass); border: 1px solid var(--an-edge); border-radius: 18px; padding: .8rem 1.1rem; margin: .4rem 0 1rem; }
.an-today-title { font-weight: 800; color: var(--an-ink); margin-bottom: .35rem; }
.an-today-row { display: flex; gap: 1rem; padding: .25rem 0; border-top: 1px dashed var(--an-rule); align-items: baseline; }
.an-today-row:first-of-type { border-top: 0; }
.an-today.an-sub { margin-top: 1.6rem; }
.an-today-time { min-width: 7.5rem; color: var(--an-accent-text); font-weight: 700; font-variant-numeric: tabular-nums; }
.an-wk { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: .8rem; margin: .4rem 0 1rem; }
.an-wk-day { background: var(--an-glass); border: 1px solid var(--an-edge); border-radius: 18px; padding: .7rem .9rem; }
.an-wk-day.today { border-color: var(--an-accent-text); box-shadow: 0 0 0 1px var(--an-accent-text) inset; }
.an-wk-head { font-weight: 800; color: var(--an-ink); margin-bottom: .4rem; }
.an-wk-slot { display: flex; flex-direction: column; gap: .1rem; padding: .4rem 0; border-top: 1px dashed var(--an-rule); }
.an-wk-slot:first-of-type { border-top: 0; }
.an-wk-time { color: var(--an-accent-text); font-weight: 700; font-variant-numeric: tabular-nums; font-size: .85rem; }
.an-wk-slot small { opacity: .75; }
"""


def build_css(name=None):
    return _root_block(name or _theme_name()) + BODY_CSS


def apply_theme():
    st.markdown(f"<style>{build_css()}</style>", unsafe_allow_html=True)
