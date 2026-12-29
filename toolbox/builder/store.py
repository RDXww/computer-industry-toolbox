"""代码工坊的临时会话存储与产物安全读取。

每个会话对应 ``<root>/<sid>/`` 一个目录，``sid`` 为不可猜测的 URL 安全随机串。
所有产物下载都经过 :meth:`SessionStore.artifact_path` 的目录穿越校验，且只
返回真实存在的常规文件。TTL 与会话数量上限在创建会话时清理最旧目录。
"""

from __future__ import annotations

import json
import re
import secrets
import shutil
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from .errors import BuilderError

SID_RE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
DEFAULT_TTL_SECONDS = 24 * 3600
DEFAULT_MAX_SESSIONS = 24


@dataclass
class Session:
    sid: str
    directory: Path
    kind: str = "cpp"
    target: str | None = None
    entry: str | None = None
    created: float = field(default_factory=time.time)
    files: list[str] = field(default_factory=list)
    meta: dict = field(default_factory=dict)

    def write_meta(self) -> None:
        payload = {
            "sid": self.sid,
            "kind": self.kind,
            "target": self.target,
            "entry": self.entry,
            "created": self.created,
            "files": self.files,
        }
        tmp = self.directory / "meta.json"
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


class SessionStore:
    def __init__(self, root: str | Path | None = None, *,
                 ttl_seconds: int = DEFAULT_TTL_SECONDS,
                 max_sessions: int = DEFAULT_MAX_SESSIONS) -> None:
        import tempfile

        self.root = Path(root) if root else Path(tempfile.gettempdir()) / "toolbox-builder"
        self.root.mkdir(parents=True, exist_ok=True)
        self.ttl_seconds = ttl_seconds
        self.max_sessions = max_sessions
        self._lock = threading.RLock()
        self._session_locks: dict[str, threading.Lock] = {}

    # ---- 会话 -------------------------------------------------------------

    def create_session(self, *, kind: str = "cpp", target: str | None = None,
                       entry: str | None = None, files: list[str] | None = None) -> Session:
        with self._lock:
            self.cleanup()
            sid = secrets.token_urlsafe(12)
            while (self.root / sid).exists():
                sid = secrets.token_urlsafe(12)
            directory = self.root / sid
            directory.mkdir(parents=True, exist_ok=False)
            session = Session(sid=sid, directory=directory, kind=kind,
                              target=target, entry=entry, files=list(files or []))
            session.write_meta()
            self._session_locks[sid] = threading.Lock()
            # 创建后再做一次上限收敛：创建前的 cleanup 只把数量压到 max，
            # 紧接着插入会瞬时变成 max+1；此处确保返回时磁盘上不超过上限。
            self.cleanup()
            return session

    def session_lock(self, sid: str) -> threading.Lock:
        with self._lock:
            lock = self._session_locks.get(sid)
            if lock is None:
                lock = threading.Lock()
                self._session_locks[sid] = lock
            return lock

    def get_session(self, sid: str) -> Session | None:
        if not isinstance(sid, str) or not SID_RE.match(sid):
            return None
        directory = (self.root / sid)
        if not directory.is_dir():
            return None
        meta_path = directory / "meta.json"
        meta: dict = {}
        if meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                meta = {}
        return Session(
            sid=sid, directory=directory,
            kind=meta.get("kind", "cpp"),
            target=meta.get("target"),
            entry=meta.get("entry"),
            created=float(meta.get("created", directory.stat().st_mtime)),
            files=list(meta.get("files", [])),
            meta=meta,
        )

    def require_session(self, sid: str) -> Session:
        session = self.get_session(sid)
        if session is None:
            raise BuilderError("builder_session_not_found", 404)
        return session

    # ---- 文件 -------------------------------------------------------------

    def write_source_files(self, session: Session, files) -> None:
        """把已校验的 SourceFile 列表写入会话目录（保留相对子目录）。"""
        from .project import SourceFile

        for item in files:
            if not isinstance(item, SourceFile):
                raise BuilderError("builder_invalid_request", 400)
            target = session.directory / item.name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(item.content, encoding="utf-8", newline="")
        session.files = [f.name for f in files]
        session.write_meta()

    def write_bytes(self, session: Session, name: str, data: bytes) -> Path:
        if "/" in name or "\\" in name or name in (".", ".."):
            raise BuilderError("builder_invalid_files", 400, name=name, reason="bad_artifact_name")
        path = session.directory / name
        path.write_bytes(data)
        return path

    def artifact_path(self, sid: str, name: str) -> Path | None:
        """安全解析产物下载路径：仅允许会话目录内的常规文件（拒绝穿越/子目录）。"""
        session = self.get_session(sid)
        if session is None or not isinstance(name, str) or not name:
            return None
        if "/" in name or "\\" in name or name in (".", "..") or "\x00" in name:
            return None
        candidate = (session.directory / name).resolve()
        try:
            candidate.relative_to(session.directory.resolve())
        except ValueError:
            return None
        if not candidate.is_file():
            return None
        return candidate

    def list_artifacts(self, session: Session, names: list[str] | None = None) -> list[dict]:
        result: list[dict] = []
        wanted = set(names or [])
        for path in sorted(session.directory.iterdir()):
            if not path.is_file():
                continue
            if wanted and path.name not in wanted:
                continue
            result.append({
                "name": path.name,
                "size": path.stat().st_size,
                "url": f"/api/builder/artifact/{session.sid}/{path.name}",
            })
        return result

    # ---- 清理 -------------------------------------------------------------

    def cleanup(self) -> int:
        removed = 0
        now = time.time()
        with self._lock:
            entries = []
            try:
                children = list(self.root.iterdir())
            except OSError:
                return 0
            for child in children:
                if not child.is_dir() or not SID_RE.match(child.name):
                    continue
                try:
                    mtime = child.stat().st_mtime
                except OSError:
                    continue
                entries.append((mtime, child))
                if now - mtime > self.ttl_seconds:
                    shutil.rmtree(child, ignore_errors=True)
                    self._session_locks.pop(child.name, None)
                    removed += 1
            # 数量上限：删除最旧的会话（含未过期的）。
            remaining = [(m, p) for m, p in entries if p.exists()]
            if len(remaining) > self.max_sessions:
                remaining.sort(key=lambda x: x[0])
                for _, path in remaining[: len(remaining) - self.max_sessions]:
                    shutil.rmtree(path, ignore_errors=True)
                    self._session_locks.pop(path.name, None)
                    removed += 1
        return removed
