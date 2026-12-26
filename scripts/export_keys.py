#!/usr/bin/env python3
"""Writes each client's API key to its own file, so the hosting account can install it.

Run on the R4sputin server, from the project folder, with the venv active:

    python scripts/export_keys.py OUTPUT_DIR 3 4 5      # only these client IDs
    python scripts/export_keys.py OUTPUT_DIR --all      # every active client

Files are named ID.key with permission 600. The script prints only IDs and
names, never a key.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import get_connection, init_db  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("output_dir")
    parser.add_argument("ids", nargs="*", type=int)
    parser.add_argument("--all", action="store_true", help="export every active client")
    args = parser.parse_args()

    if not args.all and not args.ids:
        parser.error("give client IDs or --all")

    init_db()
    os.makedirs(args.output_dir, mode=0o700, exist_ok=True)
    with get_connection() as conn:
        if args.all:
            rows = conn.execute("SELECT id, name, api_key FROM clients WHERE active = 1").fetchall()
        else:
            placeholders = ",".join("?" for _ in args.ids)
            rows = conn.execute(
                f"SELECT id, name, api_key FROM clients WHERE id IN ({placeholders})", args.ids
            ).fetchall()

    found = {r["id"] for r in rows}
    for row in rows:
        path = os.path.join(args.output_dir, f"{row['id']}.key")
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(row["api_key"] + "\n")
        print(f"OK  client {row['id']}: {row['name']} -> {path}")
    for missing in sorted(set(args.ids) - found):
        print(f"MISSING client {missing}")


if __name__ == "__main__":
    main()
