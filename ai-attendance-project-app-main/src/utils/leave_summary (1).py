"""
Short summary and warning flags shown to the teacher for each leave request.

The summary is rule-based by default. When the AI review has filled the
leave_requests.ai_summary / ai_flags / ai_confidence_score columns, those
are shown instead (and the rule-based warnings are still added).
"""

from datetime import date

LONG_LEAVE_DAYS = 3
MAX_SUMMARY_REASON_CHARS = 160


def _to_date(value):
    return date.fromisoformat(str(value)[:10])


def leave_period_text(req):
    """Human readable period such as '2026-11-03' or '2026-11-03 to 2026-11-05'."""
    start = str(req.get("requested_start_date") or req.get("start_date"))[:10]
    end = str(req.get("requested_end_date") or req.get("end_date"))[:10]
    return start if start == end else f"{start} to {end}"


def ai_review_label(req):
    """Short label for the AI's view of the reason, or None if no AI review exists."""
    score = req.get("ai_confidence_score")
    if score is None:
        return None
    try:
        score = float(score)
    except (TypeError, ValueError):
        return None

    if score >= 0.8:
        return "reason looks clear"
    if score >= 0.4:
        return "reason looks vague"
    return "needs a careful read"


def summarize_leave_request(req):
    """Returns {"text": str, "flags": [str, ...], "days": int}."""
    start = _to_date(req.get("requested_start_date") or req.get("start_date"))
    end = _to_date(req.get("requested_end_date") or req.get("end_date"))
    days = (end - start).days + 1

    reason = " ".join((req.get("reason") or "").split())
    if len(reason) > MAX_SUMMARY_REASON_CHARS:
        reason = reason[: MAX_SUMMARY_REASON_CHARS - 3].rstrip() + "..."

    if req.get("ai_summary"):
        text = req["ai_summary"]
    else:
        day_word = "day" if days == 1 else "days"
        text = f"Requests {days} {day_word} of leave. Reason: {reason or 'not given'}"

    flags = []
    ai_flags = req.get("ai_flags")
    if isinstance(ai_flags, list):
        flags.extend(str(flag) for flag in ai_flags)

    if not req.get("document_path"):
        flags.append("No supporting proof attached")
    if days > LONG_LEAVE_DAYS:
        flags.append(f"Long leave ({days} days)")

    created = req.get("created_at")
    if created and _to_date(created) > start:
        flags.append("Applied after the leave had already started")

    return {"text": text, "flags": flags, "days": days}
