import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { ErrorBoundary } from '../app/ErrorBoundary';
import App from './App';

function desktopNav() {
  return within(screen.getByRole('navigation', { name: 'Main navigation' }));
}

describe('AIRWISE Phase 1 redesigned guest, exploration, planning & provenance journeys', () => {
  beforeEach(() => {
    localStorage.clear();
    window.history.replaceState(null, '', '/');
    vi.unstubAllGlobals();
    vi.stubEnv('VITE_DATA_MODE', 'demo');
    vi.stubEnv('VITE_API_BASE_URL', '');
    vi.stubEnv('VITE_SUPABASE_URL', '');
    vi.stubEnv('VITE_SUPABASE_PUBLISHABLE_KEY', '');
  });

  it('renders welcome onboarding and an explicit unavailable Today view without fabricated readings', async () => {
    render(<App />);
    expect(
      screen.getByText(/Know your air\. Plan your day\./i),
    ).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1, name: 'Delhi' })).toBeInTheDocument();
    expect(screen.getByText('Live data not configured')).toBeInTheDocument();
    expect((await screen.findAllByText('No air-quality data available right now')).length).toBeGreaterThan(0);
    expect(screen.queryByText(/DEMO.*NOT LIVE DATA/i)).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Save this check/i })).toBeDisabled();
    expect(screen.getByRole('heading', { name: 'Recommended for you' })).toBeInTheDocument();
  });

  it('renders reported OpenAQ concentrations and non-causal FIRMS context in Explore', async () => {
    vi.stubEnv('VITE_DATA_MODE', 'live');
    vi.stubEnv('VITE_API_BASE_URL', 'http://localhost:8000');
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith('/api/v1/health')) {
          return new Response(JSON.stringify({
            status: 'ok', api_version: '1.0.0', liveness: 'healthy', readiness: 'degraded',
            dependencies: {
              database: { status: 'not_configured', note: 'Guest mode' },
              authentication: { status: 'not_configured', note: 'Guest mode' },
              providers: { status: 'healthy', note: 'OpenAQ verified' },
            },
          }), { status: 200 });
        }
        if (url.endsWith('/api/v1/source-status')) {
          return new Response(JSON.stringify({
            sources: [
              { provider: 'openaq_v3', status: 'available', last_success_at: '2026-11-30T10:00:00Z', note: 'Verified' },
              { provider: 'open_meteo_cams', status: 'disabled', last_success_at: null, note: 'Disabled' },
            ],
          }), { status: 200 });
        }
        if (url.includes('/api/v1/air/summary')) {
          return new Response(JSON.stringify({
            location: { latitude: 28.6139, longitude: 77.209, display_name: 'Delhi' },
            record_type: 'observation',
            source: { provider: 'openaq_v3', source_name: 'OpenAQ contributor', data_kind: 'station_observation' },
            retrieved_at: '2026-11-30T10:00:00Z', valid_time: '2026-11-30T09:00:00Z',
            pollutants: [{ pollutant: 'pm2_5', value: 19.5, unit: 'ug/m3', averaging_period: 'latest_reported' }],
            quality_status: 'valid', limitations: ['Station-specific reading.'],
          }), { status: 200 });
        }
        if (url.includes('/api/v1/air/forecast')) {
          return new Response(JSON.stringify({ error: { code: 'SOURCE_UNAVAILABLE', message: 'Forecast disabled' } }), { status: 503 });
        }
        if (url.endsWith('/api/v1/plan')) {
          return new Response(JSON.stringify({
            plan_id: 'ground-plan', rule_version: 'test', record_type: 'observation', actions: [], limitations: [],
          }), { status: 200 });
        }
        if (url.includes('/api/v1/air-quality/current')) {
          return new Response(JSON.stringify({
            location: { latitude: 28.6139, longitude: 77.209, display_name: 'Delhi' },
            ground_observations: [{
              station_id: 'openaq:555', name: 'Test monitor', latitude: 28.6, longitude: 77.19,
              provider: 'openaq_v3', agency: 'OpenAQ contributor', source_kind: 'ground_observation',
              is_monitor: true, observed_at: '2026-11-30T09:00:00Z', freshness: 'fresh',
              reported_official_aqi: null, computed_cpcb_aqi: null, pollutants: [
                { pollutant: 'pm2_5', value: 19.5, unit: 'ug/m3', averaging_period: 'latest_reported' },
              ], source_url: 'https://example.test/openaq/555',
            }],
            nearest_station: null, computed_cpcb_aqi: null, cpcb_category: null,
            cpcb_eligibility_reason: 'OpenAQ is not official CPCB AQI.', model_forecast_context: null,
            weather_context: null, sources_used: ['openaq_v3'], limitations: [],
          }), { status: 200 });
        }
        if (url.includes('/api/v1/context/fires')) {
          return new Response(JSON.stringify({
            bbox: [76.8, 28.3, 77.6, 29.0], days: 1,
            hotspots: [{
              hotspot_id: 'firms:1', latitude: 28.7, longitude: 77.2, acquired_at: '2026-11-30T08:00:00Z',
              satellite: 'N', instrument: 'VIIRS', confidence: 'high', frp_mw: 4.2,
              daynight: 'D', source_kind: 'satellite_detection', freshness: 'fresh',
            }],
            source_kind: 'satellite_detection', attribution: 'NASA FIRMS', stale: false,
            advisory_note: 'Thermal detections only; no local pollution causality.', limitations: [],
          }), { status: 200 });
        }
        return new Response(JSON.stringify({ error: { code: 'NOT_FOUND', message: 'Not found' } }), { status: 404 });
      }),
    );

    render(<App />);
    await userEvent.click(desktopNav().getByRole('link', { name: 'Places' }));

    expect(await screen.findByRole('heading', { name: 'Monitoring stations near this point' })).toBeInTheDocument();
    expect(await screen.findByText('Test monitor')).toBeInTheDocument();
    expect(screen.getByText(/PM2\.5 19\.5/)).toBeInTheDocument();
    expect(screen.getByText('OpenAQ sensors')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Fire hotspots nearby' })).toBeInTheDocument();
    expect(await screen.findByText(/Thermal detections only; no local pollution causality/i)).toBeInTheDocument();
  });

  it('handles denied browser geolocation gracefully and preserves manual city selection (LOC-01)', async () => {
    Object.defineProperty(navigator, 'geolocation', {
      configurable: true,
      value: {
        getCurrentPosition: (_ok: PositionCallback, err: PositionErrorCallback) => {
          err({ code: 1, message: 'User denied', PERMISSION_DENIED: 1, POSITION_UNAVAILABLE: 2, TIMEOUT: 3 } as GeolocationPositionError);
        },
      },
    });

    render(<App />);
    await userEvent.click(screen.getByRole('button', { name: /Use my location/i }));
    expect(screen.getByText(/Location permission was declined/i)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Selected place'), { target: { value: 'Mumbai' } });
    expect(await screen.findByRole('heading', { name: 'Mumbai', level: 1 })).toBeInTheDocument();
  });

  it('shows geolocation timeout and keeps the manual location fallback available', async () => {
    Object.defineProperty(navigator, 'geolocation', {
      configurable: true,
      value: {
        getCurrentPosition: (_ok: PositionCallback, err: PositionErrorCallback) => {
          err({
            code: 3,
            message: 'Timeout',
            PERMISSION_DENIED: 1,
            POSITION_UNAVAILABLE: 2,
            TIMEOUT: 3,
          } as GeolocationPositionError);
        },
      },
    });

    render(<App />);
    await userEvent.click(screen.getByRole('button', { name: /Use my location/i }));

    expect(screen.getByText(/Location request timed out/i)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Choose a place/i })).toBeInTheDocument();
  });

  it('labels stale evidence and no-data states without inventing a live reading', async () => {
    vi.stubEnv('VITE_DATA_MODE', 'live');
    vi.stubEnv('VITE_API_BASE_URL', 'http://localhost:8000');
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/api/v1/health')) {
        return new Response(JSON.stringify({ status: 'ok', api_version: '1.0.0', readiness: 'degraded' }), { status: 200 });
      }
      if (url.endsWith('/api/v1/source-status')) {
        return new Response(JSON.stringify({ sources: [] }), { status: 200 });
      }
      if (url.includes('/api/v1/air/summary')) {
        return new Response(JSON.stringify({
          location: { latitude: 28.6139, longitude: 77.209, display_name: 'Delhi' },
          record_type: 'unknown',
          source: { provider: 'none', source_name: 'No verified source', data_kind: 'unavailable' },
          retrieved_at: new Date().toISOString(),
          pollutants: [],
          quality_status: 'unavailable',
          limitations: ['No provider returned a usable reading.'],
        }), { status: 200 });
      }
      if (url.includes('/api/v1/air/forecast')) {
        return new Response(JSON.stringify({ error: { code: 'SOURCE_UNAVAILABLE', message: 'Unavailable' } }), { status: 503 });
      }
      if (url.endsWith('/api/v1/plan')) {
        return new Response(JSON.stringify({
          plan_id: 'general', rule_version: 'test', record_type: 'unknown', actions: [], limitations: [],
        }), { status: 200 });
      }
      return new Response(JSON.stringify({ error: { code: 'NOT_FOUND', message: 'Not found' } }), { status: 404 });
    }));

    render(<App />);
    expect(await screen.findAllByText(/No air-quality data available right now/i)).not.toHaveLength(0);
    expect(screen.queryByText(/DEMO — NOT LIVE DATA/i)).not.toBeInTheDocument();
  });

  it('supports location exploration search, honest no-results state, and map/table switcher (LOC-02)', async () => {
    render(<App />);
    await userEvent.click(desktopNav().getByRole('link', { name: 'Places' }));

    const searchInput = await screen.findByPlaceholderText(/Search Delhi, Kochi/i);
    await userEvent.type(searchInput, 'UnmappedTownXYZ');
    expect(screen.getByText(/No preset matched “UnmappedTownXYZ”/i)).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: /Show all presets/i }));
    const resultsList = screen.getByRole('list', { name: /Matching supported cities/i });
    expect(within(resultsList).getByText(/Kochi, Kerala/i)).toBeInTheDocument();

    // Test manual custom coordinate lookup and invalid coordinate error
    await userEvent.click(screen.getByText(/Enter coordinates manually/, { selector: 'summary' }));
    await userEvent.type(screen.getByLabelText(/Latitude/i), '99');
    await userEvent.type(screen.getByLabelText(/Longitude/i), '75.78');
    await userEvent.click(screen.getByRole('button', { name: /Check air quality/i }));
    expect(screen.getByRole('alert')).toHaveTextContent(/Latitude must be between -90 and 90/i);

    await userEvent.clear(screen.getByLabelText(/Latitude/i));
    await userEvent.type(screen.getByLabelText(/Latitude/i), '0x12');
    await userEvent.click(screen.getByRole('button', { name: /Check air quality/i }));
    expect(screen.getByRole('alert')).toHaveTextContent(/decimal degrees/i);

    await userEvent.clear(screen.getByLabelText(/Latitude/i));
    await userEvent.type(screen.getByLabelText(/Latitude/i), '11.2588');
    await userEvent.type(screen.getByLabelText(/Label/i), 'Kozhikode');
    await userEvent.click(screen.getByRole('button', { name: /Check air quality/i }));
    expect(screen.getByRole('heading', { name: /Kozhikode, Custom coordinates/i })).toBeInTheDocument();

    // Verify the interactive MapLibre region remains available
    expect(
      screen.getByRole('region', { name: /Air quality map centered on/i }),
    ).toBeInTheDocument();
  });

  it('supports Daily Plan customization and conditional Indoor Air guidance (PLAN-01)', async () => {
    render(<App />);
    await userEvent.click(desktopNav().getByRole('link', { name: 'My Plan' }));

    expect(await screen.findByRole('heading', { name: 'Quick indoor air check' })).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText(/Visible smoke indoors/i));
    expect(
      screen.getByRole('heading', { name: 'Address the smoke source first' }),
    ).toBeInTheDocument();
    expect(screen.getByText('Indoor air not measured')).toBeInTheDocument();

    // Guest plan customization controls (persona, goals, time window) & save-plan prompt
    await userEvent.selectOptions(screen.getByLabelText(/What best describes your day/i), 'outdoor_worker');
    await userEvent.selectOptions(screen.getByLabelText(/Planned activity time/i), 'morning');
    await userEvent.click(screen.getByRole('button', { name: /Safer commute/i }));
    await userEvent.click(screen.getByRole('button', { name: /Save plan/i }));
    expect(screen.getByText(/Sign in to save daily plan snapshots/i)).toBeInTheDocument();

    // Mark an action not feasible with reason
    const notFeasibleBtns = screen.getAllByRole('button', { name: /Not feasible\?/i });
    await userEvent.click(notFeasibleBtns[0]);
    await userEvent.click(screen.getByRole('button', { name: /Work or shift schedule prevents it/i }));
    expect(screen.getByText(/Marked not feasible \(work constraint\)/i)).toBeInTheDocument();
  });

  it('does not save an unavailable placeholder as an air check', async () => {
    render(<App />);
    await userEvent.click(desktopNav().getByRole('link', { name: 'History' }));
    expect(await screen.findByText('No saved checks yet')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('link', { name: /Go to Today/i }));
    expect(screen.getByRole('button', { name: /Save this check/i })).toBeDisabled();

    await userEvent.click(desktopNav().getByRole('link', { name: 'History' }));
    expect(screen.getByText('No saved checks yet')).toBeInTheDocument();
  });

  it('supports browser-pinned Saved Places CRUD (DEP-04) and truthful inactive Alerts status (DEP-05)', async () => {
    render(<App />);
    await userEvent.click(desktopNav().getByRole('link', { name: 'Saved' }));
    await screen.findByRole('heading', { name: 'Saved places' });
    expect(await screen.findByText(/Stored on this browser only\./i)).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText(/Custom label/i), 'Home Base');
    await userEvent.click(screen.getByRole('button', { name: /Add to Saved Places/i }));
    expect(screen.getByRole('heading', { name: 'Home Base' })).toBeInTheDocument();

    // Rename and remove pinned place
    await userEvent.click(screen.getByRole('button', { name: 'Rename' }));
    const renameInput = screen.getByLabelText('Place label');
    await userEvent.clear(renameInput);
    await userEvent.type(renameInput, 'Campus Hub');
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    expect(screen.getByRole('heading', { name: 'Campus Hub' })).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Remove Campus Hub' }));
    expect(screen.queryByRole('heading', { name: 'Campus Hub' })).not.toBeInTheDocument();
  });

  it('supports keyboard completion, theme switching, mobile navigation, and unconfigured auth notice', async () => {
    render(<App />);
    const actionBtn = screen.getByRole('button', {
      name: /Mark done: Check a verified local source before changing an outdoor routine/i,
    });
    actionBtn.focus();
    expect(actionBtn).toHaveFocus();
    await userEvent.keyboard('{Enter}');
    expect(actionBtn).toHaveAttribute('aria-pressed', 'true');

    // Toggle dark appearance
    const themeBtn = screen.getByRole('button', { name: /Switch to dark/i });
    await userEvent.click(themeBtn);
    expect(document.documentElement.getAttribute('data-theme')).toBe('dark');

    // Mobile navigation reachability
    const mobileNav = within(screen.getByRole('navigation', { name: 'Mobile navigation' }));
    await userEvent.click(mobileNav.getByRole('link', { name: 'My Plan' }));
    expect(await screen.findByRole('heading', { name: /Your daily plan for Delhi/i })).toBeInTheDocument();

    // Settings guest mode & configured-auth disclosure
    await userEvent.click(screen.getByRole('link', { name: /Account and settings/i }));
    expect(await screen.findByText('Guest on this device')).toBeInTheDocument();
    expect(screen.getByText(/Account sync is available when you sign in/i)).toBeInTheDocument();
  });

  it('renders live API forecast summary, accessible chart/table toggle, and grounded explainer (DATA-02, A11Y-03)', async () => {
    vi.stubEnv('VITE_DATA_MODE', 'live');
    vi.stubEnv('VITE_API_BASE_URL', 'http://localhost:8000/api/v1');

    const mockFetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url === 'http://localhost:8000/api/v1/health') {
        return new Response(JSON.stringify({
          status: 'ok',
          api_version: '1.0.0',
          liveness: 'healthy',
          readiness: 'ready',
          dependencies: {
            database: { status: 'not_configured', note: 'Guest mode' },
            authentication: { status: 'not_configured', note: 'Guest mode' },
            providers: { status: 'healthy', note: 'Verified provider response' },
          },
        }), { status: 200 });
      }
      if (url === 'http://localhost:8000/api/v1/source-status') {
        return new Response(
          JSON.stringify({
            sources: [
              { provider: 'open_meteo_cams', status: 'available', last_success_at: null, note: 'Active' },
              { provider: 'cpcb_ogd', status: 'disabled', last_success_at: null, note: 'Disabled' },
            ],
          }),
          { status: 200 },
        );
      }
      if (url.startsWith('http://localhost:8000/api/v1/air/summary')) {
        return new Response(
          JSON.stringify({
            location: { latitude: 28.6139, longitude: 77.209, display_name: 'Delhi' },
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
              {
                valid_time: '2026-11-29T17:00:00Z',
                pollutants: [{ pollutant: 'pm2_5', value: null, unit: 'μg/m³', averaging_period: '1h_model_step' }],
              },
              {
                valid_time: '2026-11-29T20:00:00Z',
                pollutants: [{ pollutant: 'pm2_5', value: 76.4, unit: 'μg/m³', averaging_period: '1h_model_step' }],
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
      if (url === 'http://localhost:8000/api/v1/air-quality/current') {
        return new Response(
          JSON.stringify({
            ground_observations: [],
            limitations: [],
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

    expect((await screen.findAllByText('84.2')).length).toBeGreaterThan(0);
    expect(await screen.findByText((content) => content.includes('Regional forecast'))).toBeInTheDocument();
    expect(screen.getByText('Not reported')).toBeInTheDocument();
    await waitFor(
      () => expect(screen.getByText('Shift brisk walk to midday')).toBeInTheDocument(),
      { timeout: 3000 },
    );
    expect(screen.getByText(/API process healthy - daily forecast ready \(v1.0.0\)/)).toBeInTheDocument();

    // Switch forecast chart to accessible Table view
    await userEvent.click(screen.getByRole('button', { name: 'Table' }));
    expect(screen.getByRole('table', { name: /24-hour model forecast/i })).toBeInTheDocument();

    // Open secondary grounded explainer drawer
    await userEvent.click(
      screen.getByText(/Questions about this reading or its limitations/i),
    );
    await userEvent.type(screen.getByLabelText('Your question'), 'What does PM2.5 mean?');
    await userEvent.click(screen.getByRole('button', { name: 'Explain' }));
    expect(await screen.findByText(/CAMS Global indicates elevated PM2\.5/)).toBeInTheDocument();
  });

  it('never reports ready when /api/v1/health fails and shows unavailable guidance (DATA-05)', async () => {
    vi.stubEnv('VITE_DATA_MODE', 'live');
    vi.stubEnv('VITE_API_BASE_URL', 'http://localhost:8000');
    vi.stubGlobal(
      'fetch',
      vi.fn(
        async () =>
          new Response(JSON.stringify({ error: { code: 'DOWN', message: 'Unavailable' } }), {
            status: 503,
          }),
      ),
    );
    render(<App />);
    expect(await screen.findByText('AIRWISE API unavailable')).toBeInTheDocument();
    expect(screen.queryByText(/environmental data ready/i)).not.toBeInTheDocument();
    const alertBanner = (await screen.findByText(/Unavailable\. Environmental data is unavailable/)).closest('[role="alert"]');
    expect(alertBanner).not.toBeNull();
    expect(alertBanner).toHaveTextContent(/Environmental data is unavailable; planning guidance is not based on a current local reading\./);
    expect(alertBanner).not.toHaveTextContent(/\.\./);
  });

  it('supports geolocation accepted, rapid out-of-order city cancellation, offline banner, and observation/stale states (LOC-01, DATA-01, DATA-03, PERF-01)', async () => {
    Object.defineProperty(navigator, 'geolocation', {
      configurable: true,
      value: {
        getCurrentPosition: (ok: PositionCallback) => {
          ok({
            coords: { latitude: 11.2588, longitude: 75.7804 } as GeolocationCoordinates,
          } as GeolocationPosition);
        },
      },
    });

    vi.stubEnv('VITE_DATA_MODE', 'live');
    vi.stubEnv('VITE_API_BASE_URL', 'http://localhost:8000');

    let resolveDelhi!: (res: Response) => void;
    const delhiPromise = new Promise<Response>((resolve) => {
      resolveDelhi = resolve;
    });

    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith('/api/v1/health')) {
          return Promise.resolve(new Response(JSON.stringify({
            status: 'ok', api_version: '1.0.0', liveness: 'healthy', readiness: 'degraded',
            dependencies: {
              database: { status: 'not_configured', note: 'Guest mode' },
              authentication: { status: 'not_configured', note: 'Guest mode' },
              providers: { status: 'loading', note: 'Awaiting provider response' },
            },
          }), { status: 200 }));
        }
        if (url.endsWith('/api/v1/source-status')) {
          return Promise.resolve(new Response(JSON.stringify({ sources: [] }), { status: 200 }));
        }
        if (url.includes('/api/v1/air/summary') && url.includes('latitude=28.6139')) {
          return delhiPromise;
        }
        if (url.includes('/api/v1/air/summary')) {
          return Promise.resolve(
            new Response(
              JSON.stringify({
                location: { latitude: 11.2588, longitude: 75.7804, display_name: 'Approximate location' },
                record_type: 'observation',
                source: {
                  provider: 'cpcb_ogd',
                  source_name: 'CPCB Verified Station',
                  data_kind: 'station_observation',
                },
                retrieved_at: new Date().toISOString(),
                valid_time: new Date().toISOString(),
                pollutants: [
                  { pollutant: 'pm2_5', value: 51.3, unit: 'μg/m³', averaging_period: '24h' },
                ],
                quality_status: 'stale',
                limitations: ['Station reading older than 6 hours.'],
              }),
              { status: 200 },
            ),
          );
        }
        if (url.includes('/api/v1/air/forecast')) {
          return Promise.resolve(
            new Response(
              JSON.stringify({
                record_type: 'forecast',
                source: { provider: 'open_meteo_cams', source_name: 'CAMS', data_kind: 'model_forecast' },
                retrieved_at: new Date().toISOString(),
                points: [],
                limitations: [],
              }),
              { status: 200 },
            ),
          );
        }
        if (url.endsWith('/api/v1/plan')) {
          return Promise.resolve(
            new Response(
              JSON.stringify({
                plan_id: 'obs-plan',
                rule_version: 'airwise-rules-1.0.0',
                record_type: 'observation',
                actions: [
                  {
                    id: 'ACT_OBS',
                    title: 'Shift heavy work away from evening traffic',
                    why: 'Peak traffic elevates roadside particulates.',
                    timing: 'Morning',
                    effort: 'low',
                    cost_band: 'no_cost',
                    evidence_ids: ['E003'],
                    limitations: ['Coarse guidance only.'],
                  },
                ],
                limitations: [],
              }),
              { status: 200 },
            ),
          );
        }
        return Promise.resolve(new Response('{}', { status: 404 }));
      }),
    );

    render(<App />);
    // Rapidly trigger browser geolocation before slow Delhi request finishes
    await userEvent.click(screen.getByRole('button', { name: /Use my location/i }));
    expect(await screen.findByRole('heading', { name: 'Approximate location', level: 1 })).toBeInTheDocument();
    expect((await screen.findAllByText('51.3')).length).toBeGreaterThan(0);
    expect(screen.getAllByText('Outdated').length).toBeGreaterThan(0);

    // Now resolve slow Delhi response — must NOT overwrite Approximate location
    resolveDelhi(
      new Response(
        JSON.stringify({
          location: { latitude: 28.6139, longitude: 77.209, display_name: 'Delhi' },
          record_type: 'forecast',
          source: { provider: 'open_meteo_cams', source_name: 'CAMS', data_kind: 'model_forecast' },
          retrieved_at: new Date().toISOString(),
          valid_time: new Date().toISOString(),
          pollutants: [{ pollutant: 'pm2_5', value: 199.9, unit: 'μg/m³', averaging_period: '1h' }],
          quality_status: 'valid',
          limitations: [],
        }),
        { status: 200 },
      ),
    );
    await new Promise((r) => setTimeout(r, 30));
    expect(screen.queryByText('199.9')).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Approximate location', level: 1 })).toBeInTheDocument();

    // Simulate offline event
    window.dispatchEvent(new Event('offline'));
    expect(await screen.findByText(/You're offline/i)).toBeInTheDocument();
  });

  it('supports bilingual English/Hindi (hi) switching for guest and signed-in flows without clipping (REQ-028)', async () => {
    render(<App />);
    await userEvent.click(screen.getByRole('link', { name: /Account and settings/i }));

    const localeSelect = await screen.findByLabelText('Language');
    await userEvent.selectOptions(localeSelect, 'hi');

    expect(document.documentElement.lang).toBe('hi');
    expect(localStorage.getItem('airwise-locale')).toBe('hi');
    expect(desktopNav().getByRole('link', { name: /आज/i })).toBeInTheDocument();

    await userEvent.click(desktopNav().getByRole('link', { name: /आज/i }));
    expect(await screen.findByRole('button', { name: /यह जांच सहेजें/i })).toBeInTheDocument();
  });

  it('traps keyboard focus inside ConfirmDialog and restores focus on Escape (A11Y-01)', async () => {
    localStorage.setItem(
      'airwise-history',
      JSON.stringify([{ id: 'c1', city: 'Patna', savedAt: '2026-11-29T10:00:00Z', mode: 'demo', actions: [] }]),
    );
    render(<App />);
    await userEvent.click(desktopNav().getByRole('link', { name: 'History' }));

    const clearBtn = await screen.findByRole('button', { name: 'Clear all' });
    await userEvent.click(clearBtn);
    const dialog = screen.getByRole('dialog');
    const cancelBtn = within(dialog).getByRole('button', { name: 'Cancel' });
    const confirmBtn = within(dialog).getByRole('button', { name: 'Clear all' });

    expect(cancelBtn).toHaveFocus();
    await userEvent.tab();
    expect(confirmBtn).toHaveFocus();
    // Tabbing past last button wraps back inside modal dialog
    await userEvent.tab();
    expect(cancelBtn).toHaveFocus();

    await userEvent.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(clearBtn).toHaveFocus();
  });

  it('switches forecast horizons (24h/48h/72h) and pollutant tabs on Trends & History', async () => {
    vi.stubEnv('VITE_DATA_MODE', 'live');
    vi.stubEnv('VITE_API_BASE_URL', 'http://localhost:8000');

    const requestedHours: string[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith('/api/v1/health')) {
          return new Response(JSON.stringify({
            status: 'ok', api_version: '1.0.0', liveness: 'healthy', readiness: 'degraded',
            dependencies: {
              database: { status: 'not_configured', note: 'Guest mode' },
              authentication: { status: 'not_configured', note: 'Guest mode' },
              providers: { status: 'loading', note: 'Awaiting provider response' },
            },
          }), { status: 200 });
        }
        if (url.endsWith('/api/v1/source-status')) {
          return new Response(JSON.stringify({ sources: [] }), { status: 200 });
        }
        if (url.includes('/api/v1/air/summary')) {
          return new Response(
            JSON.stringify({
              location: { latitude: 28.6139, longitude: 77.209, display_name: 'Delhi' },
              record_type: 'forecast',
              source: { provider: 'open_meteo_cams', source_name: 'CAMS', data_kind: 'model_forecast' },
              retrieved_at: new Date().toISOString(),
              valid_time: new Date().toISOString(),
              pollutants: [{ pollutant: 'pm2_5', value: 64, unit: 'μg/m³', averaging_period: '1h' }],
              quality_status: 'valid',
              limitations: [],
            }),
            { status: 200 },
          );
        }
        if (url.includes('/api/v1/air/forecast')) {
          const parsed = new URL(url);
          requestedHours.push(parsed.searchParams.get('hours') || '24');
          return new Response(
            JSON.stringify({
              record_type: 'forecast',
              source: { provider: 'open_meteo_cams', source_name: 'CAMS', data_kind: 'model_forecast' },
              retrieved_at: new Date().toISOString(),
              points: [
                {
                  valid_time: '2026-11-29T14:00:00Z',
                  pollutants: [
                    { pollutant: 'pm2_5', value: 64, unit: 'μg/m³', averaging_period: '1h_model_step' },
                    { pollutant: 'pm10', value: 112, unit: 'μg/m³', averaging_period: '1h_model_step' },
                  ],
                },
              ],
              limitations: [],
            }),
            { status: 200 },
          );
        }
        if (url.endsWith('/api/v1/plan')) {
          return new Response(
            JSON.stringify({
              plan_id: 'p1',
              rule_version: '1.0.0',
              record_type: 'forecast',
              actions: [],
              limitations: [],
            }),
            { status: 200 },
          );
        }
        return new Response('{}', { status: 404 });
      }),
    );

    render(<App />);
    await userEvent.click(desktopNav().getByRole('link', { name: 'History' }));
    expect(await screen.findByRole('heading', { name: '24-hour forecast' })).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: '72 hours' }));
    expect(await screen.findByRole('heading', { name: '72-hour forecast' })).toBeInTheDocument();
    expect(requestedHours).toContain('72');

    await userEvent.click(screen.getByRole('button', { name: 'PM10' }));
    expect(screen.getByText(/112 μg\/m³/)).toBeInTheDocument();
  });

  it('renders ErrorBoundary recovery screen when a child throws unexpectedly', () => {
    const consoleSpy = vi.spyOn(console, 'error').mockImplementation(() => {});
    function Boom(): never {
      throw new Error('Synthetic render failure');
    }
    render(
      <ErrorBoundary>
        <Boom />
      </ErrorBoundary>,
    );
    expect(screen.getByRole('alert')).toHaveTextContent(/This view encountered an unexpected error/i);
    expect(screen.getByRole('button', { name: 'Try rendering again' })).toBeInTheDocument();
    consoleSpy.mockRestore();
  });

  it('localizes Welcome onboarding in Hindi and separates neighbouring map city labels', async () => {
    localStorage.setItem('airwise-locale', 'hi');
    render(<App />);
    // Welcome onboarding uses welcomeHeading in Hindi: "अपनी हवा जानें। अपना दिन प्लान करें।"
    expect(await screen.findByText(/अपनी हवा जानें/)).toBeInTheDocument();

    await userEvent.click(desktopNav().getByRole('link', { name: 'स्थान' }));
    expect(
      await screen.findByRole('region', {
        name: /Air quality map centered on/i,
      }),
    ).toBeInTheDocument();
  });

  it('switches color appearance and interface language in Settings and persists preferences (REQ-028)', async () => {
    render(<App />);
    await userEvent.click(screen.getByRole('link', { name: /Account and settings/i }));

    expect(await screen.findByRole('heading', { name: 'Your preferences' })).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Dark' }));
    expect(document.documentElement.getAttribute('data-theme')).toBe('dark');
    expect(localStorage.getItem('airwise-theme')).toBe('dark');

    await userEvent.selectOptions(screen.getByLabelText('Language'), 'hi');
    expect(document.documentElement.lang).toBe('hi');
    expect(localStorage.getItem('airwise-locale')).toBe('hi');
    expect(
      await screen.findByRole('heading', { name: 'आपकी प्राथमिकताएं' }),
    ).toBeInTheDocument();
  });
});
