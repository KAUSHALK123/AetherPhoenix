let cfg = { apiUrl: 'http://127.0.0.1:8765', token: '' };
let isExpanded = false;
let isRecording = false;
let pendingConfirmId = null;

const statusDot = document.getElementById('statusDot');
const statusLabel = document.getElementById('statusLabel');
const goalInput = document.getElementById('goalInput');
const drawer = document.getElementById('drawer');
const expandBtn = document.getElementById('expandBtn');
const logList = document.getElementById('logList');
const planBox = document.getElementById('planBox');
const confirmCard = document.getElementById('confirmCard');
const confirmTitle = document.getElementById('confirmTitle');
const confirmDetail = document.getElementById('confirmDetail');
const transcriptCard = document.getElementById('transcriptCard');
const transcriptEdit = document.getElementById('transcriptEdit');
const latencyHint = document.getElementById('latencyHint');
const scopeBanner = document.getElementById('scopeBanner');
const scopeText = document.getElementById('scopeText');
const changeQueryBtn = document.getElementById('changeQueryBtn');
const clarifyCard = document.getElementById('clarifyCard');
const clarifyQuestion = document.getElementById('clarifyQuestion');
const clarifyOptions = document.getElementById('clarifyOptions');
const memToggleBtn = document.getElementById('memToggleBtn');
let memoryEnabledState = true;
let confirmCountdownTimer = null;

function clearConfirmCountdown() {
  if (confirmCountdownTimer) {
    clearInterval(confirmCountdownTimer);
    confirmCountdownTimer = null;
  }
}

const energyShell = document.getElementById('energyShell');
const pill = document.getElementById('pill');
let doneSettleTimer = null;

function setStatus(st) {
  statusLabel.textContent = st;
  statusDot.className = `dot ${st}`;
  if (doneSettleTimer) {
    clearTimeout(doneSettleTimer);
    doneSettleTimer = null;
  }
  if (energyShell) {
    energyShell.dataset.state = st;
    if (st === 'done') {
      doneSettleTimer = setTimeout(() => {
        if (energyShell.dataset.state === 'done') {
          energyShell.dataset.state = 'idle';
          statusLabel.textContent = 'idle';
          statusDot.className = 'dot idle';
        }
      }, 1100);
    }
  }
}

function setExpanded(flag) {
  isExpanded = Boolean(flag);
  drawer.classList.toggle('open', isExpanded);
  if (pill) pill.classList.toggle('expanded', isExpanded);
  expandBtn.textContent = isExpanded ? '▴' : '▾';
  if (window.overlayAPI) window.overlayAPI.setExpanded(isExpanded);
}

async function apiPost(path, body) {
  return fetch(`${cfg.apiUrl}${path}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${cfg.token}`,
    },
    body: JSON.stringify(body),
  });
}

goalInput.addEventListener('focus', () => {
  if (window.overlayAPI) window.overlayAPI.allowFocus(true);
});

async function submitTextGoal() {
  const txt = goalInput.value.trim();
  if (!txt) return;
  setStatus('thinking');
  setExpanded(true);
  logList.innerHTML = '';
  const t0 = performance.now();
  await apiPost('/goal', { text: txt });
  latencyHint.textContent = `ack ${(performance.now() - t0).toFixed(0)} ms`;
  goalInput.value = '';
}

document.getElementById('sendBtn').onclick = submitTextGoal;
goalInput.addEventListener('keydown', (e) => {
  if (e.key === 'Enter') submitTextGoal();
});

let mediaRecorder = null;
let audioChunks = [];

document.getElementById('micBtn').onclick = async () => {
  isRecording = !isRecording;
  const micBtn = document.getElementById('micBtn');
  if (isRecording) {
    setStatus('listening');
    micBtn.textContent = '⏹';
    setExpanded(true);
    transcriptCard.style.display = 'block';
    transcriptEdit.value = 'Listening...';
    audioChunks = [];
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      mediaRecorder = new MediaRecorder(stream);
      mediaRecorder.ondataavailable = (e) => { if (e.data.size > 0) audioChunks.push(e.data); };
      mediaRecorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(audioChunks, { type: 'audio/webm' });
        const reader = new FileReader();
        reader.onloadend = async () => {
          const b64 = String(reader.result || '').split(',')[1] || '';
          if (!b64) return;
          transcriptEdit.value = 'Transcribing...';
          try {
            const resp = await apiPost('/goal/voice', { audio_b64: b64, ext: 'webm' });
            const data = await resp.json();
            const txt = data.transcript || '';
            transcriptEdit.value = txt;
            goalInput.value = txt;
            const div = document.createElement('div');
            div.className = 'log-item';
            div.textContent = `[Voice] "${txt}"`;
            logList.appendChild(div);
            transcriptEdit.focus();
          } catch (err) {
            transcriptEdit.value = '';
          }
        };
        reader.readAsDataURL(blob);
      };
      mediaRecorder.start();
    } catch (err) {
      transcriptEdit.value = '';
      transcriptEdit.focus();
    }
  } else {
    micBtn.textContent = '🎤';
    if (mediaRecorder && mediaRecorder.state !== 'inactive') {
      mediaRecorder.stop();
    } else {
      setStatus('idle');
    }
  }
};

document.getElementById('confirmTranscriptBtn').onclick = async () => {
  const val = transcriptEdit.value.trim();
  if (!val) return;
  transcriptCard.style.display = 'none';
  setStatus('thinking');
  await apiPost('/transcript/confirm', { confirmed_goal: val });
};

