"""构建/运行阶段的进程沙箱（仅标准库，跨平台尽力而为）。

安全模型（与 README/ARCH 一致）：

- **Windows 强隔离（``appcontainer-job``）**：标准用户即可创建的 AppContainer
  配置。默认不声明任何 capability，因此**禁止一切网络（含回环）**；进程以
  Low 完整性运行，仅能写入显式授权的会话工作区，工具链目录只授予专用 SID
  的“读取+执行”ACE。Job Object 限制活动进程数/单进程内存，并在超时或关闭
  作业时回收整棵进程树。
- **Windows 降级（``job-only``）**：AppContainer 初始化失败（安全软件拦截、
  ACL 授权被拒等）时，仅保留 Job Object 资源限额与进程树回收，**没有文件/
  网络隔离**；Web 层要求用户显式确认后才允许运行。
- **Linux（``unshare``）**：``user/mount/net/pid`` 命名空间，根文件系统只读、
  工作区可写、无网络、独立 PID 命名空间；不可用时降级为 ``rlimit`` + 进程组。
- **macOS（``sandbox-exec``）**：生成最小 SBPL 配置（禁网、仅工作区可写）；
  不可用时降级为 ``rlimit`` + 进程组。

本模块不导入 ``toolbox.web``，可被服务层与测试直接使用。
"""

from __future__ import annotations

import ctypes
import hashlib
import os
import shutil
import signal
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path

# wintypes 仅 Windows 存在；必须按平台条件导入，否则 Linux/macOS 导入本模块即失败。
if sys.platform == "win32":
    from ctypes import wintypes

from .errors import BuilderError

PROFILE_NAME = "ToolboxBuilderSandbox"
DEFAULT_MEMORY_MB = 1024
DEFAULT_MAX_PROCESSES = 64
OUTPUT_LIMIT = 256 * 1024
# 沙箱内命令的默认超时（秒），构建与运行分别可覆盖。
DEFAULT_TIMEOUT = 60


@dataclass
class RunResult:
    returncode: int | None
    stdout: str
    stderr: str
    timed_out: bool = False
    killed: bool = False
    truncated: bool = False

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and not self.timed_out


@dataclass
class SandboxStatus:
    kind: str = "none"  # appcontainer-job | job-only | unshare | rlimit | sandbox-exec | none
    enforced: bool = False  # True=有文件/网络隔离；False=仅资源限制
    network_blocked: bool = False
    filesystem_isolated: bool = False
    platform: str = sys.platform
    detail: str = ""
    prefixes_granted: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "kind": self.kind,
            "enforced": self.enforced,
            "network_blocked": self.network_blocked,
            "filesystem_isolated": self.filesystem_isolated,
            "platform": self.platform,
            "detail": self.detail,
            "prefixes_granted": self.prefixes_granted,
        }


def decode_output(data: bytes) -> str:
    """子进程输出解码：优先 UTF-8，失败回退中文 Windows 的 GB18030。"""
    if not data:
        return ""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("gb18030", errors="replace")


# 沙箱子进程的环境变量采用**白名单**：父进程（尤其桌面 Agent/IDE 启动器）常注入
# 令牌、代理、缓存重定向与语言启动钩子（如 DOUBAO_OFFICE_*_TOKEN、
# PYTHONPYCACHEPREFIX、PYTHONPATH、PIP_CACHE_DIR）。这些既可能把密钥泄漏给被
# 执行代码，也可能把读写重定向到沙箱外目录导致隔离失效或构建失败，因此默认不
# 继承；仅保留编译器/链接器/Shell 与系统加载所必需的变量。语言相关的覆盖变量由
# runner 通过 env= 显式注入（extra 不经过白名单过滤）。
_ENV_ALLOWLIST = frozenset({
    # 通用：路径、临时目录、区域/语言
    "PATH", "PATHEXT", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL", "LC_CTYPE",
    "LANGUAGE", "TERM", "HOME", "USER", "LOGNAME", "SHELL",
    # Windows 系统加载与命令解释器（mingw32-make 配方依赖 cmd.exe）
    "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "OS",
    "USERPROFILE", "USERNAME", "USERDOMAIN", "HOMEDRIVE", "HOMEPATH",
    "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "PUBLIC", "ALLUSERSPROFILE",
    "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432",
    "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "PROCESSOR_ARCHITEW6432",
    "PROCESSOR_IDENTIFIER", "PROCESSOR_LEVEL", "PROCESSOR_REVISION",
})


