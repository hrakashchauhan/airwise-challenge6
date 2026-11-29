import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import App from './App';

function desktopNav() {
  return within(screen.getByRole('navigation', { name: 'Main navigation' }));
}

describe('AIRWISE guest experience', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.unstubAllGlobals();
    vi.stubEnv('VITE_DATA_MODE', 'demo');
    vi.stubEnv('VITE_API_BASE_URL', '');
    vi.stubEnv('VITE_SUPABASE_URL', '');
    vi.stubEnv('VITE_SUPABASE_PUBLISHABLE_KEY', '');
  });

  it('renders an explicitly labelled demo dashboard without measurements', async () => {
    render(<App />);
    expect((await screen.findAllByText('DEMO — NOT LIVE DATA')).length).toBeGreaterThan(0);
    expect(screen.getByText('No measurements in demo mode')).toBeInTheDocument();
    expect(screen.getByText('Your next actions')).toBeInTheDocument();
  });

  it('navigates to indoor guidance and asks relevant household questions', async () => {
    render(<App />);
    await userEvent.click(desktopNav().getByRole('button', { name: 'Indoor air' }));
    expect(screen.getByRole('heading', { name: 'A quick indoor-air check' })).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText(/Visible smoke is present/i));
    expect(screen.getByRole('heading', { name: 'Address the smoke source first' })).toBeInTheDocument();
    expect(screen.getByText('Indoor air has not been measured')).toBeInTheDocument();
  });

  it('supports manual city changes and shows the selected location', async () => {
    render(<App />);
    fireEvent.change(screen.getByLabelText('Selected city'), { target: { value: 'Mumbai' } });
    expect(await screen.findByRole('heading', { name: 'Mumbai' })).toBeInTheDocument();
  });

  it('shows a useful empty history state and saves a local check', async () => {
    render(<App />);
    await userEvent.click(desktopNav().getByRole('button', { name: 'History' }));
    expect(screen.getByText('No saved checks yet')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Go to overview' }));
    await userEvent.click(await screen.findByRole('button', { name: /Save this air check/ }));
    await userEvent.click(desktopNav().getByRole('button', { name: 'History' }));
    expect(screen.getByText('Delhi')).toBeInTheDocument();
    expect(screen.getAllByText('DEMO — NOT LIVE DATA').length).toBeGreaterThan(0);
  });

  it('uses a deterministic, honest answer in demo mode', async () => {
    render(<App />);
    await userEvent.click(desktopNav().getByRole('button', { name: 'Ask AIRWISE' }));
    await userEvent.type(screen.getByLabelText('Your question'), 'Should I open a window?');
    await userEvent.click(screen.getByRole('button', { name: /^Ask$/ }));
    expect(await screen.findByText(/no verified readings/i)).toBeInTheDocument();
  });

  it('keeps profile in guest mode and discloses unavailable authentication', async () => {
    render(<App />);
    await userEvent.click(desktopNav().getByRole('button', { name: 'Profile & privacy' }));
    expect(screen.getByText('Guest on this device')).toBeInTheDocument();
    expect(screen.getByText(/aren’t available in this build/i)).toBeInTheDocument();
  });

  it('supports keyboard navigation and action completion', async () => {
    render(<App />);
    const action = screen.getByRole('button', { name: /Mark completed: Check conditions/ });
    action.focus();
    expect(action).toHaveFocus();
    await userEvent.keyboard('{Enter}');
    expect(action).toHaveAttribute('aria-pressed', 'true');
  });

  it('keeps all primary journeys reachable from mobile navigation', async () => {
    render(<App />);
    const nav = within(screen.getByRole('navigation', { name: 'Mobile navigation' }));
    await userEvent.click(nav.getByRole('button', { name: 'Ask AIRWISE' }));
    expect(screen.getByRole('heading', { name: 'Ask AIRWISE', level: 2 })).toBeInTheDocument();
    await userEvent.click(nav.getByRole('button', { name: 'Profile & privacy' }));
    expect(screen.getByRole('heading', { name: 'Your preferences, your choice' })).toBeInTheDocument();
  });

  it('renders service failure as a labelled demo fallback', async () => {
    vi.stubEnv('VITE_DATA_MODE', 'live');
    vi.stubEnv('VITE_API_BASE_URL', 'http://localhost:8000');
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('Network down')));
    render(<App />);
    expect(await screen.findByRole('alert')).toHaveTextContent(/Showing the labelled demo state/);
    expect(await screen.findByText('No measurements in demo mode')).toBeInTheDocument();
  });

  it('renders live API forecast summary, plan, and grounded assistant answer when backend responds', async () => {
    vi.stubEnv('VITE_DATA_MODE', 'live');
    vi.stubEnv('VITE_API_BASE_URL', 'http://localhost:8000/api/v1');

    const mockFetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url === 'http://localhost:8000/api/v1/health') {
        return new Response(JSON.stringify({ status: 'ok', api_version: '1.0.0' }), { status: 200 });
      }
      if (url === 'http://localhost:8000/api/v1/source-status') {
        return new Response(
          JSON.stringify({
            sources: [{ provider: 'open_meteo_cams', status: 'available', last_success_at: null, note: 'Active' }],
          }),
          { status: 200 },
        );
      }
      if (url.startsWith('http://localhost:8000/api/v1/air/summary')) {
        return new Response(
          JSON.stringify({
            location: { latitude: 28.6139, longitude: 77.209, display_name: 'Delhi, Delhi (approximate city centre)' },
            record_type: 'forecast',
            source: {
              provider: 'open_meteo_cams',
              source_name: 'Open-Meteo Air Quality API (CAMS Global)',
              data_kind: 'model_forecast',
              model_name: 'CAMS Global',
              grid_resolution_km: 45,
              time_step_hours: 3,
            },
            retrieved_at: '2026-11-29T13:00:00Z',
            valid_time: '2026-11-29T13:00:00Z',
            pollutants: [
              { pollutant: 'pm2_5', value: 84.2, unit: 'μg/m³', averaging_period: '1h_model_step' },
              { pollutant: 'pm10', value: null, unit: 'μg/m³', averaging_period: '1h_model_step' },
            ],
            quality_status: 'partial',
            limitations: ['Modelled forecast (~45 km grid), not CPCB AQI.'],
          }),
          { status: 200 },
        );
      }
      if (url.startsWith('http://localhost:8000/api/v1/air/forecast')) {
        return new Response(
          JSON.stringify({
            record_type: 'forecast',
            source: {
              provider: 'open_meteo_cams',
              source_name: 'Open-Meteo Air Quality API (CAMS Global)',
              data_kind: 'model_forecast',
              model_name: 'CAMS Global',
              grid_resolution_km: 45,
              time_step_hours: 3,
            },
            retrieved_at: '2026-11-29T13:00:00Z',
            points: [
              {
                valid_time: '2026-11-29T14:00:00Z',
                pollutants: [{ pollutant: 'pm2_5', value: 88.1, unit: 'μg/m³', averaging_period: '1h_model_step' }],
              },
            ],
            limitations: ['Coarse model grid only.'],
          }),
          { status: 200 },
        );
      }
      if (url === 'http://localhost:8000/api/v1/plan') {
        return new Response(
          JSON.stringify({
            plan_id: 'plan-123',
            rule_version: 'airwise-rules-1.0.0',
            record_type: 'forecast',
            actions: [
              {
                id: 'ACT_1',
                title: 'Shift brisk walk to midday',
                why: 'Morning haze is elevated.',
                timing: 'Midday',
                effort: 'low',
                cost_band: 'no_cost',
                evidence_ids: ['E003'],
                limitations: ['Coarse model only.'],
              },
            ],
            limitations: ['Not medical advice.'],
          }),
          { status: 200 },
        );
      }
      if (url === 'http://localhost:8000/api/v1/assistant/message') {
        return new Response(
          JSON.stringify({
            answer: 'CAMS Global indicates elevated PM2.5.',
            evidence_ids: ['E004'],
            limitations: ['Runtime AI disabled.'],
            ai_enabled: false,
          }),
          { status: 200 },
        );
      }
      return new Response('{}', { status: 404 });
    });

    vi.stubGlobal('fetch', mockFetch);
    render(<App />);

    expect(await screen.findByText('84.2')).toBeInTheDocument();
    expect(screen.getByText('MODEL FORECAST')).toBeInTheDocument();
    expect(screen.getByText('Shift brisk walk to midday')).toBeInTheDocument();
    expect(screen.getAllByText(/API connected · v1.0.0/).length).toBeGreaterThan(0);

    await userEvent.click(desktopNav().getByRole('button', { name: 'Ask AIRWISE' }));
    await userEvent.type(screen.getByLabelText('Your question'), 'What does PM2.5 mean?');
    await userEvent.click(screen.getByRole('button', { name: /^Ask$/ }));
    expect(await screen.findByText(/CAMS Global indicates elevated PM2\.5/)).toBeInTheDocument();
  });

  it('never reports connected when /api/v1/health fails', async () => {
    vi.stubEnv('VITE_DATA_MODE', 'live');
    vi.stubEnv('VITE_API_BASE_URL', 'http://localhost:8000');
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response(JSON.stringify({ error: { code: 'DOWN', message: 'Unavailable' } }), { status: 503 })),
    );
    render(<App />);
    expect(await screen.findByText('AIRWISE API unavailable')).toBeInTheDocument();
    expect(screen.queryByText(/API connected/)).not.toBeInTheDocument();
  });
});
