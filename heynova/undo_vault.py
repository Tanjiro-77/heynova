"""Atomic Undo / Rollback Vault for reversible file edits, batch renames, and folder organization."""

from __future__ import annotations

import json
import shutil
import threading
import time
import uuid
from pathlib import Path

from heynova.config import get_data_dir


class UndoVault:
    """Snapshots modified/moved files so 'Undo what you just did' safely rolls back."""

    MAX_TX = 20

    def __init__(self, vault_dir: Path | None = None) -> None:
        self.vault_dir = vault_dir or (get_data_dir() / "undo_vault")
        self.vault_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _prune_old(self) -> None:
        tx_dirs = sorted(
            [p for p in self.vault_dir.iterdir() if p.is_dir() and (p / "manifest.json").is_file()],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for old in tx_dirs[self.MAX_TX :]:
            shutil.rmtree(old, ignore_errors=True)

    def record_backups(self, action_label: str, paths: list[Path | str]) -> str:
        """Snapshot files before overwriting or deleting them."""
        tx_id = f"{int(time.time() * 1000)}_{uuid.uuid4().hex[:6]}"
        tx_dir = self.vault_dir / tx_id
        with self._lock:
            tx_dir.mkdir(parents=True, exist_ok=True)
            entries: list[dict[str, object]] = []
            for idx, raw_p in enumerate(paths):
                p = Path(raw_p).resolve()
                if p.is_file() and p.stat().st_size <= 25 * 1024 * 1024:
                    bak_name = f"bak_{idx}_{p.name}"
                    shutil.copy2(p, tx_dir / bak_name)
                    entries.append({"kind": "restore", "path": str(p), "existed": True, "backup": bak_name})
                elif not p.exists():
                    entries.append({"kind": "restore", "path": str(p), "existed": False, "backup": ""})
            manifest = {
                "id": tx_id,
                "action": action_label,
                "created_at": time.time(),
                "entries": entries,
            }
            (tx_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
            self._prune_old()
        return tx_id

    def record_moves(self, action_label: str, moves: list[tuple[Path | str, Path | str]]) -> str:
        """Record (src, dst) move/rename pairs so undo moves dst back to src."""
        tx_id = f"{int(time.time() * 1000)}_{uuid.uuid4().hex[:6]}"
        tx_dir = self.vault_dir / tx_id
        with self._lock:
            tx_dir.mkdir(parents=True, exist_ok=True)
            entries = [
                {"kind": "move", "src": str(Path(src).resolve()), "dst": str(Path(dst).resolve())}
                for src, dst in moves
            ]
            manifest = {
                "id": tx_id,
                "action": action_label,
                "created_at": time.time(),
                "entries": entries,
            }
            (tx_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
            self._prune_old()
        return tx_id

    def list_snapshots(self, limit: int = 10) -> list[dict[str, object]]:
        with self._lock:
            tx_dirs = sorted(
                [p for p in self.vault_dir.iterdir() if p.is_dir() and (p / "manifest.json").is_file()],
                key=lambda p: p.name,
                reverse=True,
            )
            out: list[dict[str, object]] = []
            for d in tx_dirs[:limit]:
                try:
                    m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
                    out.append(
                        {
                            "id": m.get("id", d.name),
                            "action": m.get("action", "File operation"),
                            "count": len(m.get("entries") or []),
                            "created_at": m.get("created_at", 0),
                        }
                    )
                except Exception:
                    continue
            return out

    def undo_last(self) -> dict[str, object]:
        """Revert the most recent recorded transaction cleanly."""
        with self._lock:
            tx_dirs = sorted(
                [p for p in self.vault_dir.iterdir() if p.is_dir() and (p / "manifest.json").is_file()],
                key=lambda p: p.name,
                reverse=True,
            )
            if not tx_dirs:
                return {"ok": False, "error": "Undo Vault is empty — nothing recent to revert."}

            tx_dir = tx_dirs[0]
            try:
                manifest = json.loads((tx_dir / "manifest.json").read_text(encoding="utf-8"))
            except Exception as exc:
                return {"ok": False, "error": f"Could not read undo snapshot: {exc}"}

            entries = list(manifest.get("entries") or [])
            reverted = 0
            errors: list[str] = []
            for ent in reversed(entries):
                kind = ent.get("kind")
                try:
                    if kind == "move":
                        src = Path(str(ent["src"]))
                        dst = Path(str(ent["dst"]))
                        if dst.exists() and not src.exists():
                            src.parent.mkdir(parents=True, exist_ok=True)
                            shutil.move(str(dst), str(src))
                            reverted += 1
                    elif kind == "restore":
                        target = Path(str(ent["path"]))
                        if ent.get("existed"):
                            bak = tx_dir / str(ent.get("backup") or "")
                            if bak.is_file():
                                target.parent.mkdir(parents=True, exist_ok=True)
                                shutil.copy2(bak, target)
                                reverted += 1
                        else:
                            if target.is_file():
                                target.unlink()
                                reverted += 1
                except Exception as exc:
                    errors.append(str(exc))

            action = str(manifest.get("action") or "last action")
            shutil.rmtree(tx_dir, ignore_errors=True)
            return {
                "ok": reverted > 0 and not errors,
                "action": action,
                "reverted": reverted,
                "errors": errors,
                "message": f"Reverted '{action}' ({reverted} item(s) restored).",
            }


_DEFAULT_VAULT: UndoVault | None = None


def get_undo_vault() -> UndoVault:
    global _DEFAULT_VAULT
    if _DEFAULT_VAULT is None:
        _DEFAULT_VAULT = UndoVault()
    return _DEFAULT_VAULT
