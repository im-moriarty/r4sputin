"""
Retention for backups the R4sputin server uploaded to Google Drive.

Keeps, per client:
- the newest KEEP_DB database backups (files named *_db.sql.gz)
- the newest KEEP_FILES uploads archives (files named *_uploads.tar.gz)

Only rows in the backups table with status 'uploaded' and a drive_file_id are
considered. The Drive folder is never listed to decide what to delete. Files
are moved to the Drive trash (not deleted for good), so they can be restored
for 30 days. Dry run by default: nothing changes unless --apply is given.

Usage (from the project folder, venv active):
    python retention.py              # dry run: shows what would be trashed
    python retention.py --apply      # trashes the old files and marks the rows
"""
import argparse
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import get_connection, init_db  # noqa: E402

KEEP_DB = 7
KEEP_FILES = 4
DB_SUFFIX = "_db.sql.gz"
FILES_SUFFIX = "_uploads.tar.gz"


def kind_of(filename):
    """'db', 'files', or None for names this script does not own."""
    if filename.endswith(DB_SUFFIX):
        return "db"
    if filename.endswith(FILES_SUFFIX):
        return "files"
    return None


def select_prune(rows, keep_db=KEEP_DB, keep_files=KEEP_FILES):
    """
    rows: dicts with id, client_id, filename, drive_file_id, created_at.
    Returns the rows to trash. Newest first within each client and kind is kept.
    """
    groups = defaultdict(list)
    for row in rows:
        kind = kind_of(row["filename"])
        if kind is None or not row["drive_file_id"]:
            continue
        groups[(row["client_id"], kind)].append(row)

    to_prune = []
    for (client_id, kind), items in groups.items():
        items.sort(key=lambda r: (r["created_at"], r["id"]), reverse=True)
        keep = keep_db if kind == "db" else keep_files
        # Never keep fewer than one row, and never touch the newest ones.
        keep = max(keep, 1)
        to_prune.extend(items[keep:])
    return to_prune


def load_uploaded_rows(conn):
    cursor = conn.execute(
        "SELECT id, client_id, filename, drive_file_id, created_at "
        "FROM backups WHERE status = 'uploaded' AND drive_file_id IS NOT NULL"
    )
    return [dict(r) for r in cursor.fetchall()]


def trash_in_drive(service, file_id):
    """Move one file to the Drive trash. Returns 'trashed' or 'missing'."""
    try:
        service.files().update(fileId=file_id, body={"trashed": True}, fields="id").execute()
        return "trashed"
    except Exception as error:
        # Drive answers 404 when the file is already gone; anything else is a real error.
        status = getattr(getattr(error, "resp", None), "status", None)
        if status == 404:
            return "missing"
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="trash the old files (default: dry run)")
    parser.add_argument("--max", type=int, default=200, help="most files to trash in one run")
    args = parser.parse_args()

    init_db()
    with get_connection() as conn:
        rows = load_uploaded_rows(conn)
    to_prune = select_prune(rows)

    print(f"Mode: {'APPLY' if args.apply else 'DRY RUN'}")
    print(f"Uploaded rows: {len(rows)}; to trash: {len(to_prune)}")
    per_client = defaultdict(int)
    for row in to_prune:
        per_client[(row["client_id"], kind_of(row["filename"]))] += 1
    for (client_id, kind), count in sorted(per_client.items()):
        print(f"  client {client_id} {kind}: {count}")

    if not args.apply:
        print("Dry run: nothing changed. Run with --apply to trash these files.")
        return

    if len(to_prune) > args.max:
        print(f"Refusing: {len(to_prune)} files is more than --max {args.max}. Raise --max on purpose.")
        sys.exit(1)

    from drive_service import _get_drive_service

    service = _get_drive_service()
    failures = 0
    for row in to_prune:
        try:
            outcome = trash_in_drive(service, row["drive_file_id"])
            with get_connection() as conn:
                conn.execute(
                    "UPDATE backups SET status = 'pruned' WHERE id = ?", (row["id"],)
                )
                conn.commit()
            print(f"  row {row['id']}: {outcome}")
        except Exception as error:  # keep going; the row stays 'uploaded' and is retried next run
            failures += 1
            print(f"  row {row['id']}: FAILED ({str(error)[:160]})")
    print(f"Done. {failures} failure(s).")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
