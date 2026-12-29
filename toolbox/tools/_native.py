"""可选原生加速 sidecar 的 Python 桥接（仅标准库）。

架构边界（见 docs/RUST_PLAN.md 与 ARCH.md「原生加速 sidecar（可选）」）：

- Python 标准库实现始终是权威实现与静默回退；本模块只负责发现/拉起/通信/
  熔断/回收，任何失败都让调用方拿到 ``None``，由具体工具模块回退。
- ``core/`` 不得导入本模块；只有具体工具模块（如 text.diff、
  interpreter.stack_vm）在阈值满足时调用 :func:`call`。
- 协议为单行 JSON（JSON Lines），请求/响应形状见 RUST_PLAN.md §4；
  本模块不解析业务 data 的内部结构，只做协议级校验。
- 日志仅英文 stderr，只含工具名/耗时/错误类别，**禁止记录 params 或 secret**。

进程与安全：

- ``subprocess.Popen`` 一律 argv 传参、``shell=False``；
- 单例长连接 + 后台读线程 + 队列，写请求加锁并按 id 配对；
- 超时/死亡/非法响应/未知 id 立即 kill+wait 回收，置进程内熔断；
- ``atexit`` 注册 :func:`shutdown`，防孤儿进程。
"""

from __future__ import annotations

import atexit
import json
import os
import platform
import queue
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

# toolbox/ 目录（本文件位于 toolbox/tools/_native.py）
_TOOLBOX_DIR = Path(__file__).resolve().parents[1]
_NATIVE_DIR = _TOOLBOX_DIR / "native"

# 16 MiB 与 Rust 侧 MAX_LINE_BYTES 保持一致（请求行上限，防内存放大）。
MAX_REQUEST_BYTES = 16 * 1024 * 1024
_DEFAULT_TIMEOUT = 5.0
_TIMEOUT_MIN = 1.0
_TIMEOUT_MAX = 60.0

_TRUTHY = {"1", "true", "yes", "on"}

_lock = threading.RLock()
_proc: subprocess.Popen | None = None
_queue: "queue.Queue[dict | None]" | None = None
_reader: threading.Thread | None = None
_binary_path: Path | None | bool = False  # False=未发现；Path=已缓存；None=确认不存在
_version_cache: str | None = None
_manual_disabled = False
_circuit_open = False
_started = False


# ---------------------------------------------------------------------------
# 开关与配置
# ---------------------------------------------------------------------------

