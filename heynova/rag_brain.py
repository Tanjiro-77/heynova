"""Local Second-Brain Semantic RAG search over PC files, Notes, Memories, History & Clipboard."""

from __future__ import annotations

import hashlib
import re
import sqlite3
import time
import xml.etree.ElementTree as ET
import zipfile
from contextlib import contextmanager
from pathlib import Path

import numpy as np

from heynova.config import get_data_dir
from heynova.llm import LocalLLM
from heynova.storage import LocalStore

_DIM = 256
_INDEX_EXTS = {
    ".txt", ".md", ".py", ".js", ".ts", ".tsx", ".jsx", ".json", ".yaml", ".yml",
    ".csv", ".log", ".html", ".htm", ".css", ".sql", ".ps1", ".sh", ".docx",
    ".xlsx", ".pptx", ".pdf",
}
_SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build", ".next"}


def embed_text(text: str, dim: int = _DIM) -> np.ndarray:
    """Compute a fast, deterministic L2-normalized hybrid word + trigram vector locally."""
    vec = np.zeros(dim, dtype=np.float32)
    clean = re.sub(r"\s+", " ", text.lower()).strip()
    if not clean:
        return vec

    words = re.findall(r"[a-z0-9_]{2,}", clean)
    for w in words:
        h = int.from_bytes(hashlib.blake2b(w.encode("utf-8"), digest_size=4).digest(), "little")
        idx = h % dim
        sign = 1.0 if ((h >> 8) & 1) == 0 else -1.0
        vec[idx] += sign * 1.4

    padded = f" {clean[:2000]} "
    for i in range(max(0, len(padded) - 2)):
        tri = padded[i : i + 3]
        h = int.from_bytes(hashlib.blake2b(tri.encode("utf-8"), digest_size=4).digest(), "little")
        idx = h % dim
        sign = 1.0 if ((h >> 9) & 1) == 0 else -1.0
        vec[idx] += sign * 0.45

    norm = float(np.linalg.norm(vec))
    if norm > 1e-8:
        vec /= norm
    return vec


def _extract_file_text(path: Path, max_chars: int = 24000) -> str:
    ext = path.suffix.lower()
    try:
        if ext == ".docx":
            with zipfile.ZipFile(path) as zf:
                xml_bytes = zf.read("word/document.xml")
            root = ET.fromstring(xml_bytes)
            paras = ["".join(el.itertext()) for el in root.iter() if el.tag.endswith("}p")]
            return "\n".join(p for p in paras if p.strip())[:max_chars]

        if ext == ".pptx":
            from pptx import Presentation

            prs = Presentation(str(path))
            texts: list[str] = []
            for idx, slide in enumerate(prs.slides, start=1):
                parts = [sh.text.strip() for sh in slide.shapes if getattr(sh, "has_text_frame", False) and sh.text.strip()]
                if parts:
                    texts.append(f"Slide {idx}: " + " | ".join(parts))
            return "\n".join(texts)[:max_chars]

        if ext == ".xlsx":
            import openpyxl

            wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
            lines: list[str] = []
            for sheet in wb.sheetnames[:6]:
                ws = wb[sheet]
                lines.append(f"[Sheet: {sheet}]")
                for r_i, row in enumerate(ws.iter_rows(values_only=True)):
                    if r_i >= 120:
                        break
                    vals = [str(v) for v in row if v is not None]
                    if vals:
                        lines.append(" | ".join(vals))
            return "\n".join(lines)[:max_chars]

        if ext == ".pdf":
            try:
                from PySide6.QtPdf import QPdfDocument

                doc = QPdfDocument()
                if doc.load(str(path)) == QPdfDocument.Error.None_:
                    pages = [doc.getAllText(i).text() for i in range(min(30, doc.pageCount()))]
                    joined = "\n".join(p for p in pages if p.strip())
                    if joined.strip():
                        return joined[:max_chars]
            except Exception:
                pass
            raw = path.read_bytes()[:400000].decode("latin-1", errors="ignore")
            chunks = re.findall(r"\(([A-Za-z0-9 ,.;:!?@#$%&*+/_-]{4,})\)", raw)
            return " ".join(chunks)[:max_chars]

        return path.read_text(encoding="utf-8", errors="ignore")[:max_chars]
    except Exception:
        return ""


