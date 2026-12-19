import { render, screen } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { LiveBrowserPanel } from '../components/browser/LiveBrowserPanel';

describe('LiveBrowserPanel', () => {
  beforeEach(() => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          state: 'running',
          headed: false,
          last_frame_b64: 'AAAA',
          last_cursor: { x: 320, y: 240 },
          last_highlight: { x: 280, y: 220, width: 80, height: 40 },
          timeline: [
            {
              step_index: 1,
              total_steps: 2,
              action: 'click',
              narration: "Step 1 of 2: clicking 'Sign In'",
              reason: 'Submit login',
              timestamp: '2026-12-06T00:00:00Z',
            },
          ],
        }),
      }),
    );
  });

  it('renders Take over task pill, animated virtual cursor, highlight box, and narration', async () => {
    render(<LiveBrowserPanel />);
    expect(await screen.findByText(/Take over task/i)).toBeTruthy();
    expect(screen.getByTestId('live-panel-cursor')).toBeTruthy();
    expect(screen.getByTestId('live-panel-highlight')).toBeTruthy();
    expect(screen.getByText(/Step 1 of 2: clicking 'Sign In'/i)).toBeTruthy();
  });
});
