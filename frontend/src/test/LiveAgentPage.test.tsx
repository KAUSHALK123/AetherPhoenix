import { render, screen } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { LiveAgentPage } from '../pages/LiveAgentPage';

describe('LiveAgentPage', () => {
  beforeEach(() => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          run_id: 'r1',
          state: 'running',
          headed: false,
          speed_ms: 250,
          last_frame_b64: 'AAAA',
          last_cursor: { x: 100, y: 200 },
          last_highlight: { x: 80, y: 180, width: 40, height: 30 },
          pending_approval: {
            request_id: 'req-1',
            action_description: 'Submit registration form',
            risk_level: 'HIGH',
          },
          timeline: [
            {
              step_index: 1,
              total_steps: 3,
              action: 'type',
              narration: "Step 1 of 3: typing 'Alice' into 'Full Name'",
              reason: 'Fill name field',
              status: 'completed',
              timestamp: '2026-12-06T00:00:00Z',
            },
          ],
        }),
      }),
    );
  });

  it('renders controls, dashboard-layer cursor/highlight, timeline, and approval card', async () => {
    render(<LiveAgentPage />);
    expect(await screen.findByText(/Step 1 of 3/i)).toBeTruthy();
    expect(screen.getByText('Pause')).toBeTruthy();
    expect(screen.getByText('Step once')).toBeTruthy();
    expect(screen.getByText('Resume')).toBeTruthy();
    expect(screen.getByText('Stop')).toBeTruthy();
    expect(screen.getByTestId('dashboard-virtual-cursor')).toBeTruthy();
    expect(screen.getByTestId('dashboard-highlight-box')).toBeTruthy();
    expect(screen.getByTestId('approval-card')).toBeTruthy();
  });
});
