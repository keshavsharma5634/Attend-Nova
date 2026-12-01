"""
A simple, good looking read-only table. It replaces st.dataframe, whose canvas grid shows
red selection boxes and gets stuck in cell edit mode on double click.
"""

import html
import math

import pandas as pd
import streamlit as st

GOOD = {"yes", "active", "present", "enrolled", "approved", "ok", "eligible"}
BAD = {"absent", "rejected", "failed", "not eligible"}
WARN = {"no", "archived", "pending", "not enrolled", "absent (leave pending)", "no classes yet"}
INFO = {"on leave"}
DEFAULT_CHIP_COLUMNS = ("Status", "Face", "Voice", "Enrolled")


def _is_missing(value):
    return value is None or (isinstance(value, float) and math.isnan(value)) or (value is pd.NaT)


def _format_number(value):
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _chip(text):
    key = str(text).strip().lower()
    if key in GOOD:
        kind = "ok"
    elif key in BAD:
        kind = "bad"
    elif key in WARN:
        kind = "warn"
    elif key in INFO:
        kind = "info"
    else:
        return html.escape(str(text))
    return f'<span class="an-pill an-pill-{kind}">{html.escape(str(text))}</span>'


def _percent_cell(value, limit):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return '<span class="an-muted">-</span>', False
    if math.isnan(number):
        return '<span class="an-muted">-</span>', False
    low = number < limit
    cls = "an-pct-bad" if low else "an-pct-ok"
    return f'<span class="{cls}">{int(round(number))}%</span>', low


def render_table(frame, *, chip_columns=DEFAULT_CHIP_COLUMNS, percent_column=None, percent_limit=75,
                 max_rows=300, height=520, empty_text="Nothing to show."):
    """Shows a pandas DataFrame as a styled HTML table with a scroll area and a sticky header."""
    if frame is None or len(frame) == 0:
        st.caption(empty_text)
        return

    shown = frame.head(max_rows)
    # percent_column can be one column name or a list of names. Only the first one tints a low row.
    percent_columns = [percent_column] if isinstance(percent_column, str) else list(percent_column or [])
    tint_column = percent_columns[0] if percent_columns else None
    numeric = {c for c in shown.columns if pd.api.types.is_numeric_dtype(shown[c]) and c not in percent_columns}

    head = "".join(f'<th class="{"an-num" if c in numeric else ""}">{html.escape(str(c))}</th>' for c in shown.columns)
    body = []
    for row in shown.itertuples(index=False):
        cells, row_low = [], False
        for column, value in zip(shown.columns, row):
            if column in percent_columns:
                text, low = _percent_cell(value, percent_limit)
                row_low = row_low or (low and column == tint_column)
                cells.append(f'<td class="an-num">{text}</td>')
            elif _is_missing(value) or value == "":
                cells.append('<td><span class="an-muted">-</span></td>')
            elif column in chip_columns:
                cells.append(f"<td>{_chip(value)}</td>")
            elif column in numeric:
                cells.append(f'<td class="an-num">{html.escape(_format_number(value))}</td>')
            else:
                cells.append(f"<td>{html.escape(str(value))}</td>")
        body.append(f'<tr class="{"an-row-low" if row_low else ""}">{"".join(cells)}</tr>')

    st.markdown(
        f'<div class="an-table-wrap" style="max-height:{int(height)}px"><table class="an-table">'
        f"<thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table></div>",
        unsafe_allow_html=True,
    )
    if len(frame) > max_rows:
        st.caption(f"Showing the first {max_rows} of {len(frame)} rows. Use the search or filters, or download the full list.")
