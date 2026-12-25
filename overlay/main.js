const { app, BrowserWindow, globalShortcut, ipcMain, screen } = require('electron');
const os = require('os');
const path = require('path');

// Avoid Windows Chrome/Electron shared GPU/HTTP disk-cache lock errors on restart
app.commandLine.appendSwitch('disable-gpu-shader-disk-cache');
app.setPath('sessionData', path.join(os.tmpdir(), `aether-overlay-${process.pid}`));

let win = null;
let expanded = false;
let isVisible = true;
let summonTimes = [];

const API_URL = process.env.AETHER_OVERLAY_API || 'http://127.0.0.1:8765';
const API_TOKEN = process.env.AETHER_OVERLAY_TOKEN || '';

function createOverlay() {
  const { width: sw } = screen.getPrimaryDisplay().workAreaSize;
  const w = 560;
  const h = 76;
  win = new BrowserWindow({
    width: w,
    height: h,
    x: Math.round((sw - w) / 2),
    y: 18,
    title: 'AetherPhoenix',
    icon: path.join(__dirname, '..', 'frontend', 'public', 'logo.png'),
    frame: false,
    transparent: true,
    backgroundColor: '#00000000',
    titleBarStyle: 'hidden',
    alwaysOnTop: true,
    resizable: false,
    skipTaskbar: true,
    hasShadow: false,
    focusable: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  // Stay above full-screen/other desktop windows without stealing focus on passive status updates
  win.setAlwaysOnTop(true, 'floating');
  win.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true });
  win.loadFile(path.join(__dirname, 'index.html'));

  win.on('blur', () => {
    // Drop focusable when collapsed & blurred so passive status updates never steal focus from browser
    if (win && !expanded) {
      win.setFocusable(false);
    }
  });
}

function toggleSummon() {
  if (!win) return;
  const t0 = performance.now();
  if (isVisible && win.isFocused()) {
    win.hide();
    isVisible = false;
    return;
  }
  win.setFocusable(true);
  win.show();
  win.focus();
  win.webContents.send('overlay:focus-input');
  isVisible = true;
  summonTimes.push(performance.now() - t0);
}

