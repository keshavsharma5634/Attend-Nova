"""Measures how fast the Supabase database answers. Run from the project root: python scripts/db_speed.py"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.database.config import supabase as client

print("Small query, 8 times in a row:")
for i in range(8):
    start = time.perf_counter()
    client.table("students").select("student_id").limit(1).execute()
    print(f"  {i + 1}: {time.perf_counter() - start:.2f}s")

for table in ("subjects", "subject_students", "attendance_logs", "teachers", "students"):
    start = time.perf_counter()
    rows = client.table(table).select("*").limit(1000).execute().data
    print(f"{table}: {len(rows)} rows, {time.perf_counter() - start:.2f}s")
