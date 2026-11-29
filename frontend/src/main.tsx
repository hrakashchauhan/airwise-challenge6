import React, { useEffect } from 'react';
import { createRoot } from 'react-dom/client';
import { ClerkProvider, useAuth, useUser } from '@clerk/react';
import App from './ui/App';
import './style.css';

function ClerkSessionSync() {
  const { isLoaded, isSignedIn } = useAuth();
  const { user } = useUser();

  useEffect(() => {
    if (!isLoaded) return;
    const primaryEmail = user?.primaryEmailAddress?.emailAddress ?? null;
    window.dispatchEvent(
      new CustomEvent('airwise-clerk-auth', {
        detail: isSignedIn
          ? {
              id: user?.id,
              email: primaryEmail,
              displayName:
                user?.fullName ||
                [user?.firstName, user?.lastName].filter(Boolean).join(' ') ||
                primaryEmail ||
                'Account',
            }
          : null,
      }),
    );
  }, [isLoaded, isSignedIn, user]);

  return null;
}

function AppRoot() {
  const publishableKey = import.meta.env.VITE_CLERK_PUBLISHABLE_KEY?.trim();
  const app = <App />;
  if (!publishableKey) return app;

  return (
    <ClerkProvider
      publishableKey={publishableKey}
      afterSignOutUrl="/"
      signInFallbackRedirectUrl="/"
      signUpFallbackRedirectUrl="/"
    >
      <ClerkSessionSync />
      {app}
    </ClerkProvider>
  );
}

createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <AppRoot />
  </React.StrictMode>,
);
