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

function setStatus(st) {
  statusLabel.textContent = st;
  statusDot.className = `dot ${st}`;
}

function setExpanded(flag) {
  isExpanded = Boolean(flag);
  drawer.classList.toggle('open', isExpanded);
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

document.getElementById('micBtn').onclick = () => {
  isRecording = !isRecording;
  if (isRecording) {
    setStatus('listening');
    document.getElementById('micBtn').textContent = 'Stop Mic';
    setExpanded(true);
    transcriptCard.style.display = 'block';
    transcriptEdit.focus();
  } else {
    document.getElementById('micBtn').textContent = 'Mic';
    setStatus('idle');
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

document.getElementById('approveBtn').onclick = async () => {
  if (!pendingConfirmId) return;
  const id = pendingConfirmId;
  pendingConfirmId = null;
  confirmCard.style.display = 'none';
  await apiPost('/confirm', { request_id: id, approved: true });
};
document.getElementById('rejectBtn').onclick = async () => {
  if (!pendingConfirmId) return;
  const id = pendingConfirmId;
  pendingConfirmId = null;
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
      pendingConfirmId = msg.request_id;
      confirmTitle.textContent = `Confirm (${msg.risk_level}): ${msg.title}`;
      confirmDetail.textContent = msg.detail || '';
      confirmCard.style.display = 'block';
    } else if (msg.type === 'form_info') {
      setExpanded(true);
      planBox.style.display = 'block';
      planBox.textContent = `${msg.message || ''}\n${msg.preview_table || ''}`;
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