async function triggerEmergencyStop() {
  try {
    await fetch(`${API_URL}/control`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${API_TOKEN}`,
      },
      body: JSON.stringify({ command: 'stop' }),
    });
  } catch {
    // ignore if backend offline
  }
  if (win) {
    win.webContents.send('overlay:stopped');
  }
}

app.whenReady().then(() => {
  createOverlay();

  globalShortcut.register('CommandOrControl+Shift+Space', () => toggleSummon());
  globalShortcut.register('CommandOrControl+Shift+Escape', () => {
    triggerEmergencyStop();
  });

  ipcMain.handle('overlay:config', () => ({
    apiUrl: API_URL,
    token: API_TOKEN,
    hotkeySummon: 'Ctrl+Shift+Space',
    hotkeyStop: 'Ctrl+Shift+Escape',
  }));

  ipcMain.on('overlay:resize', (_evt, wantExpanded) => {
    if (!win) return;
    expanded = Boolean(wantExpanded);
    const bounds = win.getBounds();
    win.setBounds({ x: bounds.x, y: bounds.y, width: 560, height: expanded ? 430 : 72 });
  });

  ipcMain.on('overlay:allow-focus', (_evt, allow) => {
    if (!win) return;
    win.setFocusable(Boolean(allow));
    if (allow) win.focus();
  });

  if (process.argv.includes('--smoke')) {
    runSmokeCheck();
  } else if (process.argv.includes('--smoke-context')) {
    runSmokeContextCheck();
  } else if (process.argv.includes('--bench-summon')) {
    runBenchSummon();
  }
});

async function runSmokeContextCheck() {
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  win.webContents.once('did-finish-load', async () => {
    try {
      await wait(700);
      const scopeBannerText = await win.webContents.executeJavaScript("document.getElementById('scopeText').textContent");
      const clarifyQ = await win.webContents.executeJavaScript("document.getElementById('clarifyQuestion').textContent");
      const clarifyBtnCount = await win.webContents.executeJavaScript("document.getElementById('clarifyOptions').children.length");

      // Click first tappable clarification button -> triggers POST /clarify
      await win.webContents.executeJavaScript("document.querySelector('#clarifyOptions button')?.click(); true;");
      await wait(120);

      // Toggle memory OFF via UI button -> triggers POST /memory/control
      await win.webContents.executeJavaScript("document.getElementById('memToggleBtn').click(); true;");
      await wait(120);
      const memBtnText = await win.webContents.executeJavaScript("document.getElementById('memToggleBtn').textContent");

      console.log('SMOKE_CONTEXT:' + JSON.stringify({
        ok: true,
        scopeBannerText,
        clarifyQ,
        clarifyBtnCount,
        memBtnText,
      }));
      app.exit(0);
    } catch (err) {
      console.error('SMOKE_CONTEXT_ERROR:', err);
      app.exit(2);
    }
  });
}

async function runBenchSummon() {
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  win.webContents.once('did-finish-load', async () => {
    try {
      await wait(250);
      const samples = [];
      for (let i = 0; i < 20; i++) {
        win.hide();
        isVisible = false;
        const t0 = performance.now();
        toggleSummon();
        samples.push(performance.now() - t0);
        await wait(20);
      }
      console.log('BENCH_SUMMON:' + JSON.stringify({ samples }));
      app.exit(0);
    } catch (err) {
      console.error('BENCH_ERROR:', err);
      app.exit(2);
    }
  });
}

async function runSmokeCheck() {
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  win.webContents.once('did-finish-load', async () => {
    try {
      const collapsedBounds = win.getBounds();

      // Test non-focus-stealing blur when collapsed
      win.emit('blur');
      await wait(40);
      const focusableAfterCollapsedBlur = win.isFocusable();

      // Test hotkey toggleSummon speed (< 200 ms)
      const t0 = performance.now();
      toggleSummon();
      toggleSummon();
      const summonMs = performance.now() - t0;

      // Expand via UI button & check expanded height
      await win.webContents.executeJavaScript("if (!isExpanded) document.getElementById('expandBtn').click(); true;");
      await wait(120);
      const expandedBounds = win.getBounds();

      // Wait for WS events pushed by the Python smoke server
      await wait(700);

      const uiState = await win.webContents.executeJavaScript(`(() => ({
        planText: document.getElementById('planBox').textContent,
        logCount: document.getElementById('logList').children.length,
        confirmVisible: document.getElementById('confirmCard').style.display !== 'none',
        confirmTitle: document.getElementById('confirmTitle').textContent,
      }))()`);

      const alwaysOnTop = win.isAlwaysOnTop();

      // Approve the safety confirmation card via button click
      await win.webContents.executeJavaScript("document.getElementById('approveBtn').click(); true;");
      await wait(120);

      // Pause -> Resume -> Emergency Stop
      await win.webContents.executeJavaScript("document.getElementById('pauseBtn').click(); true;");
      await wait(80);
      await win.webContents.executeJavaScript("document.getElementById('resumeBtn').click(); true;");
      await wait(80);
      const tStop = performance.now();
      await triggerEmergencyStop();
      const stopMs = performance.now() - tStop;
      await wait(100);
      const statusText = await win.webContents.executeJavaScript("document.getElementById('statusLabel').textContent");

      console.log('SMOKE_RESULT:' + JSON.stringify({
        ok: true,
        alwaysOnTop,
        collapsedBounds,
        expandedBounds,
        focusableAfterCollapsedBlur,
        summonMs,
        stopMs,
        statusText,
        ...uiState,
      }));
      app.exit(0);
    } catch (err) {
      console.error('SMOKE_ERROR:', err);
      app.exit(2);
    }
  });
}

app.on('will-quit', () => {
  globalShortcut.unregisterAll();
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});