def sanitized_environ() -> dict[str, str]:
    """返回白名单过滤后的环境副本（沙箱子进程的基础环境）。

    键名按大写比较以兼容 Windows 的大小写不敏感环境块；保留原始键名。
    """
    return {key: value for key, value in os.environ.items()
            if key.upper() in _ENV_ALLOWLIST}


# ---------------------------------------------------------------------------
# Windows AppContainer + Job Object
# ---------------------------------------------------------------------------

if sys.platform == "win32":
    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _ue = ctypes.WinDLL("userenv", use_last_error=True)
    _adv = ctypes.WinDLL("advapi32", use_last_error=True)

    EXTENDED_STARTUPINFO_PRESENT = 0x00080000
    CREATE_NO_WINDOW = 0x08000000
    CREATE_NEW_PROCESS_GROUP = 0x00000200
    CREATE_SUSPENDED = 0x00000004
    CREATE_UNICODE_ENVIRONMENT = 0x00000400
    STARTF_USESTDHANDLES = 0x00000100
    PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES = 0x00020009
    ERROR_ALREADY_EXISTS = 0x800700B7
    WAIT_TIMEOUT = 0x00000102
    WAIT_OBJECT_0 = 0x00000000
    INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value
    HANDLE_FLAG_INHERIT = 0x00000001

    JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
    JOB_OBJECT_LIMIT_ACTIVE_PROCESS = 0x00000008
    JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x00000100
    JobObjectExtendedLimitInformation = 9

    class _SID_AND_ATTR(ctypes.Structure):
        _fields_ = [("Sid", wintypes.LPVOID), ("Attributes", wintypes.DWORD)]

    class _SECURITY_CAPABILITIES(ctypes.Structure):
        _fields_ = [
            ("AppContainerSid", wintypes.LPVOID),
            ("Capabilities", ctypes.POINTER(_SID_AND_ATTR)),
            ("CapabilityCount", wintypes.DWORD),
            ("Reserved", wintypes.DWORD),
        ]

    class _STARTUPINFOW(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR),
            ("lpDesktop", wintypes.LPWSTR), ("lpTitle", wintypes.LPWSTR),
            ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
            ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD),
            ("dwXCountChars", wintypes.DWORD), ("dwYCountChars", wintypes.DWORD),
            ("dwFillAttribute", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
            ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD),
            ("lpReserved2", ctypes.POINTER(ctypes.c_byte)),
            ("hStdInput", wintypes.HANDLE), ("hStdOutput", wintypes.HANDLE),
            ("hStdError", wintypes.HANDLE),
        ]

    class _STARTUPINFOEXW(ctypes.Structure):
        _fields_ = [("StartupInfo", _STARTUPINFOW), ("lpAttributeList", ctypes.c_void_p)]

    class _PROCESS_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE),
            ("dwProcessId", wintypes.DWORD), ("dwThreadId", wintypes.DWORD),
        ]

    class _SECURITY_ATTRIBUTES(ctypes.Structure):
        _fields_ = [
            ("nLength", wintypes.DWORD),
            ("lpSecurityDescriptor", ctypes.c_void_p),
            ("bInheritHandle", wintypes.BOOL),
        ]

    class _IO_COUNTERS(ctypes.Structure):
        _fields_ = [(n, ctypes.c_ulonglong) for n in (
            "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
            "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

    class _JOBOBJECT_BASIC_LIMIT(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class _JOBOBJECT_EXTENDED_LIMIT(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _JOBOBJECT_BASIC_LIMIT),
            ("IoInfo", _IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    _ue.CreateAppContainerProfile.argtypes = [
        wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR,
        ctypes.POINTER(_SID_AND_ATTR), wintypes.DWORD, ctypes.POINTER(wintypes.LPVOID)]
    _ue.CreateAppContainerProfile.restype = ctypes.c_long
    _ue.DeriveAppContainerSidFromAppContainerName.argtypes = [
        wintypes.LPCWSTR, ctypes.POINTER(wintypes.LPVOID)]
    _ue.DeriveAppContainerSidFromAppContainerName.restype = ctypes.c_long
    _adv.ConvertSidToStringSidW.argtypes = [wintypes.LPVOID, ctypes.POINTER(wintypes.LPWSTR)]
    _adv.ConvertSidToStringSidW.restype = wintypes.BOOL
    _k32.LocalFree.argtypes = [wintypes.HLOCAL]
    _k32.CreatePipe.argtypes = [ctypes.POINTER(wintypes.HANDLE), ctypes.POINTER(wintypes.HANDLE),
                                ctypes.POINTER(_SECURITY_ATTRIBUTES), wintypes.DWORD]
    _k32.CreatePipe.restype = wintypes.BOOL
    _k32.SetHandleInformation.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD]
    _k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                 ctypes.POINTER(_SECURITY_ATTRIBUTES), wintypes.DWORD,
                                 wintypes.DWORD, wintypes.HANDLE]
    _k32.CreateFileW.restype = wintypes.HANDLE
    _k32.CreateProcessW.argtypes = [
        wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p,
        wintypes.BOOL, wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR,
        ctypes.c_void_p, ctypes.POINTER(_PROCESS_INFORMATION)]
    _k32.CreateProcessW.restype = wintypes.BOOL
    _k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    _k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    _k32.CloseHandle.argtypes = [wintypes.HANDLE]
    _k32.ReadFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                              ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    _k32.WriteFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                               ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    _k32.ResumeThread.argtypes = [wintypes.HANDLE]
    _k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    _k32.CreateJobObjectW.restype = wintypes.HANDLE
    _k32.SetInformationJobObject.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    _k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    _k32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _k32.InitializeProcThreadAttributeList.argtypes = [
        ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.c_size_t)]
    _k32.UpdateProcThreadAttribute.argtypes = [
        ctypes.c_void_p, wintypes.DWORD, ctypes.c_size_t, ctypes.c_void_p,
        ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p]
    _k32.DeleteProcThreadAttributeList.argtypes = [ctypes.c_void_p]


def _sid_to_string(sid: wintypes.LPVOID) -> str | None:
    ptr = wintypes.LPWSTR()
    if not _adv.ConvertSidToStringSidW(sid, ctypes.byref(ptr)):
        return None
    value = ptr.value
    _k32.LocalFree(ptr)
    return value


def _icacls(args: list[str], timeout: int = 300) -> tuple[int, str]:
    try:
        completed = subprocess.run(
            ["icacls", *args], capture_output=True, text=True,
            encoding="mbcs", errors="replace", timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return -1, str(exc)
    return completed.returncode, (completed.stdout or "") + (completed.stderr or "")


def _ensure_appcontainer_profile(name: str) -> tuple[wintypes.LPVOID, str]:
    sid = wintypes.LPVOID()
    hr = _ue.CreateAppContainerProfile(
        name, "Toolbox Builder Sandbox", "Code workshop sandbox",
        None, 0, ctypes.byref(sid))
    if (hr & 0xFFFFFFFF) == ERROR_ALREADY_EXISTS:
        hr2 = _ue.DeriveAppContainerSidFromAppContainerName(name, ctypes.byref(sid))
        if hr2 != 0:
            raise OSError(f"DeriveAppContainerSid failed: 0x{hr2 & 0xFFFFFFFF:08X}")
    elif hr != 0:
        # 某些环境下已存在但返回其他码，回退到派生。
        hr2 = _ue.DeriveAppContainerSidFromAppContainerName(name, ctypes.byref(sid))
        if hr2 != 0:
            raise OSError(f"CreateAppContainerProfile failed: 0x{hr & 0xFFFFFFFF:08X}")
    sid_str = _sid_to_string(sid)
    if not sid_str:
        raise OSError("ConvertSidToStringSid failed")
    return sid, sid_str


def _make_pipe(inherit_read: bool, inherit_write: bool):
    sa = _SECURITY_ATTRIBUTES(ctypes.sizeof(_SECURITY_ATTRIBUTES), None, True)
    read_end, write_end = wintypes.HANDLE(), wintypes.HANDLE()
    if not _k32.CreatePipe(ctypes.byref(read_end), ctypes.byref(write_end),
                           ctypes.byref(sa), 0):
        raise OSError("CreatePipe failed")
    if not inherit_read:
        _k32.SetHandleInformation(read_end, HANDLE_FLAG_INHERIT, 0)
    if not inherit_write:
        _k32.SetHandleInformation(write_end, HANDLE_FLAG_INHERIT, 0)
    return read_end, write_end


def _nul_handle():
    sa = _SECURITY_ATTRIBUTES(ctypes.sizeof(_SECURITY_ATTRIBUTES), None, True)
    handle = _k32.CreateFileW(
        "NUL", 0x80000000, 3, ctypes.byref(sa), 3, 0x80, None)
    if handle == INVALID_HANDLE_VALUE:
        raise OSError("open NUL failed")
    return handle


class Sandbox:
    """单次服务生命周期内复用的沙箱；线程安全由调用方串行化构建任务。"""

    def __init__(self, workspace: Path, *, memory_mb: int = DEFAULT_MEMORY_MB,
                 max_processes: int = DEFAULT_MAX_PROCESSES) -> None:
        self.workspace = Path(workspace)
        self.memory_mb = memory_mb
        self.max_processes = max_processes
        self.status = SandboxStatus(platform=sys.platform)
        self._sid_ptr: wintypes.LPVOID | None = None
        self._sid_str: str | None = None
        self._job = None
        self._granted_prefixes: set[str] = set()
        self._prepared = False

    # ---- 准备 / ACL -------------------------------------------------------

    def prepare(self) -> SandboxStatus:
        if self._prepared:
            return self.status
        self.workspace.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            try:
                self._prepare_windows_ac()
            except Exception as exc:  # noqa: BLE001 - 任何 AC 失败都降级，不阻断服务
                self._prepare_windows_job_only(str(exc))
        elif sys.platform.startswith("linux"):
            self._prepare_linux()
        elif sys.platform == "darwin":
            self._prepare_macos()
        else:
            self.status = SandboxStatus(kind="none", enforced=False,
                                        detail="unsupported_platform")
        self._prepared = True
        return self.status

    def _prepare_windows_ac(self) -> None:
        self._sid_ptr, self._sid_str = _ensure_appcontainer_profile(PROFILE_NAME)
        # 工作区：可写 + 低完整性标签，保证 Low IL 子进程可创建文件。
        rc, out = _icacls([str(self.workspace), "/grant",
                           f"*{self._sid_str}:(OI)(CI)M"])
        if rc != 0:
            raise OSError(f"workspace grant failed: {out[-200:]}")
        _icacls([str(self.workspace), "/setintegritylevel", "(OI)(CI)L"])
        # Job Object（资源限额 + 杀作业即杀进程树）。
        self._job = self._create_job()
        self.status = SandboxStatus(
            kind="appcontainer-job", enforced=True,
            network_blocked=True, filesystem_isolated=True,
            detail="appcontainer+job", prefixes_granted=[])

    def _prepare_windows_job_only(self, reason: str) -> None:
        # 降级：无 AC 令牌，仅 Job 限额。工作区仍创建。
        self._job = self._create_job()
        self.status = SandboxStatus(
            kind="job-only", enforced=False, network_blocked=False,
            filesystem_isolated=False, detail=reason[:300])

    def _create_job(self):
        job = _k32.CreateJobObjectW(None, None)
        if not job:
            return None
        info = _JOBOBJECT_EXTENDED_LIMIT()
        info.BasicLimitInformation.LimitFlags = (
            JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            | JOB_OBJECT_LIMIT_ACTIVE_PROCESS
            | JOB_OBJECT_LIMIT_PROCESS_MEMORY
        )
        info.BasicLimitInformation.ActiveProcessLimit = self.max_processes
        info.ProcessMemoryLimit = self.memory_mb * 1024 * 1024
        ok = _k32.SetInformationJobObject(
            job, JobObjectExtendedLimitInformation,
            ctypes.byref(info), ctypes.sizeof(info))
        if not ok:
            _k32.CloseHandle(job)
            return None
        return job

    def _grant_marker(self, key: str) -> Path:
        """递归授权完整成功后的持久标记（位于沙箱工作区，跨服务重启可跳过）。"""
        digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
        return Path(self.workspace) / ".granted-prefixes" / f"{digest}.ok"

    def _remember_prefix(self, key: str, root: str) -> None:
        self._granted_prefixes.add(key)
        if root not in self.status.prefixes_granted:
            self.status.prefixes_granted.append(root)

    def _probe_prefix(self, probe_argv: list[str] | None) -> bool:
        """在沙箱内实际启动一次工具（如 ``g++ --version``），验证 ACL 可用。"""
        if not probe_argv:
            return True
        try:
            result = self.run(
                [str(a) for a in probe_argv],
                cwd=str(self.workspace), timeout=20)
        except Exception:  # noqa: BLE001 - 探测失败等价于未就绪
            return False
        return result.returncode == 0 and not result.timed_out

    def ensure_prefix(self, prefix: str | os.PathLike,
                     probe_argv: list[str] | None = None) -> bool:
        """确保工具链前缀对沙箱 SID 可读可执行（一次性递归 ACE）。

        判定顺序：内存记录 → 完成标记 → 根 ACE + 沙箱内探测 → 递归授权。
        递归授权可能耗时数分钟（大型解释器/安全软件逐文件扫描），超时放宽到
        30 分钟；授权被中断后根 ACE 可能已存在但子文件不全，因此用探测而非
        仅看根 ACE 来决定是否跳过。job-only/非 Windows 下为空操作。
        """
        if sys.platform != "win32" or not self._sid_str:
            return True
        root = str(Path(prefix))
        key = os.path.normcase(os.path.abspath(root))
        if key in self._granted_prefixes:
            return True
        if not os.path.isdir(root):
            return False

        marker = self._grant_marker(key)
        if marker.is_file():
            self._remember_prefix(key, root)
            return True

        # 根 ACE 已在（可能来自上次被中断的递归授权）：先做轻量可用性探测，
        # 通过则直接落标记，避免对庞大工具链重复漫长递归。
        rc, out = _icacls([root])
        root_ace_present = rc == 0 and self._sid_str in out
        if root_ace_present and self._probe_prefix(probe_argv):
            try:
                marker.parent.mkdir(parents=True, exist_ok=True)
                marker.write_text(root, encoding="utf-8")
            except OSError:
                pass
            self._remember_prefix(key, root)
            return True

        rc, out = _icacls(
            [root, "/grant", f"*{self._sid_str}:(OI)(CI)RX",
             "/T", "/C", "/Q"], timeout=1800)
        if rc != 0:
            # 超时/部分失败时，递归可能已覆盖运行所需文件；探测通过仍可继续，
            # 否则明确返回失败，由调用方给出可读错误而不是抛出晦涩的 WinError。
            if self._probe_prefix(probe_argv):
                self._remember_prefix(key, root)
                return True
            return False

        if probe_argv and not self._probe_prefix(probe_argv):
            return False
        try:
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text(root, encoding="utf-8")
        except OSError:
            pass
        self._remember_prefix(key, root)
        return True

    def _prepare_linux(self) -> None:
        if shutil.which("unshare"):
            can_ns, fs_ro = self._unshare_probe()
            if can_ns:
                # 网络命名空间始终隔离；文件系统是否真正只读取决于内核/挂载
                # 策略，探测结果如实上报，避免夸大隔离能力。
                self.status = SandboxStatus(
                    kind="unshare",
                    enforced=fs_ro,
                    network_blocked=True,
                    filesystem_isolated=fs_ro,
                    detail=("unshare user/mount/net/pid; rootfs-ro"
                            if fs_ro else
                            "unshare net/pid/user; fs still DAC-scoped"),
                )
                return
        self.status = SandboxStatus(kind="rlimit", enforced=False,
                                   network_blocked=False,
                                   filesystem_isolated=False,
                                   detail="rlimit+process-group")

    def _unshare_probe(self) -> tuple[bool, bool]:
        """返回 (命名空间可用, 根文件系统能否在命名空间内重挂只读)。"""
        base = ["unshare", "--user", "--map-root-user", "--mount", "--net",
                "--pid", "--fork"]
        try:
            ok = subprocess.run([*base, "/bin/true"], capture_output=True,
                                timeout=15)
            if ok.returncode != 0:
                return False, False
            ro = subprocess.run(
                [*base, "sh", "-c",
                 "mount --make-rprivate / 2>/dev/null; "
                 "mount -o remount,ro / 2>/dev/null && echo RO_OK"],
                capture_output=True, text=True, timeout=15)
            return True, "RO_OK" in (ro.stdout or "")
        except (OSError, subprocess.SubprocessError):
            return False, False

    def _prepare_macos(self) -> None:
        if shutil.which("sandbox-exec"):
            self.status = SandboxStatus(kind="sandbox-exec", enforced=True,
                                       network_blocked=True,
                                       filesystem_isolated=True,
                                       detail="sandbox-exec")
        else:
            self.status = SandboxStatus(kind="rlimit", enforced=False,
                                       detail="rlimit+process-group")

    # ---- 运行 -------------------------------------------------------------

    def run(self, argv: list[str], *, cwd: str | os.PathLike | None = None,
            env: dict[str, str] | None = None, stdin_text: str | None = None,
            timeout: float = DEFAULT_TIMEOUT, output_limit: int = OUTPUT_LIMIT,
            merge_stderr: bool = True) -> RunResult:
        if not argv:
            raise BuilderError("builder_invalid_request", 400, reason="empty_argv")
        if sys.platform == "win32":
            return self._run_windows(
                argv, cwd=cwd, env=env, stdin_text=stdin_text,
                timeout=timeout, output_limit=output_limit)
        return self._run_posix(
            argv, cwd=cwd, env=env, stdin_text=stdin_text,
            timeout=timeout, output_limit=output_limit)

    # ---- Windows 实现 -----------------------------------------------------

    def _build_env_block(self, extra: dict[str, str] | None) -> tuple[ctypes.c_void_p, object]:
        items = sanitized_environ()
        if extra:
            items.update({k: str(v) for k, v in extra.items()})
        # 显式把 TEMP/TMP 指到工作区（AppContainer 运行时也可能重定向到其
        # 私有 AC\\Temp；两者均在可写范围内）。
        items["TEMP"] = str(self.workspace)
        items["TMP"] = str(self.workspace)
        block = "".join(f"{k}={v}\0" for k, v in items.items()) + "\0"
        buf = ctypes.create_unicode_buffer(block)
        return ctypes.cast(buf, ctypes.c_void_p), buf

    def _run_windows(self, argv, *, cwd, env, stdin_text, timeout, output_limit) -> RunResult:
        use_ac = self.status.kind == "appcontainer-job" and self._sid_ptr is not None
        cwd_str = str(cwd) if cwd else str(self.workspace)
        env_ptr, env_buf = self._build_env_block(env)

        out_read, out_write = _make_pipe(inherit_read=False, inherit_write=True)
        if stdin_text is not None:
            in_read, in_write = _make_pipe(inherit_read=True, inherit_write=False)
        else:
            in_read = _nul_handle()
            in_write = None

        attr_buf = None
        attr_ptr = None
        if use_ac:
            size = ctypes.c_size_t(0)
            _k32.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(size))
            attr_buf = ctypes.create_string_buffer(size.value)
            attr_ptr = ctypes.cast(attr_buf, ctypes.c_void_p)
            _k32.InitializeProcThreadAttributeList(attr_ptr, 1, 0, ctypes.byref(size))
            caps = _SECURITY_CAPABILITIES(
                AppContainerSid=self._sid_ptr, Capabilities=None,
                CapabilityCount=0, Reserved=0)
            if not _k32.UpdateProcThreadAttribute(
                    attr_ptr, 0, PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES,
                    ctypes.addressof(caps), ctypes.sizeof(caps), None, None):
                raise OSError("UpdateProcThreadAttribute failed")

        # 强隔离路径用 STARTUPINFOEXW（可挂安全属性列表）；降级路径用普通
        # STARTUPINFOW，避免 cb 与结构体类型不匹配。
        if use_ac:
            si_ex = _STARTUPINFOEXW()
            si_ex.StartupInfo.cb = ctypes.sizeof(_STARTUPINFOEXW)
            si_ex.StartupInfo.dwFlags = STARTF_USESTDHANDLES
            si_ex.StartupInfo.hStdInput = in_read
            si_ex.StartupInfo.hStdOutput = out_write
            si_ex.StartupInfo.hStdError = out_write
            si_ex.lpAttributeList = attr_ptr
            startup_ptr = ctypes.cast(ctypes.byref(si_ex), ctypes.c_void_p)
        else:
            si = _STARTUPINFOW()
            si.cb = ctypes.sizeof(_STARTUPINFOW)
            si.dwFlags = STARTF_USESTDHANDLES
            si.hStdInput = in_read
            si.hStdOutput = out_write
            si.hStdError = out_write
            startup_ptr = ctypes.cast(ctypes.byref(si), ctypes.c_void_p)

        pi = _PROCESS_INFORMATION()
        cmdline = subprocess.list2cmdline([str(a) for a in argv])
        cmd_buf = ctypes.create_unicode_buffer(cmdline)
        flags = (CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
                 | CREATE_SUSPENDED | CREATE_UNICODE_ENVIRONMENT)
        if use_ac:
            flags |= EXTENDED_STARTUPINFO_PRESENT

        ok = _k32.CreateProcessW(
            None, cmd_buf, None, None, True, flags, env_ptr, cwd_str,
            startup_ptr, ctypes.byref(pi))
        if not ok:
            err = ctypes.get_last_error()
            self._close_handles(out_read, out_write, in_read, in_write)
            if attr_buf is not None:
                _k32.DeleteProcThreadAttributeList(attr_ptr)
            raise OSError(f"CreateProcessW failed win32err={err}")

        # 父进程关闭写端，读端才能在子进程退出时收到 EOF。
        _k32.CloseHandle(out_write)
        if in_write is not None:
            _k32.CloseHandle(in_read)  # 子进程已继承，父进程不需要读端
        else:
            _k32.CloseHandle(in_read)

        job = self._job
        if job:
            _k32.AssignProcessToJobObject(job, pi.hProcess)
        _k32.ResumeThread(pi.hThread)

        chunks: list[bytes] = []
        state = {"total": 0, "truncated": False}
        lock = threading.Lock()

        def drain():
            while True:
                buf = ctypes.create_string_buffer(4096)
                read = wintypes.DWORD(0)
                if not _k32.ReadFile(out_read, buf, 4096, ctypes.byref(read), None) or read.value == 0:
                    break
                data = buf.raw[:read.value]
                with lock:
                    if state["total"] < output_limit:
                        take = data[: output_limit - state["total"]]
                        chunks.append(take)
                        state["total"] += len(take)
                        if state["total"] >= output_limit:
                            state["truncated"] = True

        reader = threading.Thread(target=drain, daemon=True)
        reader.start()

        writer = None
        if in_write is not None:
            payload = (stdin_text or "").encode("utf-8", "replace")

            def feed():
                try:
                    view = memoryview(payload)
                    while view:
                        chunk = bytes(view[:4096])
                        written = wintypes.DWORD(0)
                        # 长度必须取本次 chunk 的实际字节数，否则短 payload 会
                        # 让 WriteFile 越界读取缓冲区之后的堆内存并写入管道。
                        if not _k32.WriteFile(in_write, chunk, len(chunk),
                                              ctypes.byref(written), None):
                            break
                        view = view[written.value:]
                finally:
                    _k32.CloseHandle(in_write)

            writer = threading.Thread(target=feed, daemon=True)
            writer.start()

        timed_out = False
        killed = False
        wait = _k32.WaitForSingleObject(pi.hProcess, int(timeout * 1000))
        if wait == WAIT_TIMEOUT:
            timed_out = True
            killed = True
            if job:
                _k32.TerminateJobObject(job, 1)
            else:
                _k32.TerminateProcess(pi.hProcess, 1)
            _k32.WaitForSingleObject(pi.hProcess, 5000)

        reader.join(timeout=5)
        if writer:
            writer.join(timeout=5)

        code = wintypes.DWORD(0)
        _k32.GetExitCodeProcess(pi.hProcess, ctypes.byref(code))
        _k32.CloseHandle(pi.hProcess)
        _k32.CloseHandle(pi.hThread)
        _k32.CloseHandle(out_read)
        if attr_buf is not None:
            _k32.DeleteProcThreadAttributeList(attr_ptr)

        raw = b"".join(chunks)
        text = decode_output(raw)
        return RunResult(
            returncode=code.value if not timed_out else None,
            stdout=text, stderr="", timed_out=timed_out, killed=killed,
            truncated=state["truncated"])

    @staticmethod
    def _close_handles(*handles):
        for h in handles:
            if h:
                try:
                    _k32.CloseHandle(h)
                except OSError:
                    pass

    # ---- POSIX 实现 -------------------------------------------------------

    def _posix_rlimits(self, cpu_seconds: int | float | None = None) -> None:
        """preexec 钩子：尽力设置 CPU/地址空间/句柄上限。

        这是纵深防御而非唯一边界（父进程仍按墙钟超时杀整个进程组），因此任何
        限额设置失败都不得让子进程启动失败：preexec 内未捕获异常会让整个
        ``Popen`` 以 "Exception occurred in preexec_fn" 失败，导致所有 POSIX
        沙箱命令无法运行。
        """
        try:
            import resource
            cpu = max(1, int(cpu_seconds or DEFAULT_TIMEOUT))
            resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
            mem = self.memory_mb * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (mem, mem))
            resource.setrlimit(resource.RLIMIT_NOFILE, (1024, 1024))
        except Exception:  # noqa: BLE001 - 限额为尽力而为，绝不能阻断执行
            pass

    def _run_posix(self, argv, *, cwd, env, stdin_text, timeout, output_limit) -> RunResult:
        use_unshare = self.status.kind == "unshare"
        if use_unshare:
            ws = str(self.workspace)
            script = (
                "mount --make-rprivate / 2>/dev/null || true; "
                "mount -o remount,ro / 2>/dev/null || true; "
                "mkdir -p \"$WS\" 2>/dev/null || true; "
                "mount --bind \"$WS\" \"$WS\" 2>/dev/null || true; "
                "mount -o remount,rw,bind \"$WS\" 2>/dev/null || true; "
                "exec \"$@\""
            )
            wrapped = ["unshare", "--user", "--map-root-user", "--mount", "--net",
                       "--pid", "--fork", "sh", "-c", script, "sandbox", *argv]
            run_env = sanitized_environ()
            run_env["WS"] = ws
            if env:
                run_env.update(env)
            argv = wrapped
            cwd = cwd or ws
        else:
            run_env = sanitized_environ()
            if env:
                run_env.update(env)
            run_env["TEMP"] = str(self.workspace)
            run_env["TMP"] = str(self.workspace)

        kwargs: dict = {
            "cwd": str(cwd) if cwd else str(self.workspace),
            "env": run_env,
            "stdin": subprocess.PIPE if stdin_text is not None else subprocess.DEVNULL,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "start_new_session": True,
        }
        if self.status.kind in ("rlimit", "unshare"):
            # 闭包捕获本次运行的墙钟超时，作为 CPU 时间软上限的参考。
            kwargs["preexec_fn"] = lambda: self._posix_rlimits(timeout)
        try:
            proc = subprocess.Popen(argv, **kwargs)
        except OSError as exc:
            raise BuilderError("builder_no_compiler", 503, detail=str(exc)) from exc

        timed_out = False
        killed = False
        try:
            out, _ = proc.communicate(
                input=stdin_text.encode("utf-8") if stdin_text is not None else None,
                timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            killed = True
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                proc.kill()
            out, _ = proc.communicate()

        raw = out or b""
        truncated = len(raw) > output_limit
        if truncated:
            raw = raw[:output_limit]
        return RunResult(
            returncode=proc.returncode if not timed_out else None,
            stdout=decode_output(raw), stderr="",
            timed_out=timed_out, killed=killed, truncated=truncated)

    def close(self) -> None:
        if self._job and sys.platform == "win32":
            # KILL_ON_JOB_CLOSE：关闭作业句柄即回收残留进程树。
            try:
                _k32.CloseHandle(self._job)
            except OSError:
                pass
            self._job = None


def toolchain_prefix_for_executable(executable: str) -> Path | None:
    """根据编译器可执行文件路径推断需要授予只读 ACE 的工具链前缀。"""
    try:
        path = Path(executable).resolve()
    except OSError:
        return None
    if path.name.lower() == "python.exe":
        return path.parent
    if path.parent.name.lower() == "bin":
        # D:\mingw64\bin\g++.exe -> D:\mingw64
        return path.parent.parent
    return path.parent
