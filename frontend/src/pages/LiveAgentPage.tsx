import React, { useEffect, useState } from 'react';
import { permissionService } from '../services/permissionService';

interface CursorPoint {
  x: number;
  y: number;
}

interface HighlightBox {
  x: number;
  y: number;
  width: number;
  height: number;
}

interface TimelineStep {
  step_index: number;
  total_steps: number;
  action: string;
  narration: string;
  reason: string;
  status: string;
  timestamp: string;
  cursor?: CursorPoint | null;
  highlight_box?: HighlightBox | null;
  screenshot_b64?: string | null;
}

interface ApprovalCard {
  request_id: string;
  action_description: string;
  risk_level: string;
  screenshot_b64?: string | null;
  highlight_box?: HighlightBox | null;
}

export const LiveAgentPage: React.FC = () => {
  const [state, setState] = useState<string>('idle');
  const [headed, setHeaded] = useState<boolean>(false);
  const [speedMs, setSpeedMs] = useState<number>(250);
  const [frameB64, setFrameB64] = useState<string | null>(null);
  const [cursor, setCursor] = useState<CursorPoint | null>(null);
  const [highlight, setHighlight] = useState<HighlightBox | null>(null);
  const [timeline, setTimeline] = useState<TimelineStep[]>([]);
  const [approval, setApproval] = useState<ApprovalCard | null>(null);

  const sendControl = async (command: string, extra: Record<string, unknown> = {}) => {
    const res = await fetch('/api/v1/live-agent/control', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ command, ...extra }),
    });
    if (res.ok) {
      const data = await res.json();
      setState(data.state);
      setHeaded(data.headed);
      setSpeedMs(data.speed_ms);
    }
  };

  useEffect(() => {
    let active = true;
    const poll = async () => {
      try {
        const res = await fetch('/api/v1/live-agent/status');
        if (!res.ok || !active) return;
        const data = await res.json();
        setState(data.state);
        setHeaded(data.headed);
        setSpeedMs(data.speed_ms);
        if (data.last_frame_b64) setFrameB64(data.last_frame_b64);
        setCursor(data.last_cursor || null);
        setHighlight(data.last_highlight || null);
        setTimeline(data.timeline || []);
        setApproval(data.pending_approval || null);
      } catch {
        // ignore transient poll errors
      }
    };
    poll();
    const timer = setInterval(poll, 1000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);

  const handleApproval = async (approve: boolean) => {
    if (!approval) return;
    if (approve) {
      await permissionService.approvePermission(approval.request_id, 'Approved in Live Agent View');
    } else {
      await permissionService.rejectPermission(approval.request_id, 'Denied in Live Agent View');
    }
    setApproval(null);
  };

  return (
    <div className="p-6 space-y-6 text-slate-100">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Live Agent View</h1>
          <p className="text-sm text-slate-400">
            Status: <span className="font-mono text-emerald-400">{state}</span>
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button onClick={() => sendControl('pause')} className="px-3 py-1.5 rounded bg-amber-600 hover:bg-amber-500 text-sm">
            Pause
          </button>
          <button onClick={() => sendControl('step')} className="px-3 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-sm">
            Step once
          </button>
          <button onClick={() => sendControl('resume')} className="px-3 py-1.5 rounded bg-emerald-600 hover:bg-emerald-500 text-sm">
            Resume
          </button>
          <button onClick={() => sendControl('stop')} className="px-3 py-1.5 rounded bg-rose-600 hover:bg-rose-500 text-sm">
            Stop
          </button>
          <button
            onClick={() => sendControl(state === 'takeover' ? 'hand_back' : 'takeover')}
            className="px-3 py-1.5 rounded bg-violet-600 hover:bg-violet-500 text-sm"
          >
            {state === 'takeover' ? 'Hand Control Back' : 'Takeover (Login / OTP / CAPTCHA)'}
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-6 bg-slate-900/70 border border-slate-800 rounded-lg p-4">
        <label className="flex items-center gap-2 text-sm">
          <span>Speed ({speedMs} ms):</span>
          <input
            type="range"
            min={0}
            max={2000}
            step={50}
            value={speedMs}
            onChange={(e) => {
              const val = Number(e.target.value);
              setSpeedMs(val);
              sendControl('speed', { speed_ms: val });
            }}
          />
        </label>
        <label className="flex items-center gap-2 text-sm cursor-pointer">
          <input
            type="checkbox"
            checked={headed}
            onChange={(e) => sendControl('headed', { headed: e.target.checked })}
          />
          <span>Headed browser window</span>
        </label>
      </div>

      {approval && (
        <div className="bg-amber-950/50 border border-amber-500/60 rounded-lg p-4 space-y-3" data-testid="approval-card">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold text-amber-200">Approval Required ({approval.risk_level})</h2>
            <div className="flex gap-2">
              <button onClick={() => handleApproval(true)} className="px-3 py-1 rounded bg-emerald-600 text-sm">
                Approve
              </button>
              <button onClick={() => handleApproval(false)} className="px-3 py-1 rounded bg-rose-600 text-sm">
                Deny
              </button>
            </div>
          </div>
          <p className="text-sm text-slate-200">{approval.action_description}</p>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-slate-950 border border-slate-800 rounded-lg p-3 relative overflow-hidden min-h-[360px]">
          {frameB64 ? (
            <div className="relative inline-block w-full">
              <img
                src={`data:image/png;base64,${frameB64}`}
                alt="Live browser viewport"
                className="w-full h-auto rounded"
              />
              {highlight && (
                <div
                  data-testid="dashboard-highlight-box"
                  style={{
                    position: 'absolute',
                    left: `${(highlight.x / 1280) * 100}%`,
                    top: `${(highlight.y / 720) * 100}%`,
                    width: `${(highlight.width / 1280) * 100}%`,
                    height: `${(highlight.height / 720) * 100}%`,
                    border: '2px solid #f59e0b',
                    pointerEvents: 'none',
                  }}
                />
              )}
              {cursor && (
                <div
                  data-testid="dashboard-virtual-cursor"
                  style={{
                    position: 'absolute',
                    left: `${(cursor.x / 1280) * 100}%`,
                    top: `${(cursor.y / 720) * 100}%`,
                    width: 14,
                    height: 14,
                    borderRadius: '50%',
                    background: '#38bdf8',
                    border: '2px solid #fff',
                    transform: 'translate(-50%, -50%)',
                    pointerEvents: 'none',
                  }}
                />
              )}
            </div>
          ) : (
            <div className="h-80 flex items-center justify-center text-slate-500 text-sm">
              Waiting for live browser frames...
            </div>
          )}
        </div>

        <div className="bg-slate-900/70 border border-slate-800 rounded-lg p-4 space-y-3 max-h-[480px] overflow-y-auto">
          <h2 className="font-semibold text-slate-200">Step Timeline</h2>
          {timeline.length === 0 ? (
            <p className="text-xs text-slate-500">No steps recorded yet.</p>
          ) : (
            <ul className="space-y-2 text-xs">
              {timeline.map((s) => (
                <li key={`${s.step_index}-${s.timestamp}`} className="border-l-2 border-sky-500 pl-2 py-1">
                  <div className="font-medium text-slate-100">{s.narration}</div>
                  {s.reason && <div className="text-slate-400">Reason: {s.reason}</div>}
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
};