def _env_truthy(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in _TRUTHY


def _env_no_native() -> bool:
    return _env_truthy("TOOLBOX_NO_NATIVE")


def is_enabled() -> bool:
    """是否允许尝试 native（手动 disable 或 TOOLBOX_NO_NATIVE=1 均关闭）。"""
    return not _manual_disabled and not _env_no_native()


def disable(reason: str = "") -> None:
    """进程级关闭（CLI ``--no-native`` 或测试用）；同时回收 sidecar。"""
    global _manual_disabled
    _manual_disabled = True
    if reason:
        _log(f"disabled ({reason}); Python standard-library fallback active.")
    shutdown()


def enable() -> None:
    """清除手动关闭与熔断（测试/基准用；TOOLBOX_NO_NATIVE 仍优先）。"""
    global _manual_disabled, _circuit_open
    _manual_disabled = False
    _circuit_open = False


def reset_for_tests() -> None:
    """测试隔离用：回收进程并清空全部缓存/熔断/手动状态（不改环境变量）。"""
    global _binary_path, _version_cache, _manual_disabled, _circuit_open, _started
    shutdown()
    _binary_path = False
    _version_cache = None
    _manual_disabled = False
    _circuit_open = False
    _started = False


def _restart_requested() -> bool:
    return _env_truthy("TOOLBOX_NATIVE_RESTART")


def _timeout() -> float:
    raw = os.environ.get("TOOLBOX_NATIVE_TIMEOUT", "").strip()
    if not raw:
        return _DEFAULT_TIMEOUT
    try:
        value = float(raw)
    except ValueError:
        return _DEFAULT_TIMEOUT
    return min(_TIMEOUT_MAX, max(_TIMEOUT_MIN, value))


def _log(message: str) -> None:
    # 仅英文、类别级信息；调用方不得把 params/secret 拼进 message。
    print(f"[native] {message}", file=sys.stderr, flush=True)


# ---------------------------------------------------------------------------
# 二进制发现
# ---------------------------------------------------------------------------

def _triples() -> list[str]:
    machine = platform.machine().lower()
    system = sys.platform
    if system == "win32":
        if machine in ("amd64", "x86_64"):
            # 本机仅 gnu 链接器可用（无 link.exe/cl.exe），gnu 优先；
            # msvc 候选保留给已装 VS Build Tools 的环境。
            return ["x86_64-pc-windows-gnu", "x86_64-pc-windows-msvc"]
        if machine in ("arm64", "aarch64"):
            return ["aarch64-pc-windows-gnullvm", "aarch64-pc-windows-msvc"]
        return ["i686-pc-windows-gnu", "i686-pc-windows-msvc"]
    if system.startswith("linux"):
        if machine in ("amd64", "x86_64"):
            return ["x86_64-unknown-linux-gnu"]
        if machine in ("aarch64", "arm64"):
            return ["aarch64-unknown-linux-gnu"]
        return [f"{machine}-unknown-linux-gnu"]
    if system == "darwin":
        if machine in ("arm64", "aarch64"):
            return ["aarch64-apple-darwin"]
        return ["x86_64-apple-darwin"]
    return []


def _exe_name() -> str:
    return "toolbox-native.exe" if sys.platform == "win32" else "toolbox-native"


def _candidate_paths() -> list[Path]:
    candidates: list[Path] = []
    for triple in _triples():
        name = _exe_name()
        candidates.append(_NATIVE_DIR / "bin" / triple / name)
        candidates.append(_NATIVE_DIR / "target" / triple / "release" / name)
    # cargo 未指定 --target 时的 host 默认产物。
    candidates.append(_NATIVE_DIR / "target" / "release" / _exe_name())
    return candidates


def find_binary() -> Path | None:
    """按优先级发现 sidecar；结果缓存（reset_for_tests 清缓存）。"""
    global _binary_path
    if _binary_path is not False:
        return _binary_path if isinstance(_binary_path, Path) else None

    env_bin = os.environ.get("TOOLBOX_NATIVE_BIN", "").strip()
    if env_bin:
        path = Path(env_bin).expanduser()
        if path.is_file():
            _binary_path = path
            return path
        _binary_path = None
        return None

    for candidate in _candidate_paths():
        if candidate.is_file():
            _binary_path = candidate
            return candidate

    on_path = shutil.which("toolbox-native") or shutil.which("toolbox-native.exe")
    if on_path:
        _binary_path = Path(on_path)
        return _binary_path

    _binary_path = None
    return None


def _argv_for(binary: Path, extra: list[str] | None = None) -> list[str]:
    # 测试 seam：TOOLBOX_NATIVE_BIN 指向 .py 假 sidecar 时用当前解释器启动，
    # 保证 Windows/Linux 测试都不依赖 bash 或 .cmd 关联。生产二进制不走此分支。
    argv: list[str]
    if binary.suffix.lower() == ".py":
        argv = [sys.executable, str(binary)]
    else:
        argv = [str(binary)]
    if extra:
        argv.extend(extra)
    return argv


def _run_version_once(binary: Path) -> str | None:
    try:
        completed = subprocess.run(
            _argv_for(binary, ["--version"]),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            timeout=5.0,
            shell=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None
    lines = (completed.stdout or "").splitlines()
    return lines[0].strip() if lines and lines[0].strip() else None


def version() -> str | None:
    """一次性 ``--version`` 握手（缓存）；失败返回 None。"""
    global _version_cache
    if _version_cache is not None:
        return _version_cache
    binary = find_binary()
    if binary is None:
        return None
    _version_cache = _run_version_once(binary)
    return _version_cache


def startup_status() -> tuple[bool, str | None, str | None, str]:
    """CLI 启动横幅用：返回 (enabled, path, version, reason)，并打印一行英文状态。"""
    if not is_enabled():
        reason = "TOOLBOX_NO_NATIVE=1" if _env_no_native() else "disabled by --no-native"
        _log(f"disabled ({reason}); Python standard-library fallback active.")
        return False, None, None, reason
    binary = find_binary()
    if binary is None:
        _log("sidecar binary not found; Python standard-library fallback active.")
        return False, None, None, "binary not found"
    version_line = version()
    if version_line is None:
        _log(f"binary at {binary} failed --version handshake; Python fallback active.")
        return False, str(binary), None, "version handshake failed"
    _log(f"enabled: {binary} ({version_line})")
    return True, str(binary), version_line, ""


# ---------------------------------------------------------------------------
# 长连接单例与生命周期
# ---------------------------------------------------------------------------

def _reader_loop(proc: subprocess.Popen, queue: "queue.Queue[dict | None]") -> None:
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            queue.put(line)
    except (OSError, ValueError):
        pass
    finally:
        queue.put(None)  # EOF/进程死亡哨兵


def _kill_locked() -> None:
    global _proc, _queue, _reader
    proc = _proc
    _proc = None
    _queue = None
    _reader = None
    if proc is None:
        return
    try:
        if proc.poll() is None:
            proc.kill()
            try:
                proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                pass
    except OSError:
        pass
    for stream in (proc.stdin, proc.stdout, proc.stderr):
        try:
            if stream is not None:
                stream.close()
        except OSError:
            pass


def _trip(reason: str) -> None:
    global _circuit_open
    with _lock:
        _kill_locked()
        _circuit_open = True
    _log(f"circuit open ({reason}); Python fallback for this process.")


def _ensure_process() -> tuple[subprocess.Popen, "queue.Queue[dict | None]"] | None:
    global _proc, _queue, _reader, _started
    if _proc is not None and _proc.poll() is None and _queue is not None:
        return _proc, _queue
    binary = find_binary()
    if binary is None:
        _circuit_open = True
        return None
    proc: subprocess.Popen | None = None
    try:
        proc = subprocess.Popen(
            _argv_for(binary),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            bufsize=1,
            shell=False,
        )
        # 注意：局部变量不得命名为 queue，否则会遮蔽顶部 import 的 queue 模块。
        response_queue: "queue.Queue[dict | None]" = queue.Queue()
        reader = threading.Thread(target=_reader_loop, args=(proc, response_queue), daemon=True)
        reader.start()
    except OSError as exc:
        _log(f"failed to start sidecar ({exc.__class__.__name__}); Python fallback.")
        _circuit_open = True
        return None
    except Exception:
        # 启动后装配（队列/读线程）万一失败，必须回收已拉起的子进程，防孤儿。
        if proc is not None:
            try:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=2.0)
            except OSError:
                pass
        _circuit_open = True
        raise
    _proc = proc
    _queue = response_queue
    _reader = reader
    _started = True
    return proc, response_queue


def shutdown() -> None:
    """终止长连接 sidecar（atexit 与测试清理调用）；幂等。"""
    with _lock:
        _kill_locked()


atexit.register(shutdown)


# ---------------------------------------------------------------------------
# 请求调用
# ---------------------------------------------------------------------------

def call(tool_id: str, params: dict, *, timeout: float | None = None) -> dict | None:
    """调用试点工具；任何不可用/失败都返回 None，由调用方静默回退 Python。

    成功或业务失败均返回 sidecar 的完整响应 dict（``ok`` 为 bool）；
    协议级失败（超时/死亡/非法 JSON/id 不匹配/熔断）返回 None。
    """
    if not is_enabled():
        return None
    if _circuit_open and not _restart_requested():
        return None

    started = time.perf_counter()
    with _lock:
        ensured = _ensure_process()
        if ensured is None:
            return None
        proc, response_queue = ensured
        request_id = uuid.uuid4().hex
        payload = json.dumps(
            {"id": request_id, "tool": tool_id, "params": params},
            ensure_ascii=False,
            allow_nan=False,
        )
        if len(payload.encode("utf-8")) > MAX_REQUEST_BYTES:
            _trip("request too large")
            return None
        try:
            assert proc.stdin is not None
            proc.stdin.write(payload + "\n")
            proc.stdin.flush()
        except (OSError, ValueError, BrokenPipeError):
            _trip("write failed")
            return None

        wait_timeout = timeout if timeout is not None else _timeout()
        try:
            raw_line = response_queue.get(timeout=wait_timeout)
        except queue.Empty:
            _trip(f"timeout after {wait_timeout:.1f}s")
            return None

        if raw_line is None:
            _trip("process exited")
            return None

        try:
            response = json.loads(raw_line)
        except (ValueError, TypeError):
            _trip("invalid json response")
            return None

        if (
            not isinstance(response, dict)
            or response.get("id") != request_id
            or not isinstance(response.get("ok"), bool)
        ):
            _trip("invalid response envelope or id mismatch")
            return None

        if response["ok"]:
            # 成功响应必须带非 null 的 data（两个试点的 data 均为对象/数组）；
            # 缺键或 null 视为协议畸形，熔断并由调用方回退 Python。
            if "data" not in response or response.get("data") is None:
                _trip("success response missing data")
                return None
            data = response["data"]
            try:
                json.dumps(data, allow_nan=False)
            except (TypeError, ValueError):
                _trip("non-serializable data")
                return None
            elapsed_ms = (time.perf_counter() - started) * 1000
            _log(f"{tool_id} ok in {elapsed_ms:.1f}ms")
            return response

        error = response.get("error")
        if (
            not isinstance(error, dict)
            or not isinstance(error.get("code"), str)
            or not error["code"]
        ):
            _trip("invalid error envelope")
            return None
        elapsed_ms = (time.perf_counter() - started) * 1000
        _log(f"{tool_id} business error {error['code']} in {elapsed_ms:.1f}ms")
        return response


def error_to_tool_error(response: dict, known_codes: "frozenset[str] | set[str]"):
    """把 ``ok:false`` 响应重建为 ``core.ToolError``。

    未知错误码、字段/details 形状非法时返回 None，由调用方回退权威 Python
    实现（避免 native 返回 locale 未覆盖的 code 导致 KeyError 兜底）。
    延迟导入 core，保持本模块仅在调用时才接触上层。
    """
    error = response.get("error")
    if not isinstance(error, dict):
        return None
    code = error.get("code")
    if not isinstance(code, str) or code not in known_codes:
        return None
    field = error.get("field")
    if field is not None and not isinstance(field, str):
        return None
    details = error.get("details") or {}
    if not isinstance(details, dict) or not all(
        isinstance(key, str)
        and isinstance(value, (str, int))
        and not isinstance(value, bool)
        for key, value in details.items()
    ):
        return None
    from ..core import ToolError

    return ToolError(code, field, **details)
