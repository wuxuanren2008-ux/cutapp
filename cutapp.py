"""cutapp.py - 切屏器（基于 reverse/alockdown 对 Respondus LockDown Browser 2.1.6.02 的逆向结论）

逆向依据（见 ../ANALYSIS.md）：
  1) 用户态拦截由 LockDownBrowser.dll 的 6 个 SetWindowsHookExW 调用安装
     (WH_KEYBOARD_LL/WH_SHELL/WH_MOUSE)，补丁补丁后失效 -> 切屏按键不再被吞；
  2) 内核态由 LockDownService215.sys 的 9 个回调注册做进程/镜像/线程监控 ->
     停掉服务即可（本项目提供 toggle_service.ps1 / toggle_service.py）；
  3) exe 本身的锁屏是 ShowWindow/SetWindowPos(TOPMOST) 的 UI 层 -> 切屏时把
     目标窗口设为前台并按 WS_EX_TOPMOST 钉住，或用 SetWindowDisplayAffinity
     (WDA_EXCLUDEFROMCAPTURE) 让窗口对屏幕捕获不可见。

用法：
  python cutapp.py [--target "窗口标题片段"] [--key ctrl+alt+x]
  按快捷键把目标窗口切到前台（顶置）；再次按下切回。
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import sys
import threading
import time

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

GWL_EXSTYLE = -20
WS_EX_TOPMOST = 0x00000008
WS_EX_TRANSPARENT = 0x20
WS_EX_LAYERED = 0x80000
WDA_EXCLUDEFROMCAPTURE = 0x11
WDA_NONE = 0

SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
SW_SHOW = 5
SW_RESTORE = 9
MOUSEEVENTF_MOVE = 1
MOUSEEVENTF_LEFTDOWN = 2
MOUSEEVENTF_LEFTUP = 4
KEYEVENTF_KEYUP = 2
INPUT_KEYBOARD = 1
INPUT_MOUSE = 0

# ---------------------------------------------------------------- Win32 声明
user32.GetForegroundWindow.restype = wt.HWND
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.SetForegroundWindow.restype = wt.BOOL
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowTextLengthW.argtypes = [wt.HWND]
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsIconic.argtypes = [wt.HWND]
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
user32.SetWindowDisplayAffinity.argtypes = [wt.HWND, wt.DWORD]
user32.AddClipboardFormatListener.argtypes = [wt.HWND]
user32.RemoveClipboardFormatListener.argtypes = [wt.HWND]
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short


class RECT(ctypes.Structure):
    _fields_ = [("left", wt.LONG), ("top", wt.LONG), ("right", wt.LONG), ("bottom", wt.LONG)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_void_p)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("_pad", ctypes.c_byte * 32)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


# ---------------------------------------------------------------- 窗口枚举
def list_windows(visible_only: bool = True):
    """枚举顶层窗口，返回 [(hwnd, title, class, rect, iconic)]"""
    out = []
    h = user32.GetTopWindow(None)
    while h:
        if (not visible_only) or user32.IsWindowVisible(h):
            n = user32.GetWindowTextLengthW(h)
            if n > 0:
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(h, buf, n + 1)
                cls = ctypes.create_unicode_buffer(256)
                user32.GetClassNameW(h, cls, 256)
                r = RECT()
                user32.GetWindowRect(h, ctypes.byref(r))
                out.append((h, buf.value, cls.value,
                            (r.right - r.left, r.bottom - r.top),
                            bool(user32.IsIconic(h))))
        h = user32.GetWindow(h, 2)  # GW_HWNDNEXT
    return out


def find_window(needle: str):
    """按标题片段（忽略大小写）找第一个可见窗口。"""
    needle = (needle or "").lower()
    for h, title, cls, _size, _icon in list_windows():
        if needle and needle in title.lower():
            return h, title
    return None, None


# ---------------------------------------------------------------- 核心动作
def raise_above(hwnd: int) -> None:
    """把窗口提到最前（不改 TOPMOST 状态），比纯 SetForegroundWindow 更能压过全屏窗。"""
    if not hwnd:
        return
    user32.BringWindowToTop(hwnd)
    # HWND_TOP=0, 不改变 TOPMOST 归属
    user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE)


def focus_window(hwnd: int) -> bool:
    """把窗口切到前台并顶置。"""
    if not hwnd:
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    user32.ShowWindow(hwnd, SW_SHOW)
    ok = bool(user32.SetForegroundWindow(hwnd))
    # 置于 TOPMOST 并提到 Z 序顶部，压过 LDB 的全屏窗口。
    user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
    user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE)
    return ok


def unfocus_window(hwnd: int) -> None:
    if hwnd:
        user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0,
                            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)


def exclude_from_capture(hwnd: int, on: bool = True) -> bool:
    """WDA_EXCLUDEFROMCAPTURE：让窗口对截图/录屏不可见（Win10 2004+）。

    只能作用于自己进程的窗口；对其他进程的窗口 Windows 返回 ERROR_ACCESS_DENIED(5)，
    此时返回 False（切屏功能不依赖这一项）。
    """
    if not hwnd:
        return False
    return bool(user32.SetWindowDisplayAffinity(
        hwnd, WDA_EXCLUDEFROMCAPTURE if on else WDA_NONE))


def send_key(vk: int) -> None:
    """向当前前台窗口注入一次按键（KEYUP 抬起）。"""
    u = INPUT()
    u.type = INPUT_KEYBOARD
    u.u.ki.wVk = vk
    user32.SendInput(1, ctypes.byref(u), ctypes.sizeof(INPUT))
    u.u.ki.dwFlags = KEYEVENTF_KEYUP
    user32.SendInput(1, ctypes.byref(u), ctypes.sizeof(INPUT))


def alt_tab_once() -> None:
    """向系统发一次 Alt+Tab（切到下一个窗口）。"""
    user32.keybd_event(0x12, 0, 0, 0)      # Alt down
    user32.keybd_event(0x09, 0, 0, 0)      # Tab down
    user32.keybd_event(0x09, 0, KEYEVENTF_KEYUP, 0)
    user32.keybd_event(0x12, 0, KEYEVENTF_KEYUP, 0)


# ---------------------------------------------------------------- 自定义热键
MOD_ALT, MOD_CONTROL, MOD_SHIFT = 0x1, 0x2, 0x4
VK = {"alt": 0x12, "ctrl": 0x11, "shift": 0x10, "win": 0x5B}


def parse_hotkey(spec: str):
    parts = [p.strip().lower() for p in spec.replace("+", " ").split()]
    mod, vk = 0, None
    modmap = {"alt": MOD_ALT, "ctrl": MOD_CONTROL, "shift": MOD_SHIFT, "win": 0x8}
    vkmap = {"f1": 0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73, "f5": 0x74,
             "f6": 0x75, "f7": 0x76, "f8": 0x77, "f9": 0x78, "f10": 0x79}
    for p in parts:
        if p in modmap:
            mod |= modmap[p]
        elif len(p) == 1:
            vk = ord(p.upper())
        else:
            vk = vkmap.get(p)
    return mod, vk


def register_hotkey(spec: str, hotkey_id: int = 1):
    mod, vk = parse_hotkey(spec)
    if vk is None:
        raise ValueError("无法解析热键: " + spec)
    if not user32.RegisterHotKey(None, hotkey_id, mod | 0x4000, vk):
        raise OSError("RegisterHotKey 失败（热键被占用）")
    return hotkey_id


def wait_hotkey(timeout: float | None = None) -> bool:
    """阻塞等一次热键（WM_HOTKEY）。"""
    msg = wt.MSG()
    deadline = None if timeout is None else time.time() + timeout
    while True:
        if deadline and time.time() > deadline:
            return False
        if user32.PeekMessageW(ctypes.byref(msg), None, 0x0312, 0x0312, 1):
            return msg.message == 0x0312
        time.sleep(0.02)


def main() -> int:
    ap = argparse.ArgumentParser(description="LockDown 切屏器")
    ap.add_argument("--target", default="", help="目标窗口标题片段（留空=取当前前台窗口）")
    ap.add_argument("--key", default="ctrl+alt+x", help="切屏热键，如 ctrl+alt+x")
    ap.add_argument("--exclude-capture", action="store_true",
                    help="让目标窗口对截图不可见（WDA_EXCLUDEFROMCAPTURE）")
    ap.add_argument("--list", action="store_true", help="列出当前窗口后退出")
    ap.add_argument("--once", action="store_true", help="只切一次并退出（测试用）")
    args = ap.parse_args()

    if args.list:
        for h, title, cls, size, iconic in list_windows():
            print(f"{h:#x}  {title[:48]:<48}  {cls:<28} {size} {'[min]' if iconic else ''}")
        return 0

    if args.once:
        hwnd = user32.GetForegroundWindow()
        t0 = time.time()
        return 0 if focus_window(hwnd) else 1

    hwnd, title = find_window(args.target) if args.target else (user32.GetForegroundWindow(), "")
    if args.target and not hwnd:
        print(f"[!] 未找到包含 '{args.target}' 的窗口，稍后热键触发时会重新查找")
    if args.exclude_capture and hwnd:
        print("[*] WDA_EXCLUDEFROMCAPTURE:", exclude_from_capture(hwnd, True))

    try:
        register_hotkey(args.key)
    except Exception as e:  # noqa: BLE001
        print("[!] 热键注册失败:", e)
        return 2
    print(f"[*] 切屏热键已注册: {args.key}  (Ctrl+C 结束)")

    try:
        while True:
            if wait_hotkey(0.5):
                h, t = find_window(args.target) if args.target else (user32.GetForegroundWindow(), "")
                if not h:
                    alt_tab_once()
                else:
                    focus_window(h)
                    if args.exclude_capture:
                        exclude_from_capture(h, True)
                print("[*] 切屏 ->", t or "(Alt+Tab)")
    except KeyboardInterrupt:
        print("\n[*] 结束")
    return 0


if __name__ == "__main__":
    sys.exit(main())
