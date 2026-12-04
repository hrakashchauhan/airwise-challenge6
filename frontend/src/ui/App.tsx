import { lazy, Suspense } from 'react';
import { AirProvider } from '../app/AirContext';
import { AppShell } from '../app/AppShell';
import { AuthProvider } from '../app/AuthContext';
import { ErrorBoundary } from '../app/ErrorBoundary';
import { RouterProvider, useRouter } from '../app/router';
import { ThemeProvider } from '../app/ThemeContext';
import { TodayPage } from '../pages/TodayPage';
import { LocalLearningPage } from '../pages/LocalLearningPage';
import { SavedAlertsPage } from '../pages/SavedAlertsPage';

const ExploreMapPage = lazy(() =>
  import('../pages/ExploreMapPage').then((m) => ({ default: m.ExploreMapPage })),
);
const PlanPage = lazy(() =>
  import('../pages/PlanPage').then((m) => ({ default: m.PlanPage })),
);
const TrendsHistoryPage = lazy(() =>
  import('../pages/TrendsHistoryPage').then((m) => ({ default: m.TrendsHistoryPage })),
);
const SettingsPage = lazy(() =>
  import('../pages/SettingsPage').then((m) => ({ default: m.SettingsPage })),
);
const AuthPage = lazy(() =>
  import('../pages/AuthPage').then((m) => ({ default: m.AuthPage })),
);

function RouteLoadingFallback() {
  return (
    <div className="surface" aria-label="Loading view" aria-busy="true">
      <div className="skeleton-grid">
        <div className="skeleton-block" />
        <div className="skeleton-block" />
      </div>
    </div>
  );
}

function ActiveRouteView() {
  const { route } = useRouter();

  const view = (() => {
    switch (route) {
      case 'today':
        return <TodayPage />;
      case 'explore':
        return <ExploreMapPage />;
      case 'plan':
        return <PlanPage />;
      case 'trends':
        return <TrendsHistoryPage />;
      case 'saved':
        return <SavedAlertsPage />;
      case 'alerts':
        return <SavedAlertsPage />;
      case 'learning':
        return <LocalLearningPage />;
      case 'settings':
        return <SettingsPage />;
      case 'auth-login':
      case 'auth-signup':
      case 'auth-forgot':
      case 'auth-reset':
      case 'auth-callback':
        return <AuthPage />;
      default:
        return <TodayPage />;
    }
  })();

  return <Suspense fallback={<RouteLoadingFallback />}>{view}</Suspense>;
}

export default function App() {
  return (
    <ErrorBoundary>
      <ThemeProvider>
        <RouterProvider>
          <AuthProvider>
            <AirProvider>
              <AppShell>
                <ActiveRouteView />
              </AppShell>
            </AirProvider>
          </AuthProvider>
        </RouterProvider>
      </ThemeProvider>
    </ErrorBoundary>
  );
}