document.getElementById('stopBtn').onclick = async () => {
  setStatus('stopped');
  await apiPost('/control', { command: 'stop' });
};
document.getElementById('pauseBtn').onclick = () => apiPost('/control', { command: 'pause' });
document.getElementById('resumeBtn').onclick = () => apiPost('/control', { command: 'resume' });
expandBtn.onclick = () => setExpanded(!isExpanded);

changeQueryBtn.onclick = () => {
  goalInput.value = 'change it to ';
  goalInput.focus();
};

const providerSwitch = document.getElementById('providerSwitch');
if (providerSwitch) {
  providerSwitch.onchange = async () => {
    await apiPost('/provider/switch', { provider: providerSwitch.checked ? 'groq' : 'ollama' });
  };
}

memToggleBtn.onclick = async () => {
  memoryEnabledState = !memoryEnabledState;
  await apiPost('/memory/control', { command: memoryEnabledState ? 'on' : 'off' });
  memToggleBtn.textContent = memoryEnabledState ? 'Mem: ON' : 'Mem: OFF';
};

document.getElementById('forgetBtn').onclick = () => apiPost('/goal', { text: 'forget this' });
document.getElementById('clearMemBtn').onclick = async () => {
  await apiPost('/memory/control', { command: 'clear' });
  scopeBanner.style.display = 'block';
  scopeText.textContent = 'Memory cleared cleanly';
};

document.getElementById('approveBtn').onclick = async () => {
  if (!pendingConfirmId) return;
  const id = pendingConfirmId;
  pendingConfirmId = null;
  clearConfirmCountdown();
  confirmCard.style.display = 'none';
  await apiPost('/confirm', { request_id: id, approved: true });
};
document.getElementById('rejectBtn').onclick = async () => {
  if (!pendingConfirmId) return;
  const id = pendingConfirmId;
  pendingConfirmId = null;
  clearConfirmCountdown();
  confirmCard.style.display = 'none';
  await apiPost('/confirm', { request_id: id, approved: false });
};

function appendLogRow(entry) {
  const div = document.createElement('div');
  div.className = 'log-item';
  div.textContent = `Step ${entry.step}: [${entry.tool}] ${entry.action} -> ${entry.target} (${entry.result})`;
  logList.appendChild(div);
}

function connectWS() {
  const wsUrl = cfg.apiUrl.replace(/^http/, 'ws') + `/ws?token=${encodeURIComponent(cfg.token)}`;
  const ws = new WebSocket(wsUrl);
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.type === 'status') {
      setStatus(msg.status || 'idle');
    } else if (msg.type === 'transcript') {
      setExpanded(true);
      transcriptCard.style.display = 'block';
      transcriptEdit.value = msg.transcript || '';
    } else if (msg.type === 'plan') {
      setExpanded(true);
      planBox.style.display = 'block';
      planBox.innerHTML = '<b>Plan:</b> ' + (msg.steps || []).map((s) => `${s.step}. ${s.task} (${s.tool})`).join(' -> ');
    } else if (msg.type === 'action_log' && msg.entry) {
      setExpanded(true);
      appendLogRow(msg.entry);
    } else if (msg.type === 'confirm_required') {
      setExpanded(true);
      clearConfirmCountdown();
      pendingConfirmId = msg.request_id;
      let secs = Number(msg.timeout_s || 25);
      const baseTitle = `Confirm (${msg.risk_level}): ${msg.title}`;
      confirmTitle.textContent = `${baseTitle} [${secs}s]`;
      confirmDetail.textContent = msg.detail || '';
      confirmCard.style.display = 'block';
      confirmCountdownTimer = setInterval(() => {
        secs -= 1;
        if (secs <= 0) {
          clearConfirmCountdown();
          confirmTitle.textContent = `${baseTitle} [timed out]`;
        } else {
          confirmTitle.textContent = `${baseTitle} [${secs}s]`;
        }
      }, 1000);
    } else if (msg.type === 'confirm_timeout') {
      clearConfirmCountdown();
      pendingConfirmId = null;
      confirmCard.style.display = 'none';
    } else if (msg.type === 'form_info') {
      setExpanded(true);
      planBox.style.display = 'block';
      planBox.textContent = `${msg.message || ''}\n${msg.preview_table || ''}`;
    } else if (msg.type === 'scope_decision') {
      setExpanded(true);
      clarifyCard.style.display = 'none';
      const qPart = msg.concrete_query ? ` · Query: "${msg.concrete_query}"` : '';
      scopeText.textContent = `${msg.status_line || msg.scope}${qPart}`;
      scopeBanner.style.display = 'block';
    } else if (msg.type === 'clarification') {
      setExpanded(true);
      clarifyQuestion.textContent = msg.question || 'Choose an option:';
      clarifyOptions.innerHTML = '';
      (msg.options || []).forEach((opt) => {
        const b = document.createElement('button');
        b.className = 'primary';
        b.textContent = opt;
        b.onclick = async () => {
          clarifyCard.style.display = 'none';
          await apiPost('/clarify', { choice: opt });
        };
        clarifyOptions.appendChild(b);
      });
      clarifyCard.style.display = 'block';
    } else if (msg.type === 'auth_required') {
      setExpanded(true);
      setStatus('paused');
      scopeBanner.style.display = 'block';
      scopeText.textContent = `Human Takeover Required: ${msg.reason || msg.url}`;
    } else if (msg.type === 'completed') {
      setStatus(msg.result && msg.result.ok ? 'done' : 'failed');
    }
  };
  ws.onclose = () => setTimeout(connectWS, 1500);
}

(async () => {
  if (window.overlayAPI) {
    cfg = await window.overlayAPI.getConfig();
    window.overlayAPI.onFocusInput(() => {
      setStatus('listening');
      goalInput.focus();
    });
    window.overlayAPI.onEmergencyStopped(() => setStatus('stopped'));
  }
  connectWS();
})();
