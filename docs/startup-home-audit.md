# Startup Home Audit

- **Landing App:** `frontend/` (Vite dev server, default `http://localhost:5173`, started by `run_docker.bat` / `run_app.bat`).
- **Overlay:** `overlay/` (Electron pill talking to `api/server.py` on `http://127.0.0.1:8765`).
- **Controlled Browser:** Chrome launched with `--remote-debugging-port=9222` and dedicated profile, attached via Playwright CDP.
- **Current First Tab:** Opens `about:blank` or default Chrome page instead of `frontend/` (`home_url`).
