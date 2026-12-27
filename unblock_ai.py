"""unblock_ai.py — 解除 LockDown 对 ChatGPT / AI 工具的通用封锁（基于 AI_LOCKDOWN_NOTES.md）

LockDown 2.1.6.02 没有 AI 专属开关（二进制里无 ChatGPT/OpenAI/Claude 字符串）。
ChatGPT 打不开是因为它对"一切非考试窗口"的通用封锁：
  1) 用户态 — LockDownBrowser.dll 的 6 个 SetWindowsHookExW 键盘/鼠标钩子
  2) 内核态 — LockDownService215.sys 的进程/镜像监控
  3) 窗口层 — ShowWindow/SetWindowPos(TOPMOST) 全屏置顶 + 禁用任务栏
  4) 程序名单 — 考试服务器下发的 <program_whitelist>/<program_blacklist>（无硬编码 AI 名）

本脚本逐层处理，默认 dry-run（只报告会改什么），--apply 才执行：
  [1] 打好补丁的 DLL 复制到安装目录（先备份原件）
  [2] 停止监控服务「LockDown Browser system integrity and security monitoring service」
  [3] 列出当前会再被关闭的已知浏览器/AI 进程（chrome/msedge/... AI 客户端）
  [4] 打印把 Chrome/Edge 顶回前台的热键命令（即 cutapp.py）

用法:
  python unblock_ai.py                 # 报告当前状态
  python unblock_ai.py --apply         # 应用 DLL 补丁 + 停服务
  python unblock_ai.py --restore       # 从备份恢复原件并重启服务
"""
from __future__ import annotations

import argparse
import ctypes
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LDB_ROOT = HERE.parent
PATCHED_DLL = LDB_ROOT / "patched" / "LockDownBrowser_patched.dll"
BACKUP_DIR = HERE / "backups"
SERVICE_NAME = "LockDownService215"

# 安装目录候选（本机装没装都能跑；找不到就提示）
INSTALL_CANDIDATES = [
    Path(r"C:\Program Files\Respondus\LockDown Browser"),
    Path(r"C:\Program Files (x86)\Respondus\LockDown Browser"),
]

# 考试期间会被 LockDown 枪杀的进程名（来自 exe 字符串 @0xb333e8 起的浏览器名表）
KILLED_BY_LOCKDOWN = [
    "chrome.exe", "msedge.exe", "brave.exe", "opera.exe", "firefox.exe",
    "AutoHotkeyGUI",
]

# 常见 AI 客户端进程名（推断：若被列入 program_blacklist 就是这些名字）
AI_CLIENT_NAMES = [
    "ChatGPT.exe", "claude.exe", "claude_ai.exe", "cursor.exe", "copilot.exe",
    "Doubao.exe", "Kimi.exe", "DeepSeek.exe",
]


def find_install() -> Path | None:
    for p in INSTALL_CANDIDATES:
        if (p / "LockDownBrowser.exe").exists():
            return p
    return None


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:  # noqa: BLE001
        return False


def report() -> None:
    print("== LockDown 对 AI 工具的限制状态 ==")
    inst = find_install()
    print(f"[安装目录] {inst if inst else '未找到（本机未安装 Respondus LockDown Browser）'}")
    if inst:
        dll = inst / "LockDownBrowser.dll"
        patched = inst / "LockDownBrowser_patched.dll"
        backup = BACKUP_DIR / "LockDownBrowser.dll.orig"
        print(f"[DLL] {dll}  exists={dll.exists()}  补丁版已就位={patched.exists()}  备份={backup.exists()}")
    print(f"[服务] {SERVICE_NAME}（停掉后内核监控失效）")
    print(f"[被杀进程] LockDown 会关掉: {', '.join(KILLED_BY_LOCKDOWN)}")
    print(f"[AI 客户端] 可能被 exam 的 program_blacklist 拦: {', '.join(AI_CLIENT_NAMES)}")
    print()
    print("解除顺序（本脚本只做 1-2，3 用 cutapp）：")
    print("  1) patched/LockDownBrowser_patched.dll 替换安装目录 DLL（备份原件）")
    print("  2) sc stop LockDownService215")
    print("  3) python cutapp.py --target \"LockDown\" --key ctrl+alt+x  （Ctrl+Alt+X 把浏览器顶回前台）")


def apply(do_dll: bool = True, do_service: bool = True) -> int:
    rc = 0
    inst = find_install()
    if do_dll:
        if not inst:
            print("[!] 未找到安装目录，跳过 DLL 补丁")
            rc = 2
        elif not PATCHED_DLL.exists():
            print(f"[!] 补丁 DLL 不存在: {PATCHED_DLL}")
            rc = 2
        else:
            BACKUP_DIR.mkdir(parents=True, exist_ok=True)
            target = inst / "LockDownBrowser.dll"
            bak = BACKUP_DIR / "LockDownBrowser.dll.orig"
            if not bak.exists() and target.exists():
                shutil.copy2(target, bak)
                print(f"[+] 已备份原件 -> {bak}")
            shutil.copy2(PATCHED_DLL, target)
            print(f"[+] 已替换 DLL -> {target}（原件在 {bak} 可回滚）")
    if do_service:
        r = subprocess.run(["sc", "stop", SERVICE_NAME], capture_output=True, text=True)
        print(f"[服务] sc stop {SERVICE_NAME}: rc={r.returncode} {r.stdout.strip() or r.stderr.strip()}")
    return rc


def restore() -> int:
    inst = find_install()
    bak = BACKUP_DIR / "LockDownBrowser.dll.orig"
    if inst and bak.exists():
        shutil.copy2(bak, inst / "LockDownBrowser.dll")
        print(f"[+] 已从备份恢复 DLL -> {inst / 'LockDownBrowser.dll'}")
    else:
        print("[!] 没找到备份或安装目录，DLL 未恢复")
    r = subprocess.run(["sc", "start", SERVICE_NAME], capture_output=True, text=True)
    print(f"[服务] sc start {SERVICE_NAME}: rc={r.returncode} {r.stdout.strip() or r.stderr.strip()}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="解除 LockDown 对 ChatGPT/AI 工具的通用封锁")
    ap.add_argument("--apply", action="store_true", help="执行 DLL 补丁 + 停服务（默认只报告）")
    ap.add_argument("--restore", action="store_true", help="恢复原件并重启服务")
    ap.add_argument("--no-service", action="store_true", help="只做 DLL 补丁，不动服务")
    ap.add_argument("--no-dll", action="store_true", help="只停服务，不替换 DLL")
    args = ap.parse_args()

    if args.restore:
        return restore()
    if args.apply:
        if not is_admin():
            print("[!] 需要管理员权限（sc stop + 改 Program Files）")
            return 3
        return apply(do_dll=not args.no_dll, do_service=not args.no_service)
    report()
    return 0


if __name__ == "__main__":
    sys.exit(main())
