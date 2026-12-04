import { useState } from 'react';
import { RouteLink } from '../app/router';
import { useAir } from '../app/AirContext';
import { useAuth } from '../app/AuthContext';
import { useTheme } from '../app/ThemeContext';
import { Icon, type IconName } from './Icon';
import { SUPPORTED_CITIES } from '../domain/locations';

type WelcomeAction = {
  label: string;
  action: () => void;
  icon: IconName;
};

type WelcomeStep = {
  title: string;
  description: string;
  icon: IconName;
  primaryAction: WelcomeAction | null;
  secondaryAction: WelcomeAction | null;
  skipAction: WelcomeAction;
};

export function WelcomeOnboarding() {
  const { t } = useTheme();
  const { user } = useAuth();
  const {
    welcomeVisible,
    dismissWelcome,
    requestBrowserLocation,
    selectCity,
    city,
  } = useAir();

  const [step, setStep] = useState(0);
  const [locationPermissionAsked, setLocationPermissionAsked] = useState(false);

  const handleUseLocation = () => {
    if (!locationPermissionAsked) {
      setLocationPermissionAsked(true);
      requestBrowserLocation();
    }
  };

  const handleCitySelect = (selectedCity: typeof city) => {
    selectCity(selectedCity);
    setStep(3);
  };

  const steps: WelcomeStep[] = [
    {
      title: t.welcomeHeading,
      description: t.welcomeBody,
      icon: 'leaf',
      primaryAction: { label: t.exploreLocationsBtn, action: () => setStep(1), icon: 'search' },
      secondaryAction: { label: t.todayUseLocation, action: handleUseLocation, icon: 'pin' },
      skipAction: { label: t.continueGuestBtn, action: dismissWelcome, icon: 'close' },
    },
    {
      title: 'Pick your city',
      description: 'Search or browse to find your location. We\'ll show air quality for that area.',
      icon: 'compass',
      primaryAction: { label: 'Use my location', action: handleUseLocation, icon: 'pin' },
      secondaryAction: { label: 'Browse cities', action: () => setStep(2), icon: 'search' },
      skipAction: { label: t.continueGuestBtn, action: dismissWelcome, icon: 'close' },
    },
    {
      title: 'Popular cities',
      description: 'Tap a city to start, or search for another place.',
      icon: 'home',
      primaryAction: null,
      secondaryAction: { label: 'Use my location', action: handleUseLocation, icon: 'pin' },
      skipAction: { label: t.continueGuestBtn, action: dismissWelcome, icon: 'close' },
    },
  ];

  if (!welcomeVisible) return null;

  const currentStep = steps[step];

  return (
    <section className="welcome-onboarding" aria-labelledby="onboarding-title" role="dialog" aria-modal="true">
      <div className="welcome-onboarding-backdrop" onClick={dismissWelcome} />
      <div className="welcome-onboarding-panel">
        <button
          className="welcome-onboarding-close"
          onClick={dismissWelcome}
          aria-label="Close welcome"
        >
          <Icon name="close" size={20} />
        </button>

        <div className="welcome-onboarding-progress" role="progressbar" aria-valuenow={step + 1} aria-valuemin={1} aria-valuemax={steps.length}>
          <div className="welcome-onboarding-progress-bar" style={{ width: `${((step + 1) / steps.length) * 100}%` }} />
        </div>

        <div className="welcome-onboarding-content">
          <div className="welcome-onboarding-icon">
            <Icon name={currentStep.icon} size={32} />
          </div>

          <h1 id="onboarding-title" className="welcome-onboarding-title">
            {currentStep.title}
          </h1>

          <p className="welcome-onboarding-description">
            {currentStep.description}
          </p>

          {step === 2 && (
            <div className="welcome-onboarding-cities" role="listbox" aria-label="Popular cities">
              {SUPPORTED_CITIES.slice(0, 8).map((c) => (
                <button
                  key={c.city}
                  className="welcome-onboarding-city-option"
                  role="option"
                  onClick={() => handleCitySelect(c)}
                >
                  <span className="welcome-onboarding-city-name">{c.city}</span>
                  <span className="welcome-onboarding-city-state">{c.state}</span>
                </button>
              ))}
            </div>
          )}

          <div className="welcome-onboarding-actions">
            {currentStep.primaryAction && (
              <RouteLink
                to="/explore"
                className="btn btn--primary btn--lg"
                onClick={() => currentStep.primaryAction!.action()}
              >
                <Icon name={currentStep.primaryAction.icon} size={18} />
                <span>{currentStep.primaryAction.label}</span>
              </RouteLink>
            )}
            {currentStep.secondaryAction && (
              <button
                type="button"
                className="btn btn--secondary btn--lg"
                onClick={currentStep.secondaryAction.action}
              >
                <Icon name={currentStep.secondaryAction.icon} size={18} />
                <span>{currentStep.secondaryAction.label}</span>
              </button>
            )}
            <button
              type="button"
              className="btn btn--ghost btn--lg"
              onClick={currentStep.skipAction.action}
            >
              {currentStep.skipAction.label}
            </button>
          </div>

          {!user && step > 0 && (
            <p className="welcome-onboarding-signin">
              <RouteLink to="/auth/login">{t.signInOrRegister}</RouteLink> to sync across devices
            </p>
          )}

          <p className="welcome-onboarding-privacy">
            {t.welcomePrivacyNote}
          </p>
        </div>
      </div>
    </section>
  );
}