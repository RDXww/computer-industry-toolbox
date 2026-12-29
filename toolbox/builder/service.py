"""代码工坊面向 Web 层的门面：校验、会话、构建/运行编排与产物信息。

Web 层只依赖本模块与 :class:`BuilderError`，不直接接触 store/runner/sandbox。
"""

from __future__ import annotations

import threading
from pathlib import Path

from .compiler import Toolchain, detect_toolchain
from .errors import BuilderError
from .project import (
    build_source_zip,
    generate_makefile,
    sanitize_target,
    validate_files,
)
from .runner import build_cpp, check_python, run_program
from .sandbox import Sandbox
from .store import SessionStore

VALID_STD = {"c++11", "c++14", "c++17", "c++20", "c++23"}
CONTENT_TYPES = {
    ".exe": "application/octet-stream",
    ".dll": "application/octet-stream",
    ".o": "application/octet-stream",
    ".obj": "application/octet-stream",
    ".a": "application/octet-stream",
    ".lib": "application/octet-stream",
    ".so": "application/octet-stream",
    ".zip": "application/zip",
    ".py": "text/x-python",
    ".cpp": "text/x-c++src",
    ".cc": "text/x-c++src",
    ".cxx": "text/x-c++src",
    ".h": "text/x-c++hdr",
    ".hpp": "text/x-c++hdr",
    ".c": "text/x-csrc",
    ".md": "text/markdown",
    ".txt": "text/plain",
}


def content_type_for(name: str) -> str:
    lower = name.lower()
    if lower == "makefile":
        return "text/plain"
    suffix = "." + lower.rsplit(".", 1)[-1] if "." in lower.rsplit("/", 1)[-1] else ""
    return CONTENT_TYPES.get(suffix, "application/octet-stream")


