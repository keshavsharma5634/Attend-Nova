"""Batch helpers. A batch is course + branch + semester + session, e.g.
"BCA (AI&ML) - 5th semester 2024-2027"."""


def ordinal(n):
    n = int(n)
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def batch_label(course, branch, semester, session_label):
    course = (course or "").strip()
    branch = (branch or "").strip()
    head = f"{course} ({branch})" if branch else course
    parts = [head] if head else []
    tail = []
    if semester:
        tail.append(f"{ordinal(semester)} semester")
    if session_label:
        tail.append(str(session_label).strip())
    text = " ".join(tail)
    if parts and text:
        return f"{parts[0]} - {text}"
    return parts[0] if parts else text


def _norm(value):
    return str(value or "").strip().lower()


def batch_key(row):
    """Normalised tuple used to compare two batches."""
    sem = row.get("semester")
    return (
        _norm(row.get("course")),
        _norm(row.get("branch")),
        str(int(sem)) if sem not in (None, "") else "",
        _norm(row.get("session_label")),
    )


def has_batch(row):
    key = batch_key(row)
    return bool(key[0] and key[2] and key[3])


def same_batch(student, subject):
    return has_batch(student) and has_batch(subject) and batch_key(student) == batch_key(subject)


def row_label(row):
    return batch_label(row.get("course"), row.get("branch"), row.get("semester"), row.get("session_label"))
