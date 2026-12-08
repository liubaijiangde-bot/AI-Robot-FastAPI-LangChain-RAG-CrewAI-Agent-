"""SQLite metadata store for knowledge bases, documents and ingestion jobs."""
import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path


class MetadataStore:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS documents (
              id TEXT PRIMARY KEY, knowledge_base_id TEXT NOT NULL, file_name TEXT NOT NULL,
              path TEXT NOT NULL, file_size INTEGER NOT NULL, sha256 TEXT NOT NULL,
              status TEXT NOT NULL, chunk_count INTEGER DEFAULT 0,
              created_at REAL NOT NULL, updated_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_documents_kb ON documents(knowledge_base_id);
            CREATE TABLE IF NOT EXISTS ingestion_jobs (
              id TEXT PRIMARY KEY, document_id TEXT NOT NULL, knowledge_base_id TEXT NOT NULL,
              status TEXT NOT NULL, progress INTEGER DEFAULT 0, error TEXT DEFAULT '',
              result_json TEXT DEFAULT '{}', created_at REAL NOT NULL, updated_at REAL NOT NULL
            );
            """)

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        return db

    def add_document(self, row):
        with self._lock, self._connect() as db:
            db.execute("INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?,?)", tuple(row.values()))

    def document(self, doc_id):
        with self._connect() as db:
            row = db.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
            return dict(row) if row else None

    def list_documents(self, kb_id):
        with self._connect() as db:
            return [dict(x) for x in db.execute("SELECT * FROM documents WHERE knowledge_base_id=? ORDER BY created_at DESC", (kb_id,))]

    def find_document_by_sha256(self, kb_id: str, sha256: str):
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM documents WHERE knowledge_base_id=? AND sha256=? AND status!='deleted' ORDER BY created_at DESC LIMIT 1",
                (kb_id, sha256),
            ).fetchone()
            return dict(row) if row else None

    def update_document(self, doc_id, **fields):
        fields["updated_at"] = time.time()
        with self._lock, self._connect() as db:
            db.execute(f"UPDATE documents SET {','.join(k+'=?' for k in fields)} WHERE id=?", (*fields.values(), doc_id))

    def delete_documents_for_kb(self, kb_id):
        with self._lock, self._connect() as db:
            rows = db.execute("SELECT path FROM documents WHERE knowledge_base_id=?", (kb_id,)).fetchall()
            db.execute("UPDATE documents SET status='deleted', updated_at=? WHERE knowledge_base_id=?", (time.time(), kb_id))
            return [r["path"] for r in rows]

    def create_job(self, document_id, kb_id):
        job_id = uuid.uuid4().hex; now = time.time()
        with self._lock, self._connect() as db:
            db.execute("INSERT INTO ingestion_jobs VALUES (?,?,?,?,?,?,?,?,?)", (job_id, document_id, kb_id, "queued", 0, "", "{}", now, now))
        return job_id

    def update_job(self, job_id, **fields):
        fields["updated_at"] = time.time()
        if "result" in fields:
            fields["result_json"] = json.dumps(fields.pop("result"), ensure_ascii=False)
        with self._lock, self._connect() as db:
            db.execute(f"UPDATE ingestion_jobs SET {','.join(k+'=?' for k in fields)} WHERE id=?", (*fields.values(), job_id))

    def job(self, job_id):
        with self._connect() as db:
            row = db.execute("SELECT * FROM ingestion_jobs WHERE id=?", (job_id,)).fetchone()
            if not row: return None
            out = dict(row); out["result"] = json.loads(out.pop("result_json") or "{}")
            return out


metadata = MetadataStore(Path(__file__).resolve().parents[2] / "data" / "airobot.sqlite3")
