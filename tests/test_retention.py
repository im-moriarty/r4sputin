"""Tests for the retention rules. Run from the project folder: python -m unittest tests/test_retention.py"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import retention  # noqa: E402


def row(i, client, kind, day):
    name = "20261201_000000_db.sql.gz" if kind == "db" else "20261201_000000_uploads.tar.gz"
    return {
        "id": i,
        "client_id": client,
        "filename": name,
        "drive_file_id": f"drive-{i}",
        "created_at": f"2026-12-{day:02d} 03:00:00",
    }


class SelectPrune(unittest.TestCase):
    def test_keeps_newest_db_and_files_per_client(self):
        rows = [row(i, 1, "db", i) for i in range(1, 11)]  # 10 daily db backups
        rows += [row(100 + i, 1, "files", i * 7) for i in range(1, 7)]  # 6 weekly uploads
        pruned = {r["id"] for r in retention.select_prune(rows)}
        self.assertEqual(pruned, {1, 2, 3}  | {101, 102})  # keep 7 db (ids 4..10), 4 files (103..106)

    def test_clients_are_independent(self):
        rows = [row(i, 1, "db", i) for i in range(1, 9)] + [row(20 + i, 2, "db", i) for i in range(1, 4)]
        pruned = {r["id"] for r in retention.select_prune(rows)}
        self.assertEqual(pruned, {1})

    def test_unknown_names_and_missing_drive_ids_are_never_touched(self):
        odd = {"id": 50, "client_id": 1, "filename": "backup-simulado.zip", "drive_file_id": "x", "created_at": "2020-01-01"}
        no_id = row(51, 1, "db", 1)
        no_id["drive_file_id"] = None
        self.assertEqual(retention.select_prune([odd, no_id]), [])

    def test_newest_is_always_kept(self):
        rows = [row(i, 1, "db", i) for i in range(1, 3)]
        self.assertEqual(retention.select_prune(rows, keep_db=0), [rows[0]])


class ApplyPath(unittest.TestCase):
    """Runs the real DB code on a temporary database, with a fake Drive service."""

    def setUp(self):
        import tempfile
        import database

        self.tmp = tempfile.mkdtemp()
        self.old_path = database.DB_PATH
        database.DB_PATH = os.path.join(self.tmp, "test.db")
        database.init_db()
        with database.get_connection() as conn:
            conn.execute("INSERT INTO clients (id, name, api_key) VALUES (1, 'Teste', 'k1')")
            for i in range(1, 10):
                conn.execute(
                    "INSERT INTO backups (client_id, filename, size_bytes, status, drive_file_id, created_at) "
                    "VALUES (1, ?, 10, 'uploaded', ?, ?)",
                    (f"2026120{i}_000000_db.sql.gz", f"drive-{i}", f"2026-12-0{i} 03:00:00"),
                )
            conn.commit()
        self.database = database

    def tearDown(self):
        self.database.DB_PATH = self.old_path

    def test_trashes_old_rows_and_marks_them(self):
        from database import get_connection

        with get_connection() as conn:
            rows = retention.load_uploaded_rows(conn)
        to_prune = retention.select_prune(rows)
        self.assertEqual(len(to_prune), 2)  # 9 db backups, keep 7

        calls = []

        class FakeFiles:
            def update(self, fileId, body, fields):
                calls.append((fileId, body))
                return self

            def execute(self):
                return {"id": "ok"}

        class FakeService:
            def files(self):
                return FakeFiles()

        for r in to_prune:
            self.assertEqual(retention.trash_in_drive(FakeService(), r["drive_file_id"]), "trashed")
            with get_connection() as conn:
                conn.execute("UPDATE backups SET status = 'pruned' WHERE id = ?", (r["id"],))
                conn.commit()

        self.assertEqual({c[0] for c in calls}, {r["drive_file_id"] for r in to_prune})
        self.assertTrue(all(c[1] == {"trashed": True} for c in calls))
        with get_connection() as conn:
            left = conn.execute("SELECT COUNT(*) FROM backups WHERE status = 'uploaded'").fetchone()[0]
        self.assertEqual(left, 7)


if __name__ == "__main__":
    unittest.main()
