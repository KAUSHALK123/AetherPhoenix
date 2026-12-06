import React, { useEffect, useState } from 'react';
import { Brain, Database, Trash2 } from 'lucide-react';
import { Badge } from '../components/common/Badge';

interface MemoryItem {
  memory_id: string;
  memory_type: 'working' | 'episodic' | 'profile' | 'procedural';
  key: string;
  value: string;
  domain: string;
  importance: number;
}

export const MemoryPage: React.FC = () => {
  const [items, setItems] = useState<MemoryItem[]>([]);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editVal, setEditVal] = useState<string>('');

  const loadMemories = async () => {
    try {
      const res = await fetch('/api/v1/memory');
      if (res.ok) {
        const data = await res.json();
        setItems(data.items || []);
      }
    } catch {
      // ignore network error in offline view
    }
  };

  useEffect(() => {
    loadMemories();
  }, []);

  const handleDelete = async (id: string) => {
    await fetch(`/api/v1/memory/${id}`, { method: 'DELETE' });
    setItems((prev) => prev.filter((x) => x.memory_id !== id));
  };

  const handleSaveEdit = async (id: string) => {
    const res = await fetch(`/api/v1/memory/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ value: editVal }),
    });
    if (res.ok) {
      setEditingId(null);
      await loadMemories();
    }
  };

  const handleForgetAll = async () => {
    await fetch('/api/v1/memory/forget', { method: 'POST' });
    setItems([]);
  };

  return (
    <div className="space-y-6 p-6">
      <div className="flex items-center justify-between pb-4 border-b border-slate-800">
        <div>
          <h2 className="text-xl font-bold text-slate-100 flex items-center gap-2">
            <Brain className="w-5 h-5 text-sky-400" />
            Local Agent Memory (With Consent)
          </h2>
          <p className="text-xs text-slate-400">
            Working, episodic, user-approved profile, and procedural memory stored locally in SQLite
          </p>
        </div>

        <div className="flex items-center gap-3">
          <Badge variant="primary">LOCAL ONLY</Badge>
          <button
            onClick={handleForgetAll}
            className="px-3 py-1.5 rounded bg-rose-600 hover:bg-rose-500 text-xs text-white"
          >
            Forget All
          </button>
        </div>
      </div>

      <div className="glass-panel rounded-2xl p-6 border border-slate-800 space-y-4">
        <div className="text-xs font-mono uppercase text-slate-400 font-semibold flex items-center gap-2">
          <Database className="w-4 h-4 text-sky-400" />
          Stored Memory Items ({items.length})
        </div>

        <div className="space-y-3">
          {items.map((item) => (
            <div
              key={item.memory_id}
              className="glass-card rounded-xl p-4 border border-slate-800 flex flex-col md:flex-row md:items-center justify-between gap-3 font-mono text-xs"
            >
              <div className="flex-1">
                <span className="text-sky-400 font-bold">{item.key}</span>
                {editingId === item.memory_id ? (
                  <div className="flex gap-2 mt-1">
                    <input
                      value={editVal}
                      onChange={(e) => setEditVal(e.target.value)}
                      className="bg-slate-900 border border-slate-700 rounded px-2 py-1 text-slate-100 w-full"
                    />
                    <button onClick={() => handleSaveEdit(item.memory_id)} className="px-2 py-1 bg-emerald-600 rounded text-white">
                      Save
                    </button>
                  </div>
                ) : (
                  <p className="text-slate-300 font-sans text-xs mt-0.5">{item.value}</p>
                )}
              </div>

              <div className="flex items-center gap-2 shrink-0 text-slate-400">
                <Badge variant="neutral">{item.memory_type}</Badge>
                <button
                  onClick={() => {
                    setEditingId(item.memory_id);
                    setEditVal(item.value);
                  }}
                  className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-200"
                >
                  Edit
                </button>
                <button
                  onClick={() => handleDelete(item.memory_id)}
                  aria-label={`Delete ${item.key}`}
                  className="p-1 rounded bg-slate-800 hover:bg-rose-700 text-slate-200"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