class BuilderService:
    def __init__(self, store: SessionStore | None = None,
                 sandbox: Sandbox | None = None,
                 toolchain: Toolchain | None = None,
                 root: str | Path | None = None) -> None:
        self.store = store or SessionStore(root)
        self.toolchain = toolchain or detect_toolchain()
        self.sandbox = sandbox or Sandbox(self.store.root)
        self._prepared = False
        # 本地单用户工具：串行化构建/运行，避免共享 Job 与编译器并发风暴。
        self._exec_lock = threading.Lock()

    # ---- 状态 -------------------------------------------------------------

    def status(self) -> dict:
        self._ensure_sandbox()
        return {
            "toolchain": self.toolchain.as_dict(),
            "sandbox": self.sandbox.status.as_dict(),
            "limits": {
                "max_files": 200,
                "max_file_bytes": 256 * 1024,
                "max_total_bytes": 4 * 1024 * 1024,
                "build_timeout": 180,
                "run_timeout_max": 30,
            },
        }

    def _ensure_sandbox(self):
        if not self._prepared:
            self.sandbox.prepare()
            self._prepared = True
        return self.sandbox.status

    def _confirm_weak(self, allow_weak: bool) -> None:
        status = self._ensure_sandbox()
        if not status.enforced and not allow_weak:
            raise BuilderError(
                "builder_sandbox_confirmation_required", 403,
                kind=status.kind, detail=status.detail)

    # ---- 构建 -------------------------------------------------------------

    def build(self, payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise BuilderError("builder_invalid_request", 400)
        kind = payload.get("kind", "cpp")
        if kind not in ("cpp", "python"):
            raise BuilderError("builder_invalid_options", 400, field="kind", value=kind)

        # 先完成不执行代码的请求校验（400），再做弱隔离风险确认（403）：
        # 畸形请求不应弹出“确认风险”，且校验阶段不触碰沙箱/工具链。
        files = validate_files(payload.get("files"))
        options = self._normalize_options(payload.get("options") or {}, kind)
        allow_weak = bool(payload.get("allow_weak", False))
        self._confirm_weak(allow_weak)

        with self._exec_lock:
            session = self.store.create_session(
                kind=kind, target=options.get("target"),
                entry=options.get("entry"), files=[f.name for f in files])
            self.store.write_source_files(session, files)

            makefile_text = None
            if kind == "cpp":
                makefile_text = generate_makefile(
                    files, std=options["std"], debug=options["debug"],
                    static_link=options["static"], target=options["target"],
                    platform=self.toolchain.platform)
                self.store.write_bytes(session, "Makefile", makefile_text.encode("utf-8"))

            zip_bytes = build_source_zip(
                files, makefile=makefile_text if kind == "cpp" else None)
            self.store.write_bytes(session, "sources.zip", zip_bytes)

            try:
                if kind == "cpp":
                    result = build_cpp(
                        session.directory, files, self.toolchain, self.sandbox,
                        std=options["std"], debug=options["debug"],
                        static_link=options["static"], target=options["target"],
                        backend=options["backend"])
                else:
                    py_files = sorted({
                        f.name for f in files
                        if f.name.lower().endswith(".py")
                    })
                    result = check_python(
                        session.directory, options["entry"],
                        self.sandbox, self.toolchain, py_files=py_files)
            except BuilderError:
                raise
            except Exception as exc:  # noqa: BLE001 - 执行期异常收敛为失败结果
                result = {
                    "ok": False, "stage": "build", "backend": "error",
                    "exit_code": None, "timed_out": False,
                    "log": f"[builder] 执行失败：{type(exc).__name__}: {exc}",
                    "target": options.get("target"),
                }

            session.target = result.get("target") or session.target
            session.entry = options.get("entry")
            session.write_meta()

            artifact_names = ["sources.zip"]
            if makefile_text is not None:
                artifact_names.append("Makefile")
            if result.get("target"):
                artifact_names.append(result["target"])
            artifacts = self.store.list_artifacts(session, artifact_names)

            return {
                "ok": bool(result.get("ok")),
                "sid": session.sid,
                "kind": kind,
                "stage": result.get("stage", "build"),
                "backend": result.get("backend"),
                "exit_code": result.get("exit_code"),
                "timed_out": result.get("timed_out", False),
                "log": result.get("log", ""),
                "target": result.get("target"),
                "makefile": makefile_text,
                "files": [f.name for f in files],
                "artifacts": artifacts,
                "sandbox": self.sandbox.status.as_dict(),
            }

    # ---- 运行 -------------------------------------------------------------

    def run(self, payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise BuilderError("builder_invalid_request", 400)
        sid = payload.get("sid")
        if not isinstance(sid, str) or not sid:
            raise BuilderError("builder_invalid_request", 400, field="sid")
        session = self.store.require_session(sid)

        # 纯参数校验（timeout）同样先于弱隔离门禁；产物是否存在的 404 检查
        # 保留在门禁之后（未确认风险前不进入执行编排）。
        kind = session.kind
        entry = payload.get("entry") or session.entry
        args_text = payload.get("args", "") or ""
        stdin_text = payload.get("stdin", "") or ""
        timeout = payload.get("timeout", 10)
        try:
            timeout = int(timeout)
        except (TypeError, ValueError):
            raise BuilderError("builder_invalid_options", 400, field="timeout")

        allow_weak = bool(payload.get("allow_weak", False))
        self._confirm_weak(allow_weak)

        with self._exec_lock:
            if kind == "python":
                if not entry or not (session.directory / entry).is_file():
                    raise BuilderError("builder_artifact_not_found", 404, name=entry or "")
                result = run_program(
                    session.directory, session.target or "main.py", self.sandbox,
                    kind="python", entry=entry, args_text=args_text,
                    stdin_text=stdin_text, timeout=timeout, toolchain=self.toolchain)
            else:
                target = session.target
                if not target or not (session.directory / target).is_file():
                    raise BuilderError("builder_artifact_not_found", 404, name=target or "")
                result = run_program(
                    session.directory, target, self.sandbox, kind="cpp",
                    args_text=args_text, stdin_text=stdin_text, timeout=timeout,
                    toolchain=self.toolchain)

        result["sid"] = sid
        result["sandbox"] = self.sandbox.status.as_dict()
        return result

    # ---- 产物 -------------------------------------------------------------

    def artifact(self, sid: str, name: str) -> tuple[Path, str, str]:
        path = self.store.artifact_path(sid, name)
        if path is None:
            raise BuilderError("builder_artifact_not_found", 404, name=name or "")
        return path, content_type_for(path.name), path.name

    # ---- 选项 -------------------------------------------------------------

    def _normalize_options(self, options: dict, kind: str) -> dict:
        if not isinstance(options, dict):
            raise BuilderError("builder_invalid_options", 400)
        if kind == "python":
            entry = str(options.get("entry") or "main.py").replace("\\", "/")
            if "/" in entry or entry in (".", "..") or not entry.endswith(".py"):
                raise BuilderError("builder_invalid_options", 400, field="entry")
            return {"entry": entry}

        std = str(options.get("std") or "c++17")
        if std not in VALID_STD:
            raise BuilderError("builder_invalid_options", 400, field="std", value=std)
        target = sanitize_target(options.get("target") or "app",
                                self.toolchain.platform == "win32")
        backend = str(options.get("backend") or "auto")
        if backend not in ("auto", "make", "direct"):
            raise BuilderError("builder_invalid_options", 400, field="backend")
        return {
            "std": std,
            "debug": bool(options.get("debug", True)),
            "static": bool(options.get("static", True)),
            "target": target,
            "backend": backend,
        }