def _chunk_text(text: str, chunk_size: int = 750, overlap: int = 120) -> list[str]:
    clean = text.strip()
    if not clean:
        return []
    if len(clean) <= chunk_size:
        return [clean]
    out: list[str] = []
    pos = 0
    while pos < len(clean):
        piece = clean[pos : pos + chunk_size].strip()
        if piece:
            out.append(piece)
        pos += max(120, chunk_size - overlap)
    return out[:24]


class SemanticBrain:
    """SQLite-backed semantic + keyword RAG engine across personal files & HeyNova store."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or (get_data_dir() / "second_brain.db")
        self._init_schema()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS rag_chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_kind TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    title TEXT NOT NULL,
                    mtime REAL NOT NULL DEFAULT 0,
                    chunk_text TEXT NOT NULL,
                    vec BLOB NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rag_ref ON rag_chunks(source_ref);
                """
            )

    def stats(self) -> dict[str, int]:
        with self._connect() as conn:
            total = int(conn.execute("SELECT COUNT(*) FROM rag_chunks").fetchone()[0])
            sources = int(conn.execute("SELECT COUNT(DISTINCT source_ref) FROM rag_chunks").fetchone()[0])
        return {"chunks": total, "sources": sources}

    def index_folders(self, folders: list[str | Path], max_files: int = 400) -> dict[str, object]:
        indexed_files = 0
        indexed_chunks = 0
        for raw_f in folders:
            folder_str = str(raw_f).strip()
            low = folder_str.lower()
            if low == "desktop":
                root = Path.home() / "Desktop"
            elif low == "documents":
                root = Path.home() / "Documents"
            elif low == "downloads":
                root = Path.home() / "Downloads"
            else:
                root = Path(folder_str).expanduser()
            if not root.is_dir():
                continue

            for p in root.rglob("*"):
                if indexed_files >= max_files:
                    break
                if any(part in _SKIP_DIRS for part in p.parts):
                    continue
                if not p.is_file() or p.suffix.lower() not in _INDEX_EXTS:
                    continue
                try:
                    st = p.stat()
                    if st.st_size > 15 * 1024 * 1024:
                        continue
                except OSError:
                    continue

                ref = str(p.resolve())
                with self._connect() as conn:
                    existing = conn.execute(
                        "SELECT mtime FROM rag_chunks WHERE source_ref = ? LIMIT 1", (ref,)
                    ).fetchone()
                    if existing and abs(float(existing["mtime"]) - st.st_mtime) < 0.5:
                        continue

                txt = _extract_file_text(p)
                if not txt.strip():
                    continue
                chunks = _chunk_text(f"{p.name}\n{txt}")
                with self._connect() as conn:
                    conn.execute("DELETE FROM rag_chunks WHERE source_ref = ?", (ref,))
                    for ch in chunks:
                        vec = embed_text(ch)
                        conn.execute(
                            "INSERT INTO rag_chunks (source_kind, source_ref, title, mtime, chunk_text, vec) "
                            "VALUES (?, ?, ?, ?, ?, ?)",
                            ("file", ref, p.name, st.st_mtime, ch, vec.tobytes()),
                        )
                        indexed_chunks += 1
                indexed_files += 1

        return {"ok": True, "indexed_files": indexed_files, "indexed_chunks": indexed_chunks, **self.stats()}

    def sync_store(self, store: LocalStore) -> int:
        """Index Notes, Memories, History, and Clipboard entries into Second Brain."""
        items: list[tuple[str, str, str, str]] = []
        for n in store.list_notes():
            items.append(("note", f"note:{n.id}", f"Note #{n.id}", n.content))
        for m in store.list_memories(limit=200):
            items.append(("memory", f"memory:{m.id}", f"Memory #{m.id}", m.fact))
        for c in store.list_clipboard_history(30):
            items.append(("clipboard", f"clip:{c['id']}", "Clipboard item", str(c["text"])))
        for h in store.recent_history(40):
            items.append(("history", f"hist:{h['id']}", "Past chat", f"User: {h['user_text']}\nNova: {h['reply_text']}"))

        added = 0
        with self._connect() as conn:
            conn.execute("DELETE FROM rag_chunks WHERE source_kind IN ('note', 'memory', 'clipboard', 'history')")
            now = time.time()
            for kind, ref, title, content in items:
                for ch in _chunk_text(content):
                    vec = embed_text(ch)
                    conn.execute(
                        "INSERT INTO rag_chunks (source_kind, source_ref, title, mtime, chunk_text, vec) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        (kind, ref, title, now, ch, vec.tobytes()),
                    )
                    added += 1
        return added

    def search(self, query: str, top_k: int = 6) -> list[dict[str, object]]:
        q = query.strip()
        if not q:
            return []
        q_vec = embed_text(q)
        q_terms = set(re.findall(r"[a-z0-9_]{2,}", q.lower()))

        with self._connect() as conn:
            rows = conn.execute(
                "SELECT source_kind, source_ref, title, chunk_text, vec FROM rag_chunks"
            ).fetchall()

        scored: list[tuple[float, dict[str, object]]] = []
        for r in rows:
            v = np.frombuffer(r["vec"], dtype=np.float32)
            if v.shape[0] != _DIM:
                continue
            cos = float(np.dot(q_vec, v))
            txt_low = str(r["chunk_text"]).lower()
            title_low = str(r["title"]).lower()
            lex = 0.0
            if q_terms:
                hits = sum(1 for t in q_terms if t in txt_low or t in title_low)
                lex = (hits / len(q_terms)) * 0.45
            score = cos + lex
            if score > 0.14:
                scored.append(
                    (
                        score,
                        {
                            "score": round(score, 3),
                            "kind": str(r["source_kind"]),
                            "source": str(r["source_ref"]),
                            "title": str(r["title"]),
                            "excerpt": str(r["chunk_text"])[:500],
                        },
                    )
                )
        scored.sort(key=lambda x: x[0], reverse=True)
        return [item for _, item in scored[:top_k]]

    def ask(self, llm: LocalLLM, query: str, store: LocalStore | None = None, top_k: int = 5) -> dict[str, object]:
        if store is not None:
            self.sync_store(store)
        hits = self.search(query, top_k=top_k)
        if not hits:
            return {
                "ok": False,
                "hits": [],
                "answer": "No matching notes, memories, or indexed files found. Try indexing Documents or Desktop first.",
            }
        ctx = "\n\n".join(
            f"[{i + 1}] ({h['kind']} • {h['title']} | {h['source']}):\n{h['excerpt']}"
            for i, h in enumerate(hits)
        )
        ans = llm.chat(
            system_prompt=(
                "Answer the user's question accurately using ONLY the cited personal knowledge excerpts below. "
                "Mention the matching filename or source title clearly."
            ),
            user_prompt=f"Question: {query}\n\nPersonal Knowledge Excerpts:\n{ctx}",
            max_tokens=320,
        )
        return {
            "ok": True,
            "hits": hits,
            "answer": ans or hits[0]["excerpt"],
        }


_DEFAULT_BRAIN: SemanticBrain | None = None


def get_semantic_brain() -> SemanticBrain:
    global _DEFAULT_BRAIN
    if _DEFAULT_BRAIN is None:
        _DEFAULT_BRAIN = SemanticBrain()
    return _DEFAULT_BRAIN
