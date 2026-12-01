"""
Creates the single admin account (or resets its password).

Run from the project root:
    python scripts/create_admin.py

It reads SUPABASE_URL and SUPABASE_KEY from .streamlit/secrets.toml and asks for
the username and password in the terminal. Nothing is printed or stored in plain text.
"""

import getpass
import sys
import tomllib
from pathlib import Path

import bcrypt
from supabase import create_client


def main():
    secrets_path = Path(".streamlit/secrets.toml")
    if not secrets_path.exists():
        sys.exit("Run this from the project root (could not find .streamlit/secrets.toml).")
    secrets = tomllib.loads(secrets_path.read_text(encoding="utf-8"))
    client = create_client(secrets["SUPABASE_URL"], secrets["SUPABASE_KEY"])

    existing = client.table("admins").select("admin_id, username").execute().data
    if existing:
        print(f"An admin already exists: {existing[0]['username']}")
        if input("Reset this admin's password? (yes/no): ").strip().lower() != "yes":
            return
        username = existing[0]["username"]
    else:
        username = input("Choose an admin username: ").strip()
        if len(username) < 3:
            sys.exit("Username must have at least 3 characters.")

    password = getpass.getpass("Choose a password (min 8 characters): ")
    if len(password) < 8:
        sys.exit("Password must have at least 8 characters.")
    if password != getpass.getpass("Repeat the password: "):
        sys.exit("The passwords do not match.")

    hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
    if existing:
        client.table("admins").update({"password_hash": hashed, "failed_attempts": 0, "locked_until": None}).eq("username", username).execute()
        print("Password updated.")
    else:
        client.table("admins").insert({"username": username, "name": "Administrator", "password_hash": hashed}).execute()
        print("Admin created. You can now log in from the Admin card on the home page.")


if __name__ == "__main__":
    main()
