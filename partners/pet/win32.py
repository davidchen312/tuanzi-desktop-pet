"""Windows 集成：DPI、工作区、点击穿透、单实例、开机启动、伙伴管家。

单实例互斥名与开机启动 Run 键名按当前皮肤 APP_ID 区分，所以小绿和大虎
可以同时在桌面上，但同一只伙伴不会重复启动。
新增伙伴管家（PID 文件 + WM_CLOSE）：团子桌宠的「伙伴们都回家」和
「伙伴小屋.bat」都靠它优雅关闭伙伴进程。
"""

from __future__ import annotations

import ctypes
import logging
import os
import sys
from ctypes import wintypes
from pathlib import Path

from . import config
from .geometry import Rect

log = logging.getLogger(__name__)
IS_WINDOWS = os.name == "nt"

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_FRAMECHANGED = 0x0020
SPI_GETWORKAREA = 0x0030
GA_ROOT = 2
ERROR_ALREADY_EXISTS = 183

WM_CLOSE = 0x0010
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
STILL_ACTIVE = 259

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
AUTOSTART_NAME = ""  # 按皮肤展开（见模块末尾）


def _user32():
    return ctypes.windll.user32


def enable_dpi_awareness() -> None:
    """必须在创建 Tk 之前调用，让坐标与截图像素一致。"""
    if not IS_WINDOWS:
        return
    try:
        _user32().SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
        return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
        return
    except Exception:
        pass
    try:
        _user32().SetProcessDPIAware()
    except Exception:
        log.debug("DPI 感知设置失败", exc_info=True)


def get_dpi_scale() -> float:
    if not IS_WINDOWS:
        return 1.0
    try:
        dpi = int(_user32().GetDpiForSystem())
        if dpi <= 0:
            dpi = 96
        return max(0.75, min(2.0, dpi / 96.0))
    except Exception:
        return 1.0


class _RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


def get_work_area() -> Rect:
    if IS_WINDOWS:
        rect = _RECT()
        try:
            ok = _user32().SystemParametersInfoW(
                SPI_GETWORKAREA, 0, ctypes.byref(rect), 0
            )
            if ok and rect.right > rect.left and rect.bottom > rect.top:
                return Rect(rect.left, rect.top, rect.right, rect.bottom)
        except Exception:
            log.debug("读取工作区失败", exc_info=True)
    try:
        width = int(_user32().GetSystemMetrics(0))
        height = int(_user32().GetSystemMetrics(1))
    except Exception:
        width, height = 1280, 800
    return Rect(0, 0, width, height)


def get_cursor_pos() -> tuple[int, int]:
    point = wintypes.POINT()
    try:
        if _user32().GetCursorPos(ctypes.byref(point)):
            return int(point.x), int(point.y)
    except Exception:
        log.debug("读取光标失败", exc_info=True)
    return 0, 0


def get_hwnd(widget_id: int) -> int:
    try:
        hwnd = _user32().GetAncestor(wintypes.HWND(widget_id), GA_ROOT)
        return int(hwnd or widget_id)
    except Exception:
        return int(widget_id)


def _get_style(hwnd: int) -> int:
    user32 = _user32()
    if hasattr(user32, "GetWindowLongPtrW"):
        func = user32.GetWindowLongPtrW
        func.restype = ctypes.c_ssize_t
    else:
        func = user32.GetWindowLongW
        func.restype = ctypes.c_long
    func.argtypes = [wintypes.HWND, ctypes.c_int]
    return int(func(wintypes.HWND(hwnd), GWL_EXSTYLE))


def _set_style(hwnd: int, style: int) -> None:
    user32 = _user32()
    if hasattr(user32, "SetWindowLongPtrW"):
        func = user32.SetWindowLongPtrW
        func.restype = ctypes.c_ssize_t
    else:
        func = user32.SetWindowLongW
        func.restype = ctypes.c_long
    func.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    func(wintypes.HWND(hwnd), GWL_EXSTYLE, ctypes.c_ssize_t(style))
    _apply_style(hwnd)


def _apply_style(hwnd: int) -> None:
    try:
        _user32().SetWindowPos(
            wintypes.HWND(hwnd),
            None,
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED,
        )
    except Exception:
        log.debug("刷新窗口样式失败", exc_info=True)


