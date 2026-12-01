"""
Pure logic for the attendance planner, the drop prediction and the streak badges.
No database or Streamlit calls here, so everything is easy to test.
"""
import math
from collections import defaultdict
from datetime import timedelta

from src.utils.attendance_calendar import ON_LEAVE, PENDING, PRESENT, log_status, student_day_map
from src.utils.records_logic import parse_log_datetime
from src.utils.time_utils import now_ist

DEFAULT_TARGET = 75


# ---------------------------------------------------------------- planner
def plan_for(attended, sessions, leave=0, target=DEFAULT_TARGET):
    """
    state "safe":   count = how many classes in a row the student can miss and still stay at the target.
    state "behind": count = how many classes in a row must be attended to reach the target.
    """
    counted = sessions - leave
    if counted <= 0:
        return {"state": "none", "percent": None, "count": 0}
    percent = 100 * attended / counted
    if percent >= target:
        spare = math.floor(attended * 100 / target - counted + 1e-9)
        return {"state": "safe", "percent": percent, "count": max(spare, 0)}
    if target >= 100:
        return {"state": "impossible", "percent": percent, "count": 0}
    need = math.ceil((target * counted - 100 * attended) / (100 - target) - 1e-9)
    return {"state": "behind", "percent": percent, "count": need}


def plan_text(plan, target=DEFAULT_TARGET):
    state, count = plan["state"], plan["count"]
    if state == "none":
        return "No classes yet"
    if state == "impossible":
        return f"{target}% cannot be reached"
    if state == "behind":
        return f"Attend the next {count} class{'es' if count != 1 else ''} in a row to reach {target}%"
    if count == 0:
        return f"Do not miss the next class. You are right at {target}%"
    return f"You can miss up to {count} class{'es' if count != 1 else ''} and stay above {target}%"


def planner_rows(subject_names, logs_by_subject, target=DEFAULT_TARGET):
    """subject_names: {subject_id: name}. Returns table rows, lowest attendance first."""
    rows = []
    for subject_id, name in subject_names.items():
        days = student_day_map(logs_by_subject.get(subject_id, []))
        attended = sum(1 for s in days.values() if s == PRESENT)
        leave = sum(1 for s in days.values() if s == ON_LEAVE)
        plan = plan_for(attended, len(days), leave, target)
        rows.append({
            "Subject": name,
            "Attendance %": None if plan["percent"] is None else round(plan["percent"]),
            "Classes": len(days),
            "Attended": attended,
            "What to do": plan_text(plan, target),
            "_sort": 999 if plan["percent"] is None else plan["percent"],
        })
    rows.sort(key=lambda r: r["_sort"])
    for row in rows:
        row.pop("_sort")
    return rows


# ---------------------------------------------------------------- prediction
def predict_rows(students, subjects, links, logs, target=DEFAULT_TARGET, recent=6, horizon=8, min_sessions=5):
    """
    Students who are above the target now, but whose recent attendance would drop them below it
    within the next `horizon` classes if they keep attending at the recent rate.
    students / subjects: {id: row with "name"}; links: [(student_id, subject_id)]; logs: attendance rows.
    """
    by_pair = defaultdict(list)
    for log in logs:
        by_pair[(log["student_id"], log["subject_id"])].append(log)

    rows = []
    for student_id, subject_id in links:
        student, subject = students.get(student_id), subjects.get(subject_id)
        if not student or not subject:
            continue
        days = student_day_map(by_pair.get((student_id, subject_id), []))
        counted = [days[d] for d in sorted(days) if days[d] != ON_LEAVE]
        if len(counted) < min_sessions:
            continue
        attended = sum(1 for s in counted if s == PRESENT)
        current = 100 * attended / len(counted)
        if current < target:
            continue  # already below: the at-risk list covers this
        last = counted[-recent:]
        rate = sum(1 for s in last if s == PRESENT) / len(last)
        predicted = 100 * (attended + rate * horizon) / (len(counted) + horizon)
        if predicted >= target:
            continue
        rows.append({
            "student_id": student_id,
            "name": student.get("name", ""),
            "subject_id": subject_id,
            "subject": subject.get("name", ""),
            "current": round(current),
            "predicted": round(predicted),
            "recent": round(rate * 100),
        })
    return sorted(rows, key=lambda r: (r["predicted"], r["name"]))


# ---------------------------------------------------------------- streaks and badges
def _session_results(logs):
    """One result per class session (subject + minute) in time order: PRESENT or ABSENT. Leave and pending are skipped."""
    seen = {}
    for log in logs:
        status = log_status(log)
        if status in (ON_LEAVE, PENDING):
            continue
        key = (log["subject_id"], str(log["timestamp"])[:19])
        if seen.get(key, (None, None))[1] != PRESENT:
            seen[key] = (parse_log_datetime(log["timestamp"]), status)
    return sorted(seen.values(), key=lambda item: item[0])


def compute_badges(logs, target=DEFAULT_TARGET, now=None):
    now = now or now_ist()
    results = _session_results(logs)

    best = run = 0
    for _, status in results:
        run = run + 1 if status == PRESENT else 0
        best = max(best, run)
    current = run

    attended = sum(1 for _, s in results if s == PRESENT)
    total = len(results)
    overall = 100 * attended / total if total else 0

    def window(days):
        start = now - timedelta(days=days)
        return [s for moment, s in results if moment >= start]

    week, month = window(7), window(30)
    perfect_week = len(week) >= 3 and all(s == PRESENT for s in week)
    perfect_month = len(month) >= 10 and all(s == PRESENT for s in month)

    def badge(key, icon, title, desc, earned, progress=""):
        return {"key": key, "icon": icon, "title": title, "desc": desc, "earned": bool(earned), "progress": "" if earned else progress}

    badges = [
        badge("first", "🌱", "First step", "Attend your first class", attended >= 1, "Attend 1 class"),
        badge("roll", "🔥", "On a roll", "Attend 5 classes in a row", best >= 5, f"{min(best, 5)} of 5 in a row"),
        badge("unstoppable", "⚡", "Unstoppable", "Attend 10 classes in a row", best >= 10, f"{min(best, 10)} of 10 in a row"),
        badge("legend", "👑", "Legend", "Attend 25 classes in a row", best >= 25, f"{min(best, 25)} of 25 in a row"),
        badge("week", "📅", "Perfect week", "Attend every class in the last 7 days (at least 3 classes)", perfect_week,
              f"{sum(1 for s in week if s == PRESENT)} of {max(len(week), 3)} this week"),
        badge("month", "🏆", "Perfect month", "Attend every class in the last 30 days (at least 10 classes)", perfect_month,
              f"{sum(1 for s in month if s == PRESENT)} of {max(len(month), 10)} this month"),
        badge("club", "✅", f"{target}% club", f"Keep overall attendance at {target}% or more (at least 10 classes)", total >= 10 and overall >= target,
              f"{overall:.0f}% so far"),
        badge("elite", "💎", "90% club", "Keep overall attendance at 90% or more (at least 10 classes)", total >= 10 and overall >= 90,
              f"{overall:.0f}% so far"),
    ]
    return {"current_streak": current, "best_streak": best, "overall": overall, "sessions": total, "badges": badges}
