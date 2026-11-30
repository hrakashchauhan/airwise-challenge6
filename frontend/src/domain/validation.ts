const ALLOWED_INTERNAL_PREFIXES = [
  '/',
  '/explore',
  '/map',
  '/plan',
  '/indoor',
  '/trends',
  '/history',
  '/saved',
  '/alerts',
  '/settings',
  '/profile',
];

/**
 * Strictly validates post-login `returnTo` / `next` redirect paths against an allowlist
 * of local application paths. Blocks external origins, protocol-relative URLs (`//evil.com`),
 * backslashes, control characters, and `javascript:`/`data:` schemes.
 */
export function sanitizeInternalRedirect(candidate: string | null | undefined, fallback = '/'): string {
  if (!candidate || typeof candidate !== 'string') return fallback;
  const trimmed = candidate.trim();
  if (!trimmed.startsWith('/') || trimmed.startsWith('//') || trimmed.includes('\\')) {
    return fallback;
  }
  // Reject control characters or embedded schemes
  for (let i = 0; i < trimmed.length; i += 1) {
    const code = trimmed.charCodeAt(i);
    if (code <= 0x1f || code === 0x7f) return fallback;
  }
  try {
    const parsed = new URL(trimmed, 'https://airwise.local');
    if (parsed.origin !== 'https://airwise.local') return fallback;
    const pathname = parsed.pathname;
    if (pathname.startsWith('/auth')) return fallback;
    const allowed = ALLOWED_INTERNAL_PREFIXES.some(
      (prefix) => pathname === prefix || (prefix !== '/' && pathname.startsWith(`${prefix}/`)),
    );
    if (!allowed) return fallback;
    return `${parsed.pathname}${parsed.search}${parsed.hash}`;
  } catch {
    return fallback;
  }
}

export function validateEmailAddress(email: string): string | null {
  const cleaned = email.trim();
  if (!cleaned) return 'Enter your email address.';
  if (cleaned.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(cleaned)) {
    return 'Enter a valid email address (for example, name@example.com).';
  }
  return null;
}

export function validatePasswordStrength(password: string, mode: 'login' | 'signup' | 'reset'): string | null {
  if (!password) return 'Enter your password.';
  if (mode !== 'login' && password.length < 8) {
    return 'Use at least 8 characters for your password.';
  }
  if (password.length > 128) {
    return 'Password must be 128 characters or fewer.';
  }
  return null;
}

export function validateCoordinatesInput(
  latText: string,
  lonText: string,
): { ok: true; latitude: number; longitude: number } | { ok: false; error: string } {
  const cleanedLat = latText.trim();
  const cleanedLon = lonText.trim();
  const decimalDegree = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/;
  if (!cleanedLat || !cleanedLon || !decimalDegree.test(cleanedLat) || !decimalDegree.test(cleanedLon)) {
    return { ok: false, error: 'Enter numeric latitude and longitude values in decimal degrees.' };
  }
  const lat = Number(cleanedLat);
  const lon = Number(cleanedLon);
  if (!Number.isFinite(lat) || !Number.isFinite(lon)) {
    return { ok: false, error: 'Enter numeric latitude and longitude values in decimal degrees.' };
  }
  if (lat < -90 || lat > 90) {
    return { ok: false, error: 'Latitude must be between -90 and 90 degrees.' };
  }
  if (lon < -180 || lon > 180) {
    return { ok: false, error: 'Longitude must be between -180 and 180 degrees.' };
  }
  return {
    ok: true,
    latitude: Math.round(lat * 10_000) / 10_000,
    longitude: Math.round(lon * 10_000) / 10_000,
  };
}