def set_tool_window(hwnd: int) -> None:
    """隐藏任务栏按钮，并尽量避免抢焦点。"""
    try:
        style = _get_style(hwnd)
        _set_style(hwnd, style | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
    except Exception:
        log.debug("设置工具窗口样式失败", exc_info=True)


def set_click_through(hwnd: int, enabled: bool) -> None:
    """透明像素处让鼠标穿透；切换只在状态变化时执行。"""
    try:
        style = _get_style(hwnd)
        if enabled:
            new_style = style | WS_EX_TRANSPARENT
        else:
            new_style = style & ~WS_EX_TRANSPARENT
        if new_style != style:
            _set_style(hwnd, new_style)
    except Exception:
        log.debug("设置点击穿透失败", exc_info=True)


def single_instance(name: str | None = None) -> tuple[bool, int | None]:
    """返回 (是否第一个实例, 互斥量句柄)。句柄要一直持有到退出。"""
    if name is None:
        name = "Local\\" + config.APP_ID
    if not IS_WINDOWS:
        return True, None
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.CreateMutexW(None, False, name)
        if not handle:
            return True, None
        if int(kernel32.GetLastError()) == ERROR_ALREADY_EXISTS:
            kernel32.CloseHandle(handle)
            return False, None
        return True, int(handle)
    except Exception:
        log.debug("单实例检测失败", exc_info=True)
        return True, None


def instance_running(name: str | None = None) -> bool:
    """探测某只伙伴是否已在运行（不持有句柄，用于团子召唤前判断）。"""
    if name is None:
        name = "Local\\" + config.APP_ID
    if not IS_WINDOWS:
        return False
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.CreateMutexW(None, False, name)
        if not handle:
            return False
        exists = int(kernel32.GetLastError()) == ERROR_ALREADY_EXISTS
        kernel32.CloseHandle(handle)
        return exists
    except Exception:
        return False


def pythonw_path() -> str:
    """尽量用 pythonw，避免开机启动时闪控制台。"""
    exe = Path(sys.executable)
    if exe.name.lower() == "python.exe":
        candidate = exe.with_name("pythonw.exe")
        if candidate.exists():
            return str(candidate)
    return str(exe)


def is_autostart_enabled() -> bool:
    if not IS_WINDOWS:
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, AUTOSTART_NAME)
            return True
    except OSError:
        return False


def set_autostart(enabled: bool, script: Path) -> bool:
    if not IS_WINDOWS:
        return False
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE
        ) as key:
            if enabled:
                if script.suffix.lower() == ".exe":
                    command = f'"{script}" --skin {config.SKIN}'
                else:
                    command = f'"{pythonw_path()}" "{script}" --skin {config.SKIN}'
                winreg.SetValueEx(key, AUTOSTART_NAME, 0, winreg.REG_SZ, command)
            else:
                try:
                    winreg.DeleteValue(key, AUTOSTART_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        log.warning("修改开机启动失败", exc_info=True)
        return False


# ------------------------------------------------------------------ 伙伴管家
def write_pid_file() -> None:
    """启动时登记 PID，供团子「伙伴们都回家」与伙伴小屋使用。"""
    try:
        p = config.pid_file()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(str(os.getpid()), encoding="ascii")
    except OSError:
        log.debug("写入 PID 文件失败", exc_info=True)


def clear_pid_file() -> None:
    try:
        config.pid_file().unlink(missing_ok=True)
    except OSError:
        pass


def pid_alive(pid: int) -> bool:
    """进程是否存在（无权限查询时按存在处理，避免误杀）。"""
    if not IS_WINDOWS:
        return True
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return False
        code = wintypes.DWORD()
        ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        kernel32.CloseHandle(handle)
        if not ok:
            return True
        return int(code.value) == STILL_ACTIVE
    except Exception:
        return True


def read_partner_pids() -> list[tuple[str, int]]:
    """读取所有伙伴的 PID 文件，返回 [(app_id, pid)]（过滤失效项）。"""
    result: list[tuple[str, int]] = []
    root = config.PARTNERS_DATA_ROOT
    if not root.is_dir():
        return result
    try:
        for sub in sorted(root.iterdir()):
            if not sub.is_dir():
                continue
            pid_path = sub / "pid"
            if not pid_path.is_file():
                continue
            try:
                pid = int(pid_path.read_text(encoding="ascii").strip())
            except (OSError, ValueError):
                pid_path.unlink(missing_ok=True)
                continue
            if pid_alive(pid):
                result.append((sub.name, pid))
            else:
                pid_path.unlink(missing_ok=True)
    except OSError:
        pass
    return result


def _hwnds_for_pid(pid: int) -> list[int]:
    """枚举属于该进程的所有顶层窗口句柄。"""
    if not IS_WINDOWS:
        return []
    found: list[int] = []
    user32 = _user32()
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _cb(hwnd, _lparam):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if int(owner.value) == pid:
            found.append(int(hwnd))
        return True

    try:
        user32.EnumWindows(WNDENUMPROC(_cb), 0)
    except Exception:
        log.debug("枚举窗口失败", exc_info=True)
    return found


def close_partner(app_id: str | None = None) -> bool:
    """优雅关闭伙伴：向它的所有顶层窗口发 WM_CLOSE，失败回退 taskkill。

    app_id 为 None 时关闭全部伙伴。返回是否有伙伴被处理。
    """
    pids = read_partner_pids()
    if app_id:
        pids = [(a, p) for (a, p) in pids if a == app_id]
    if not pids:
        return False

    for _, pid in pids:
        closed = False
        for hwnd in _hwnds_for_pid(pid):
            try:
                _user32().PostMessageW(wintypes.HWND(hwnd), WM_CLOSE, 0, 0)
                closed = True
            except Exception:
                pass
        if not closed:
            # 窗口枚举不到（例如没有顶层窗口）时，直接结束进程
            try:
                ctypes.windll.kernel32.TerminateProcess(
                    ctypes.c_void_p(
                        ctypes.windll.kernel32.OpenProcess(0x0001, False, pid)
                    ),
                    0,
                )
            except Exception:
                log.debug("终止伙伴进程失败 pid=%s", pid)
    return True


AUTOSTART_NAME = config.APP_ID
