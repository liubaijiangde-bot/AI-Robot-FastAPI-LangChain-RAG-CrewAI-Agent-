"""轻量知识库目录：保存名称、描述和当前选中知识库。"""
import json
import threading
import time
import uuid
from pathlib import Path


class KnowledgeBaseCatalog:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        self._items = self._load()
        if not self._items:
            self._items = [{"id": uuid.uuid4().hex, "name": "默认知识库",
                            "description": "系统默认知识库", "created_at": time.time(),
                            "updated_at": time.time(), "chunk_count": 0}]
            self.active_id = self._items[0]["id"]
            self._save()
        else:
            self.active_id = self._items[0].get("id")

    def _load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data.get("items", [])
        except (FileNotFoundError, json.JSONDecodeError):
            return []

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"items": self._items}, ensure_ascii=False, indent=2), encoding="utf-8")

    def list(self):
        with self._lock:
            return [dict(x, active=x["id"] == self.active_id) for x in self._items]

    def get(self, kb_id):
        return next((x for x in self.list() if x["id"] == kb_id), None)

    def create(self, name, description=""):
        with self._lock:
            if any(x["name"] == name for x in self._items):
                raise ValueError("知识库名称已存在")
            item = {"id": uuid.uuid4().hex, "name": name, "description": description,
                    "created_at": time.time(), "updated_at": time.time(), "chunk_count": 0}
            self._items.append(item); self._save()
            return dict(item, active=False)

    def update(self, kb_id, name, description):
        with self._lock:
            item = next((x for x in self._items if x["id"] == kb_id), None)
            if not item: return None
            if any(x["id"] != kb_id and x["name"] == name for x in self._items):
                raise ValueError("知识库名称已存在")
            item.update(name=name, description=description, updated_at=time.time()); self._save()
            return dict(item, active=kb_id == self.active_id)

    def delete(self, kb_id):
        with self._lock:
            if len(self._items) <= 1: raise ValueError("至少保留一个知识库")
            if not any(x["id"] == kb_id for x in self._items): return False
            self._items = [x for x in self._items if x["id"] != kb_id]
            if self.active_id == kb_id: self.active_id = self._items[0]["id"]
            self._save(); return True

    def select(self, kb_id):
        if not any(x["id"] == kb_id for x in self._items): return None
        self.active_id = kb_id
        return self.get(kb_id)

    def set_chunks(self, count):
        item = next((x for x in self._items if x["id"] == self.active_id), None)
        if item:
            item["chunk_count"] = count; item["updated_at"] = time.time(); self._save()

catalog = KnowledgeBaseCatalog(Path(__file__).resolve().parents[2] / "data" / "knowledge_bases.json")
