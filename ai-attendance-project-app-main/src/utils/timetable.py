"""Pure helpers for the weekly timetable. No database or Streamlit calls here."""

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
SHORT_DAYS = [d[:3] for d in WEEKDAYS]


def parse_time(text):
    """'10:00' or '10:00:00' -> (hour, minute). Raises ValueError for anything else."""
    parts = str(text).strip().split(":")
    if len(parts) < 2:
        raise ValueError("Time must look like 10:30")
    hour, minute = int(parts[0]), int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError("Time must look like 10:30")
    return hour, minute


def minutes(text):
    hour, minute = parse_time(text)
    return hour * 60 + minute


def clock(text):
    hour, minute = parse_time(text)
    return f"{hour:02d}:{minute:02d}"


def slot_label(slot):
    return f"{SHORT_DAYS[slot['weekday']]} {clock(slot['start_time'])} - {clock(slot['end_time'])}"


def validate_slot(weekday, start, end):
    """Returns an error message, or '' when the slot is fine."""
    if weekday not in range(7):
        return "Pick a day."
    try:
        if minutes(start) >= minutes(end):
            return "The class must end after it starts."
    except ValueError as exc:
        return str(exc)
    return ""


def overlaps(weekday, start, end, slots):
    """True when the new slot overlaps any slot (dicts with weekday, start_time, end_time) on the same day."""
    new_start, new_end = minutes(start), minutes(end)
    for slot in slots:
        if slot["weekday"] == weekday and new_start < minutes(slot["end_time"]) and minutes(slot["start_time"]) < new_end:
            return True
    return False


def current_slot(slots, now, early=10, late=15):
    """The slot running at `now` (a datetime), allowing `early` minutes before and `late` minutes after. None if there is none."""
    now_minutes = now.hour * 60 + now.minute
    for slot in slots:
        if slot["weekday"] != now.weekday():
            continue
        if minutes(slot["start_time"]) - early <= now_minutes <= minutes(slot["end_time"]) + late:
            return slot
    return None


def next_slot(slots, now):
    """The next upcoming slot after `now`, or None."""
    best, best_gap = None, None
    now_total = now.weekday() * 1440 + now.hour * 60 + now.minute
    for slot in slots:
        start_total = slot["weekday"] * 1440 + minutes(slot["start_time"])
        gap = (start_total - now_total) % (7 * 1440)
        if gap == 0:
            gap = 7 * 1440
        if best_gap is None or gap < best_gap:
            best, best_gap = slot, gap
    return best


def slots_on(slots, weekday):
    return sorted((s for s in slots if s["weekday"] == weekday), key=lambda s: minutes(s["start_time"]))


def ranges_overlap(a_from, a_to, b_from, b_to):
    """True when two date ranges (ISO strings, None = open ended) share at least one day."""
    return (not a_to or not b_from or str(b_from) <= str(a_to)) and (not b_to or not a_from or str(a_from) <= str(b_to))


def is_active(slot, day):
    """True when the slot is visible on `day` (ISO string)."""
    return (not slot.get("valid_from") or str(slot["valid_from"]) <= day) and (not slot.get("valid_to") or str(slot["valid_to"]) >= day)
