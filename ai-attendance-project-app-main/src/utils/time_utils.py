"""
Small timezone helper. attendance_logs.timestamp is a Postgres
`timestamp with time zone` column, so writing a naive datetime string
(no offset) lets Postgres assume whatever the session timezone is —
which can silently shift the date near midnight. Always write with an
explicit offset instead.
"""

from datetime import datetime, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30))


def now_ist():
    """Current time as a timezone-aware datetime in IST."""
    return datetime.now(IST)


def now_ist_isoformat():
    """Current time as an ISO 8601 string with the +05:30 offset, ready to store."""
    return now_ist().isoformat()


def date_from_timestamp_str(timestamp_str):
    """Extracts just the date (YYYY-MM-DD) from a stored timestamp string."""
    return timestamp_str.split("T")[0]
