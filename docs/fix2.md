# Fix 2 — Always-On-Top Floating Overlay & Browser CDP Attach

## 1. Electron vs Tauri (5-Line Justification)
We chose **Electron** over Tauri for the floating overlay (`overlay/`) because:
1. Node.js (`v22`) and `npm` are already installed on this machine, whereas Tauri requires installing the Rust/Cargo toolchain + MSVC C++ build tools.
2. Electron installs cleanly inside `overlay/` in ~24 seconds with zero global compiler setup.
3. Frameless transparent always-on-top floating windows (`alwaysOnTop: true, setVisibleOnAllWorkspaces`) and global hotkeys (`globalShortcut`) work out of the box across Windows desktops.
4. Renderer DOM manipulation and native `WebSocket`/`fetch` integration against our localhost FastAPI server are zero-boilerplate.
5. Swapping to a Tauri shell later requires no backend change because all IPC goes over the localhost HTTP/WebSocket contract (`api/server.py`).

## 2. Architecture
- **`api/server.py`**: FastAPI localhost service (`127.0.0.1:8765`) secured by `AETHER_OVERLAY_TOKEN` (Bearer header on HTTP routes and `?token=` on `/ws`), streaming `status`, `transcript`, `plan`, `action_log`, `confirm_required`, and `completed` events.
- **`overlay/`**: Compact Spotlight/Dynamic-Island pill (`560x72` collapsed, `560x430` expanded) floating above Chrome/Edge/Firefox or any desktop window.
  - **Summon / Hide Hotkey**: `Ctrl+Shift+Space` (drops `focusable` when collapsed & blurred so passive updates never steal focus from the user's browser).
  - **Emergency Stop Hotkey**: `Ctrl+Shift+Escape` (`POST /control` -> `{"command": "stop"}`).
  - **Controls**: Push-to-talk `Mic` toggle + editable transcript confirm card, focused goal input, Pause / Resume / Stop buttons, Approve / Reject safety confirmation card, live Plan badge, and Step Action Log.
- **`browser_engine/cdp_attach.py`**: Attaches `BrowserAdapter` to an existing user-launched Chromium/Chrome/Edge instance via Chrome DevTools Protocol (`--remote-debugging-port=9222`) and enumerates open tabs.

## 3. Running with a Throwaway CDP Browser Profile
Always use a dedicated throwaway user-data directory when testing browser automation:

### Windows (PowerShell)
```powershell
& "C:\Program Files\Google\Chrome\Application\chrome.exe" `
  --remote-debugging-port=9222 `
  --user-data-dir="$env:TEMP\aether-cdp-profile" `
  --no-first-run `
  --no-default-browser-check
```

### Start the Localhost API + Overlay
```powershell
$env:AETHER_OVERLAY_TOKEN = "local-dev-secret"
$env:AETHER_CDP_URL = "http://127.0.0.1:9222"
& "C:\Python313\python.exe" -m uvicorn api.server:app --host 127.0.0.1 --port 8765
```
In a second terminal (unset `ELECTRON_RUN_AS_NODE` if launching from an Electron-based IDE terminal):
```powershell
cd D:\PROJECTS\Major\overlay
Remove-Item Env:ELECTRON_RUN_AS_NODE -ErrorAction SilentlyContinue
$env:AETHER_OVERLAY_API = "http://127.0.0.1:8765"
$env:AETHER_OVERLAY_TOKEN = "local-dev-secret"
npx electron .
```
