"""smoke_test.py — cutapp 的运行时冒烟测试（不碰 LockDown 本体）。

验证：窗口枚举、热键注册+触发、置顶聚焦、WDA 排除截图开关。
"""
import ctypes
import sys
import threading
import time

sys.path.insert(0, ".")
import cutapp  # noqa: E402


def main() -> int:
    fails = 0

    # 1) 窗口枚举
    wins = cutapp.list_windows()
    print(f"[1] 枚举窗口: {len(wins)} 个", "OK" if wins else "FAIL")
    fails += 0 if wins else 1

    # 2) 热键注册 + 触发
    try:
        cutapp.register_hotkey("ctrl+alt+F9", 7)
        print("[2] 热键注册: OK")
    except Exception as e:  # noqa: BLE001
        print("[2] 热键注册: FAIL", e)
        fails += 1
        cutapp.register_hotkey = lambda *a, **k: 0

    def press():
        time.sleep(0.3)
        u = ctypes.windll.user32
        for vk in (0x11, 0x12, 0x78):
            u.keybd_event(vk, 0, 0, 0)
        for vk in (0x78, 0x12, 0x11):
            u.keybd_event(vk, 0, 2, 0)

    threading.Thread(target=press, daemon=True).start()
    hit = cutapp.wait_hotkey(2.0)
    print("[3] 热键触发:", "OK" if hit else "FAIL")
    fails += 0 if hit else 1

    # 3) 置顶聚焦
    hwnd = ctypes.windll.user32.GetForegroundWindow()
    ok = cutapp.focus_window(hwnd)
    time.sleep(0.2)
    same = ctypes.windll.user32.GetForegroundWindow() == hwnd
    print("[4] focus_window:", "OK" if ok else "FAIL", "| 前台保持:", same)
    fails += 0 if (ok or same) else 1

    # 4) WDA 开关 —— 必须在“自己进程的窗口”上测（对其他进程窗口返回 ERROR_ACCESS_DENIED=5）
    import tkinter as tk  # noqa: E402
    root = tk.Tk()
    root.title("cutapp_wda_test")
    root.geometry("300x160")
    root.update()
    own = ctypes.windll.user32.GetAncestor(root.winfo_id(), 2)
    on = cutapp.exclude_from_capture(own, True)
    off = cutapp.exclude_from_capture(own, False)
    root.destroy()
    print("[5] WDA exclude(own window):", "OK" if on and off else f"FAIL({on},{off})")
    fails += 0 if (on and off) else 1

    print("RESULT:", "PASS" if fails == 0 else f"{fails} FAIL")
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
