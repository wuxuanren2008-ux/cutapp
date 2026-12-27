# CutApp

LockDown 切屏器：一键把被 LockDown Browser 全屏窗口遮住的程序顶回前台。

基于对 **Respondus LockDown Browser 2.1.6.02** 的静态逆向结论构建（用户态输入钩子、
内核回调注册、UI 置顶锁屏三层机制），只做窗口层级操作：不写系统设置、不装驱动、不持久化。

## 用途

考试/测评时 LockDown Browser 会全屏置顶并把任务栏、切屏键都压住；CutApp 注册一个全局热键，
按下后把指定窗口（默认标题含 `LockDown`）用 `SetWindowPos(HWND_TOPMOST)` + `SetForegroundWindow`
提到最前，压过 LockDown 的全屏窗；找不到目标时退回一次 `Alt+Tab`。

## 下载

- **`CutApp.exe`**（切屏器，约 7 MB）和 **`UnblockAI.exe`**（解除工具，约 8 MB）：
  到 [Releases](../../releases/latest) 下载 v1.1.0，双击或用命令行运行。
- 或者用源码运行（只用 Python 标准库，Python 3.10+，无第三方依赖）：
  ```
  python cutapp.py --target "LockDown" --key ctrl+alt+x
  ```

## 用法

```
CutApp.exe --target "LockDown" --key ctrl+alt+x
```

| 参数 | 说明 |
|---|---|
| `--list` | 列出当前所有可见窗口（标题、类名、尺寸） |
| `--target STR` | 目标窗口标题片段（忽略大小写）；省略则用当前前台窗口 |
| `--key SPEC` | 切屏热键，形如 `ctrl+alt+x`、`alt+f4`；默认 `ctrl+alt+x` |
| `--exclude-capture` | 让**自己进程的**窗口对截图不可见（WDA_EXCLUDEFROMCAPTURE，Win10 2004+） |
| `--once` | 只把当前前台窗口顶置一次然后退出（冒烟用） |

快捷键触发后会把目标窗口顶到前台；再次按仍顶到同一窗口。

## 打包

```
build.bat
```
需要带 PyInstaller 的 Python 3.10+（`pip install pyinstaller`），
产物在 `dist\CutApp.exe` 和 `dist\UnblockAI.exe`。

## 自检

```
python smoke_test.py
```
验证窗口枚举、热键注册+触发、前台聚焦、WDA 开关，5 项全过输出 `RESULT: PASS`。

## 解除对 ChatGPT / AI 工具的封锁（`unblock_ai.py`）

LockDown 2.1.6.02 里**没有 AI 专属开关**（二进制里查不到 ChatGPT/OpenAI/Claude 等任何字符串）；
ChatGPT 被挡是"一切非考试窗口"的通用封锁。`unblock_ai.py` 按这三层处理：

```
UnblockAI.exe                     # 只报告状态（默认 dry-run）
UnblockAI.exe --profiles          # 扫描本机 profile 缓存，解析 program_whitelist / program_blacklist
UnblockAI.exe --apply             # 需要管理员：替换 patched DLL + sc stop LockDownService215
UnblockAI.exe --restore           # 从备份恢复原件 + 重启服务
```

做完 1-2 步后，用 `CutApp.exe`（Ctrl+Alt+X）把浏览器顶回前台即可访问 ChatGPT。
逆向证据见 `../AI_LOCKDOWN_NOTES.md`。

## 说明

- 本机运行 `CutApp.exe` 需要系统 TEMP 可写；若启动报 `Could not create temporary directory!`，
  检查 `%TEMP%` 目录权限或设置一个可写目录。
- `--exclude-capture` 只对调用方自己进程的窗口生效（对别的进程 Windows 返回 ERROR_ACCESS_DENIED）。
- 仅收集一个全局热键、做窗口置顶，本身不联网、不读写注册表。
