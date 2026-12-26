#!/usr/bin/env python3
"""Create the "Backups" folder for each client, share it, and link it in the database.

Run on the VM, from the project folder, with the venv active:

    python scripts/setup_client_folders.py clients.csv           # dry run: reads only
    python scripts/setup_client_folders.py clients.csv --apply   # makes the changes

CSV file (header required, UTF-8):

    client_name,parent_folder_id,share_with
    Ana Costa,,mylene@example.com;priscila@example.com

- parent_folder_id: optional. The Drive ID of the client's folder (the part of
  the URL after /folders/). If empty, the script finds a folder named
  "NNN - <business name>" and stops with FAIL when there is no match or more than one.
- extra_folder_ids: optional. Other folders of the same client (Drive IDs,
  separated by ';'). Each one gets a shortcut named Backups that points to the
  main Backups folder. Only list folders that clearly belong to this client.
- share_with: emails separated by ';' that get writer access to Backups.

Idempotent: reuses an existing Backups folder, skips emails already shared, and
updates the client row instead of creating a duplicate. API keys are never printed.
"""
import argparse
import csv
import os
import re
import secrets
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import get_connection, init_db  # noqa: E402
from drive_service import _get_drive_service  # noqa: E402

FOLDER_MIME = "application/vnd.google-apps.folder"
SHORTCUT_MIME = "application/vnd.google-apps.shortcut"
BACKUP_NAME = "Backups"
ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")


def norm(text):
    """Lower case, no accents, single spaces: for comparing names."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(text.casefold().split())


def business_part(name):
    """'Buffet Gabilu Kids - Leani Romero' -> 'Buffet Gabilu Kids'."""
    return re.split(r"\s[\u2013-]\s", name, maxsplit=1)[0].strip()


def find_client_folders(service, name):
    """Client folders in Drive whose name, without the 'NNN - ' prefix, matches the client."""
    part = business_part(name)
    safe = part.replace("\\", "\\\\").replace("'", "\\'")
    query = f"name contains '{safe}' and mimeType = '{FOLDER_MIME}' and trashed = false"
    found, page_token = [], None
    while True:
        result = service.files().list(
            q=query, fields="nextPageToken, files(id, name)", pageSize=100, pageToken=page_token
        ).execute()
        found.extend(result.get("files", []))
        page_token = result.get("nextPageToken")
        if not page_token:
            break
    matches = []
    for f in found:
        m = re.match(r"^\s*\d+\s*-\s*(.+)$", f["name"])
        candidate = m.group(1) if m else f["name"]
        if norm(candidate) == norm(part):
            matches.append(f)
    return matches


def find_backups_folders(service, parent_id):
    """Return the Backups folders that already exist inside parent_id."""
    query = (
        f"'{parent_id}' in parents and name = '{BACKUP_NAME}' "
        f"and mimeType = '{FOLDER_MIME}' and trashed = false"
    )
    result = service.files().list(q=query, fields="files(id, name)", pageSize=10).execute()
    return result.get("files", [])


def create_backups_folder(service, parent_id, limited=True):
    """Create Backups inside parent_id. limited=False keeps the parent's access (inherits)."""
    folder = service.files().create(
        body={"name": BACKUP_NAME, "mimeType": FOLDER_MIME, "parents": [parent_id]},
        fields="id",
    ).execute()
    folder_id = folder["id"]
    if limited:
        service.files().update(
            fileId=folder_id,
            body={"inheritedPermissionsDisabled": True},
            fields="id",
        ).execute()
    return folder_id


def ensure_shortcut(service, extra_id, target_id, apply):
    """Put a 'Backups' shortcut in extra_id pointing to target_id. Idempotent."""
    query = f"'{extra_id}' in parents and name = '{BACKUP_NAME}' and trashed = false"
    existing = service.files().list(q=query, fields="files(id)").execute().get("files", [])
    if existing:
        return "shortcut already there"
    if not apply or target_id is None:
        return "shortcut would be added"
    service.files().create(
        body={
            "name": BACKUP_NAME,
            "mimeType": SHORTCUT_MIME,
            "parents": [extra_id],
            "shortcutDetails": {"targetId": target_id},
        },
        fields="id",
    ).execute()
    return "shortcut added"


def shared_emails(service, file_id):
    """Emails with direct access to the folder (not only inherited from a parent), in lower case."""
    result = service.permissions().list(
        fileId=file_id,
        fields="permissions(emailAddress, role, type, permissionDetails(inherited))",
    ).execute()
    direct = set()
    for p in result.get("permissions", []):
        if not p.get("emailAddress"):
            continue
        details = p.get("permissionDetails") or []
        # Skip permissions that only come from the parent folder.
        if details and all(d.get("inherited") for d in details):
            continue
        direct.add(p["emailAddress"].lower())
    return direct


