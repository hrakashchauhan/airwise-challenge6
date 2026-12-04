import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type AnchorHTMLAttributes,
  type MouseEvent,
  type ReactNode,
} from 'react';
import { sanitizeInternalRedirect } from '../domain/validation';

export type CanonicalRoute =
  | 'today'
  | 'explore'
  | 'plan'
  | 'trends'
  | 'saved'
  | 'alerts'
  | 'learning'
  | 'settings'
  | 'auth-login'
  | 'auth-signup'
  | 'auth-forgot'
  | 'auth-reset'
  | 'auth-callback';

export type LocationState = {
  pathname: string;
  search: string;
  hash: string;
  route: CanonicalRoute;
};

const ROUTE_TITLES: Record<CanonicalRoute, string> = {
  today: "AIRWISE — Today's Air",
  explore: 'Find Places — AIRWISE',
  plan: 'My Plan — AIRWISE',
  trends: 'History — AIRWISE',
  saved: 'Saved Places — AIRWISE',
  alerts: 'Alerts - AIRWISE',
  learning: 'Learn - AIRWISE',
  settings: 'Settings — AIRWISE',
  'auth-login': 'Sign In — AIRWISE',
  'auth-signup': 'Create Account — AIRWISE',
  'auth-forgot': 'Reset Password — AIRWISE',
  'auth-reset': 'New Password — AIRWISE',
  'auth-callback': 'Completing Sign-In — AIRWISE',
};

export function resolveCanonicalRoute(pathname: string): CanonicalRoute {
  const clean = pathname.replace(/\/+$/, '') || '/';
  switch (clean) {
    case '/':
      return 'today';
    case '/explore':
    case '/map':
      return 'explore';
    case '/plan':
    case '/indoor':
      return 'plan';
    case '/trends':
    case '/history':
      return 'trends';
    case '/saved':
      return 'saved';
    case '/alerts':
      return 'alerts';
    case '/learning':
    case '/learn':
      return 'learning';
    case '/settings':
    case '/profile':
      return 'settings';
    case '/auth/login':
      return 'auth-login';
    case '/auth/signup':
      return 'auth-signup';
    case '/auth/forgot-password':
      return 'auth-forgot';
    case '/auth/reset-password':
      return 'auth-reset';
    case '/auth/callback':
      return 'auth-callback';
    default:
      return 'today';
  }
}

function readWindowLocation(): LocationState {
  const pathname = window.location.pathname || '/';
  const search = window.location.search || '';
  const hash = window.location.hash || '';
  return {
    pathname,
    search,
    hash,
    route: resolveCanonicalRoute(pathname),
  };
}

type RouterContextValue = LocationState & {
  navigate: (to: string, options?: { replace?: boolean }) => void;
  getReturnToParam: () => string;
};

const RouterContext = createContext<RouterContextValue | null>(null);

export function RouterProvider({ children }: { children: ReactNode }) {
  const [loc, setLoc] = useState<LocationState>(() => readWindowLocation());

  useEffect(() => {
    const onPopState = () => {
      setLoc(readWindowLocation());
    };
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  useEffect(() => {
    document.title = ROUTE_TITLES[loc.route] || 'AIRWISE';
    const canonical = document.querySelector<HTMLLinkElement>('link[rel="canonical"]');
    if (canonical) {
      const publicPath = ['auth-login', 'auth-signup', 'auth-forgot', 'auth-reset', 'auth-callback'].includes(loc.route)
        ? '/'
        : loc.pathname === '/' ? '/' : loc.pathname;
      canonical.href = `https://airwise-web.onrender.com${publicPath}`;
    }
  }, [loc.route]);

  const navigate = useCallback((to: string, options?: { replace?: boolean }) => {
    const target = to.startsWith('/') ? to : `/${to}`;
    if (options?.replace) {
      window.history.replaceState(null, '', target);
    } else {
      window.history.pushState(null, '', target);
    }
    const next = readWindowLocation();
    setLoc(next);
    if (!next.hash) {
      window.scrollTo?.({ top: 0, left: 0, behavior: 'auto' });
    } else {
      const id = next.hash.slice(1);
      const el = id ? document.getElementById(id) : null;
      if (el && typeof el.scrollIntoView === 'function') {
        el.scrollIntoView({ behavior: 'smooth' });
      }
    }
  }, []);

  const getReturnToParam = useCallback(() => {
    const params = new URLSearchParams(loc.search);
    return sanitizeInternalRedirect(params.get('returnTo') || params.get('next'), '/');
  }, [loc.search]);

  const value = useMemo(
    () => ({
      ...loc,
      navigate,
      getReturnToParam,
    }),
    [loc, navigate, getReturnToParam],
  );

  return <RouterContext.Provider value={value}>{children}</RouterContext.Provider>;
}

export function useRouter(): RouterContextValue {
  const ctx = useContext(RouterContext);
  if (!ctx) {
    throw new Error('useRouter must be used inside RouterProvider.');
  }
  return ctx;
}

type RouteLinkProps = Omit<AnchorHTMLAttributes<HTMLAnchorElement>, 'href'> & {
  to: string;
  replace?: boolean;
};

export function RouteLink({ to, replace, onClick, children, ...rest }: RouteLinkProps) {
  const { navigate } = useRouter();

  const handleClick = (e: MouseEvent<HTMLAnchorElement>) => {
    onClick?.(e);
    if (
      e.defaultPrevented ||
      e.button !== 0 ||
      e.metaKey ||
      e.altKey ||
      e.ctrlKey ||
      e.shiftKey
    ) {
      return;
    }
    e.preventDefault();
    navigate(to, { replace });
  };

  return (
    <a href={to} onClick={handleClick} {...rest}>
      {children}
    </a>
  );
}
