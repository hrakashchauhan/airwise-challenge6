import { describe, expect, it } from 'vitest';
import {
  sanitizeInternalRedirect,
  validateCoordinatesInput,
  validateEmailAddress,
  validatePasswordStrength,
} from '../validation';
import { projectIndiaPoint, searchSupportedCities } from '../locations';
import {
  fromDbBudget,
  fromDbPersona,
  parseAuthCallbackState,
  toDbBudget,
  toDbPersona,
} from '../../supabase';

describe('Security & input validation invariants', () => {
  it('blocks open-redirect payloads while preserving safe internal routes', () => {
    expect(sanitizeInternalRedirect('https://evil.example.com/phish')).toBe('/');
    expect(sanitizeInternalRedirect('//evil.example.com')).toBe('/');
    expect(sanitizeInternalRedirect('/\\evil.example.com')).toBe('/');
    expect(sanitizeInternalRedirect('javascript:alert(1)')).toBe('/');
    expect(sanitizeInternalRedirect('data:text/html,<script>alert(1)</script>')).toBe('/');
    expect(sanitizeInternalRedirect('/auth/login')).toBe('/');
    expect(sanitizeInternalRedirect('/unknown-secret-route')).toBe('/');

    expect(sanitizeInternalRedirect('/plan')).toBe('/plan');
    expect(sanitizeInternalRedirect('/plan#indoor')).toBe('/plan#indoor');
    expect(sanitizeInternalRedirect('/trends?window=30')).toBe('/trends?window=30');
    expect(sanitizeInternalRedirect('/settings')).toBe('/settings');
  });

  it('validates email, password strength, and WGS84 coordinate bounds', () => {
    expect(validateEmailAddress('')).toMatch(/Enter your email/);
    expect(validateEmailAddress('invalid-email')).toMatch(/valid email/);
    expect(validateEmailAddress('user@example.com')).toBeNull();

    expect(validatePasswordStrength('short', 'signup')).toMatch(/8 characters/);
    expect(validatePasswordStrength('short', 'login')).toBeNull();
    expect(validatePasswordStrength('ValidPass123!', 'signup')).toBeNull();

    expect(validateCoordinatesInput('95', '77').ok).toBe(false);
    expect(validateCoordinatesInput('28.6', '195').ok).toBe(false);
    expect(validateCoordinatesInput('abc', '77').ok).toBe(false);
    const valid = validateCoordinatesInput('9.9312', '76.2673');
    expect(valid).toEqual({ ok: true, latitude: 9.9312, longitude: 76.2673 });
  });

  it('searches supported cities accurately without inventing unmatched results', () => {
    expect(searchSupportedCities('Kochi').map((c) => c.city)).toEqual(['Kochi']);
    expect(searchSupportedCities('Kerala').map((c) => c.city)).toEqual([
      'Kochi',
      'Thiruvananthapuram',
    ]);
    expect(searchSupportedCities('AtlantisNonExistentCity')).toEqual([]);

    const projected = projectIndiaPoint(28.6139, 77.209);
    expect(projected.inBounds).toBe(true);
    expect(projected.x).toBeGreaterThan(36);
    expect(projected.y).toBeGreaterThan(28);
  });

  it('parses OAuth and expired recovery callback parameters cleanly', () => {
    const expired = parseAuthCallbackState(
      '?error=access_denied&error_code=otp_expired&error_description=Email+link+is+invalid+or+has+expired',
      '',
    );
    expect(expired.isExpiredOrInvalidLink).toBe(true);
    expect(expired.errorDescription).toContain('expired');

    const safeRedirect = parseAuthCallbackState('?next=//attacker.com', '');
    expect(safeRedirect.nextPath).toBe('/');
  });

  it('rejects control characters/oversized email/passwords and maps persona/budget enums losslessly', () => {
    expect(sanitizeInternalRedirect('/plan\u0000evil')).toBe('/');
    expect(validateEmailAddress(`${'a'.repeat(250)}@b.com`)).toMatch(/valid email/i);
    expect(validatePasswordStrength('x'.repeat(129), 'signup')).toMatch(/128 characters/i);

    expect(toDbPersona('resident')).toBe('home');
    expect(fromDbPersona('home')).toBe('resident');
    expect(toDbPersona('student_commuter')).toBe('commuter');
    expect(fromDbPersona('commuter')).toBe('student_commuter');
    expect(toDbBudget('no_cost')).toBe('free_only');
    expect(fromDbBudget('free_only')).toBe('no_cost');
  });
});