def ensure_limited_access(service, folder_id, apply, limited=True):
    """Set the folder to limited access (limited=True) or to inherit the parent's access."""
    want = bool(limited)
    meta = service.files().get(fileId=folder_id, fields="inheritedPermissionsDisabled").execute()
    if bool(meta.get("inheritedPermissionsDisabled")) == want:
        return "access mode already right"
    label = "limited" if want else "inherited"
    if not apply:
        return f"access would be set to {label}"
    service.files().update(
        fileId=folder_id, body={"inheritedPermissionsDisabled": want}, fields="id"
    ).execute()
    return f"access set to {label}"


def share_with(service, file_id, email):
    """Give one person writer access, without the Google notification email."""
    service.permissions().create(
        fileId=file_id,
        body={"type": "user", "role": "writer", "emailAddress": email},
        sendNotificationEmail=False,
        fields="id",
    ).execute()


def link_client(name, folder_id):
    """Set drive_folder_id on the client row, creating the row if needed. Returns a short status."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id FROM clients WHERE name = ?", (name,)
        ).fetchone()
        if row:
            conn.execute(
                "UPDATE clients SET drive_folder_id = ? WHERE id = ?",
                (folder_id, row["id"]),
            )
            conn.commit()
            return f"client id {row['id']} updated"
        cursor = conn.execute(
            "INSERT INTO clients (name, api_key, drive_folder_id) VALUES (?, ?, ?)",
            (name, secrets.token_urlsafe(32), folder_id),
        )
        conn.commit()
        return f"client id {cursor.lastrowid} created (key stored, not printed)"


def process_row(service, row, apply, skip_share=False, inherit=False):
    name = row["client_name"].strip()
    parent_id = (row.get("parent_folder_id") or "").strip()
    emails = [e.strip().lower() for e in (row.get("share_with") or "").split(";") if e.strip()]
    extras = [x.strip() for x in (row.get("extra_folder_ids") or "").split(";") if x.strip()]
    for extra in extras:
        if not ID_PATTERN.match(extra):
            raise ValueError(f"extra_folder_ids has a value that is not a Drive ID: {extra}")

    if not name:
        raise ValueError("client_name is empty")
    if parent_id:
        if not ID_PATTERN.match(parent_id):
            raise ValueError("parent_folder_id is not a Drive ID")
    else:
        matches = find_client_folders(service, name)
        if len(matches) != 1:
            raise ValueError(
                f"found {len(matches)} client folders for this name; "
                "put the folder ID in parent_folder_id"
            )
        parent_id = matches[0]["id"]
        print(f"      matched '{matches[0]['name']}' ({parent_id})")

    existing = find_backups_folders(service, parent_id)
    if len(existing) > 1:
        raise ValueError(f"{len(existing)} Backups folders already exist; fix by hand first")

    if existing:
        folder_id = existing[0]["id"]
        folder_status = "reused"
    else:
        folder_id = None
        folder_status = "would create" if not apply else "created"

    if folder_id is None and apply:
        folder_id = create_backups_folder(service, parent_id, limited=not inherit)

    if folder_id is None:
        print(f"PLAN  {name}: {folder_status} Backups in {parent_id}; share with {len(emails)}")
        for extra in extras:
            print(f"      shortcut would be added in {extra}")
        return

    access_note = (
        ensure_limited_access(service, folder_id, apply, limited=not inherit)
        if existing
        else ("inherits parent access" if inherit else "limited access set at creation")
    )

    already = shared_emails(service, folder_id) if apply else set()
    to_add = [e for e in emails if e not in already]
    failed_shares = []
    if skip_share:
        to_add = []  # backups do not need the share; only the owner account writes
    for email in to_add:
        if apply:
            try:
                share_with(service, folder_id, email)
            except Exception as error:  # one refused email must not block the others
                failed_shares.append(f"{email} ({str(error)[:600]})")

    if failed_shares:
        # Do not link the database or add shortcuts until every share works.
        # Re-running the script later picks up where this stopped.
        print(f"PARTIAL {name}: Backups {folder_status} ({folder_id}), but these shares failed:")
        for item in failed_shares:
            print(f"      {item}")
        raise RuntimeError("some shares were refused; database not linked")

    shortcut_notes = [
        ensure_shortcut(service, extra, folder_id, apply) for extra in extras
    ]

    db_status = link_client(name, folder_id) if apply else "database not changed (dry run)"

    if apply:
        meta = service.files().get(
            fileId=folder_id, fields="inheritedPermissionsDisabled"
        ).execute()
        # Limited mode expects inheritedPermissionsDisabled=True; inherit mode expects False.
        wanted = not inherit
        inherit_ok = "as expected" if bool(meta.get("inheritedPermissionsDisabled")) == wanted else "NO, check by hand"
    else:
        inherit_ok = "not checked (dry run)"

    print(
        f"OK    {name}: Backups {folder_status} ({folder_id}), "
        f"shared with {len(to_add)} new, {access_note}, check: {inherit_ok}, {db_status}"
    )
    for note in shortcut_notes:
        print(f"      {note}")


STOPWORDS = {
    "ltda", "epp", "eireli", "contabil", "contábil", "comercio", "comércio",
    "servicos", "serviços", "solucoes", "soluções", "projetos", "projeto",
    "engenharia", "tecnologia", "inovacao", "inovação", "consultoria",
    "automacao", "automação", "producoes", "produções", "sistemas", "instituto",
    "gerenciamento", "recursos", "produtos", "eletronicos", "eletrônicos",
}


def list_candidates(service, name):
    """Folders whose name shares a distinctive word with the client name. Read only."""
    words = [w for w in re.findall(r"[A-Za-zÀ-ÿ]+", business_part(name)) if len(w) >= 5 and norm(w) not in STOPWORDS]
    seen = {}
    for word in words:
        safe = word.replace("\\", "\\\\").replace("'", "\\'")
        query = f"name contains '{safe}' and mimeType = '{FOLDER_MIME}' and trashed = false"
        result = service.files().list(q=query, fields="files(id, name)", pageSize=20).execute()
        for f in result.get("files", []):
            seen[f["id"]] = f["name"]
    return seen


def list_backups(service, csv_file):
    """Read only: show the Backups folders under each parent in the CSV, with owner and item count."""
    with open(csv_file, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            parent_id = (row.get("parent_folder_id") or "").strip()
            if not parent_id or not ID_PATTERN.match(parent_id):
                continue
            name = (row.get("client_name") or "").strip()
            query = (
                f"'{parent_id}' in parents and name = '{BACKUP_NAME}' "
                f"and mimeType = '{FOLDER_MIME}' and trashed = false"
            )
            found = service.files().list(q=query, fields="files(id, owners(emailAddress))").execute().get("files", [])
            for folder in found:
                inside = service.files().list(
                    q=f"'{folder['id']}' in parents and trashed = false", fields="files(id)", pageSize=5
                ).execute().get("files", [])
                owner = ", ".join(o.get("emailAddress", "?") for o in folder.get("owners", []))
                people = sorted(shared_emails(service, folder["id"]))
                print(
                    f"{name}: {folder['id']} owner={owner} items={'some' if inside else 'empty'} "
                    f"direct access={', '.join(people) or 'none'}"
                )


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("csv_file")
    parser.add_argument("--apply", action="store_true", help="make the changes (default: dry run)")
    parser.add_argument(
        "--candidates", action="store_true",
        help="read only: for each client, list folders with a similar name, to pick IDs",
    )
    parser.add_argument(
        "--inherit", action="store_true",
        help="Backups inherit the client folder's access (no limit); pair with --skip-share",
    )
    parser.add_argument(
        "--skip-share", action="store_true",
        help="do not share Backups folders; still create them, link the database and add shortcuts",
    )
    parser.add_argument(
        "--list-backups", action="store_true",
        help="read only: list existing Backups folders under each parent, with owner and contents",
    )
    args = parser.parse_args()

    if args.list_backups:
        list_backups(_get_drive_service(), args.csv_file)
        return

    if args.candidates:
        service = _get_drive_service()
        with open(args.csv_file, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                name = (row.get("client_name") or "").strip()
                if not name:
                    continue
                found = list_candidates(service, name)
                print(f"{name}")
                for folder_id, folder_name in list(found.items())[:8]:
                    print(f"    {folder_id}  {folder_name}")
        return

    mode = "APPLY" if args.apply else "DRY RUN"
    print(f"Mode: {mode}")

    init_db()
    service = _get_drive_service()

    failures = 0
    with open(args.csv_file, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            name = (row.get("client_name") or "(no name)").strip()
            try:
                process_row(service, row, args.apply, skip_share=args.skip_share, inherit=args.inherit)
            except Exception as error:  # keep going with the other clients
                failures += 1
                print(f"FAIL  {name}: {error}")

    print(f"Done. {failures} failure(s).")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
