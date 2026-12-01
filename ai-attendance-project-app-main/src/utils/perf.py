"""
Optional speed meter. Open the app with ?debug=1 at the end of the address and a small badge
shows, for every click, how long the script ran and how much of it was spent waiting for Supabase.
"""
import cProfile
import inspect
import pstats
import sys
import threading
import time

import streamlit as st

_LOCAL = threading.local()
_INSTALLED = False


def _install():
    global _INSTALLED
    if _INSTALLED:
        return
    _INSTALLED = True
    try:
        from postgrest._sync import request_builder as rb
    except Exception:
        return

    def caller():
        frame = sys._getframe(2)
        while frame:
            name = frame.f_code.co_filename.replace("\\", "/")
            if "/src/" in name and "perf.py" not in name:
                return f"{name.split('/src/')[-1]}:{frame.f_code.co_name}"
            frame = frame.f_back
        return "unknown"

    def describe(builder):
        request = getattr(builder, "request", None)
        path = getattr(builder, "path", None) or getattr(request, "path", None) or ""
        params = getattr(builder, "params", None) or getattr(request, "params", None) or {}
        try:
            select = dict(params).get("select", "")
        except Exception:
            select = ""
        return f"{str(path).strip('/')} [{str(select)[:40]}]"

    def wrap(original):
        def timed(self, *args, **kwargs):
            start = time.perf_counter()
            try:
                return original(self, *args, **kwargs)
            finally:
                took = time.perf_counter() - start
                stats = getattr(_LOCAL, "stats", None)
                if stats is not None:
                    stats["db_time"] += took
                    stats["calls"].append((f"{describe(self)} <- {caller()}", took))
        return timed

    for obj in list(vars(rb).values()):
        if inspect.isclass(obj) and "execute" in obj.__dict__:
            obj.execute = wrap(obj.__dict__["execute"])


def begin():
    _install()
    old = getattr(_LOCAL, "prof", None)
    if old is not None:
        try:
            old.disable()
        except Exception:
            pass
    _LOCAL.stats = {"started": time.perf_counter(), "db_time": 0.0, "calls": []}
    _LOCAL.prof = cProfile.Profile()
    try:
        _LOCAL.prof.enable()
    except Exception:
        _LOCAL.prof = None


def report():
    if st.query_params.get("debug") != "1":
        return
    stats = _LOCAL.stats
    total = time.perf_counter() - stats["started"]
    hot = ""
    prof = getattr(_LOCAL, "prof", None)
    if prof is not None:
        prof.disable()
        entries = pstats.Stats(prof).stats
        def short(key):
            return f"{key[0].replace(chr(92), '/').split('/')[-1]}:{key[2]}"
        by_own = sorted(entries.items(), key=lambda kv: -kv[1][2])[:5]
        by_total = sorted(
            (kv for kv in entries.items() if "/src/" in kv[0][0].replace(chr(92), "/")), key=lambda kv: -kv[1][3]
        )[:6]
        hot = "<br><b>waiting in:</b> " + ", ".join(f"{short(k)} {v[2]:.1f}s" for k, v in by_own)
        hot += "<br><b>our code:</b> " + ", ".join(f"{short(k)} {v[3]:.1f}s" for k, v in by_total)
    slow = sorted(stats["calls"], key=lambda c: -c[1])[:5]
    detail = "<br>".join(f"{name}: {took:.2f}s" for name, took in slow)
    st.markdown(
        f"""<div style="position:fixed;right:12px;bottom:12px;z-index:99999;background:#0f172a;color:#e2e8f0;
padding:8px 12px;border-radius:10px;font:11px/1.5 monospace;opacity:.92;max-width:560px">
script {total:.2f}s &middot; database {stats['db_time']:.2f}s ({len(stats['calls'])} calls)<br>{detail}{hot}</div>""",
        unsafe_allow_html=True,
    )
