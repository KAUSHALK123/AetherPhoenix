import React, { useEffect, useState } from 'react';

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
  timestamp: string;
}

interface LiveBrowserPanelProps {
  onClose?: () => void;
}

export const LiveBrowserPanel: React.FC<LiveBrowserPanelProps> = ({ onClose }) => {
  const [state, setState] = useState<string>('idle');
  const [headed, setHeaded] = useState<boolean>(false);
  const [frameB64, setFrameB64] = useState<string | null>(null);
  const [cursor, setCursor] = useState<CursorPoint | null>(null);
  const [highlight, setHighlight] = useState<HighlightBox | null>(null);
  const [timeline, setTimeline] = useState<TimelineStep[]>([]);

  const sendControl = async (command: string, extra: Record<string, unknown> = {}) => {
    try {
      const res = await fetch('/api/v1/live-agent/control', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ command, ...extra }),
      });
      if (res.ok) {
        const data = await res.json();
        setState(data.state);
        setHeaded(data.headed);
      }
    } catch {
      // ignore offline errors
    }
  };

  useEffect(() => {
    let active = true;
    const poll = async () => {
      try {
        const res = await fetch('/api/v1/live-agent/status');
        if (!res.ok || !active) return;
        const data = await res.json();
        setState((prev) => (prev === (data.state || 'idle') ? prev : (data.state || 'idle')));
        setHeaded(Boolean(data.headed));
        if (data.last_frame_b64) {
          setFrameB64((prev) => (prev === data.last_frame_b64 ? prev : data.last_frame_b64));
        }
        setCursor(data.last_cursor || null);
        setHighlight(data.last_highlight || null);
        const nextTimeline = data.timeline || [];
        setTimeline((prev) => (prev.length === nextTimeline.length ? prev : nextTimeline));
      } catch {
        // ignore transient poll errors
      }
    };
    poll();
    const timer = setInterval(poll, 700);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);

  const latestStep = timeline.length > 0 ? timeline[timeline.length - 1] : null;
  const isTakeover = state === 'takeover';

  return (
    <div
      data-testid="live-browser-panel"
      className="flex flex-col h-full bg-slate-950/95 backdrop-blur-xl border-2 border-rose-500/40 rounded-3xl shadow-2xl overflow-hidden relative"
    >
      {/* Floating Gemini-style Top Pill */}
      <div className="absolute top-3 left-1/2 -translate-x-1/2 z-20 flex items-center gap-2 bg-slate-900/95 border border-slate-700/80 rounded-full px-3 py-1.5 shadow-xl">
        <button
          onClick={() => sendControl(isTakeover ? 'hand_back' : 'takeover')}
          className={`px-3 py-1 rounded-full text-xs font-medium transition-colors ${
            isTakeover
              ? 'bg-emerald-600 hover:bg-emerald-500 text-white'
              : 'bg-slate-800 hover:bg-slate-700 text-slate-100'
          }`}
        >
          {isTakeover ? '▶ Hand control back' : '⏸ Take over task'}
        </button>
        <button
          onClick={() => sendControl('step')}
          className="px-2.5 py-1 rounded-full bg-slate-800 hover:bg-slate-700 text-xs text-slate-200"
          title="Step once"
        >
          Step
        </button>
        <button
          onClick={() => sendControl('stop')}
          className="px-2.5 py-1 rounded-full bg-rose-600/90 hover:bg-rose-500 text-xs text-white"
          title="Stop agent"
        >
          Stop
        </button>
        <label className="flex items-center gap-1 text-[11px] text-slate-300 pl-1 cursor-pointer">
          <input
            type="checkbox"
            checked={headed}
            onChange={(e) => sendControl('headed', { headed: e.target.checked })}
          />
          <span>Headed</span>
        </label>
        {onClose && (
          <button
            onClick={onClose}
            className="ml-1 px-2 py-0.5 rounded-full text-xs text-slate-400 hover:text-white"
            aria-label="Close live browser"
          >
            ✕
          </button>
        )}
      </div>

      {/* Live Viewport + Dashboard-Layer Animated Mouse & Highlight Box */}
      <div className="flex-1 flex items-center justify-center bg-slate-950 p-3 pt-14 overflow-hidden">
        {frameB64 ? (
          <div className="relative inline-block w-full max-h-full">
            <img
              src={`data:image/png;base64,${frameB64}`}
              alt="Live agent browser screen"
              className="w-full h-auto max-h-[68vh] object-contain rounded-xl border border-slate-800"
            />
            {highlight && (
              <div
                data-testid="live-panel-highlight"
                className="transition-all duration-300 ease-out"
                style={{
                  position: 'absolute',
                  left: `${(highlight.x / 1280) * 100}%`,
                  top: `${(highlight.y / 720) * 100}%`,
                  width: `${(highlight.width / 1280) * 100}%`,
                  height: `${(highlight.height / 720) * 100}%`,
                  border: '2px solid #f59e0b',
                  borderRadius: '4px',
                  boxShadow: '0 0 10px rgba(245, 158, 11, 0.5)',
                  pointerEvents: 'none',
                }}
              />
            )}
            {cursor && (
              <div
                data-testid="live-panel-cursor"
                className="transition-all duration-300 ease-out"
                style={{
                  position: 'absolute',
                  left: `${(cursor.x / 1280) * 100}%`,
                  top: `${(cursor.y / 720) * 100}%`,
                  transform: 'translate(-2px, -2px)',
                  pointerEvents: 'none',
                }}
              >
                <svg width="20" height="20" viewBox="0 0 24 24" fill="#38bdf8" stroke="#ffffff" strokeWidth="1.8">
                  <path d="M4 2l16 10-7 2-3 7z" />
                </svg>
              </div>
            )}
          </div>
        ) : (
          <div className="text-center space-y-2 text-slate-400">
            <div className="w-8 h-8 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin mx-auto" />
            <p className="text-sm font-medium text-slate-200">Browsing for you...</p>
            <p className="text-xs text-slate-500">Live browser screen & mouse movements will appear here as steps execute.</p>
          </div>
        )}
      </div>

      {/* Bottom Narration Bar */}
      <div className="px-4 py-2.5 bg-slate-900/95 border-t border-slate-800 flex items-center justify-between text-xs">
        <div className="flex items-center gap-2 truncate">
          <span className={`w-2 h-2 rounded-full ${state === 'running' ? 'bg-emerald-400 animate-pulse' : 'bg-amber-400'}`} />
          <span className="text-slate-200 font-medium truncate">
            {latestStep ? latestStep.narration : `Agent status: ${state}`}
          </span>
        </div>
        <span className="text-slate-500 font-mono shrink-0 ml-2">{timeline.length} steps</span>
      </div>
    </div>
  );
};
