# AIRWISE UI Rewrite & Enhancement Implementation Plan

## Executive Summary
Rewrite and enhance the AIRWISE frontend UI with improvements while ensuring all backend APIs work with real live data (no demo data). Fix failing tests, improve map integration, implement proper authentication flows, and ensure production-ready quality.

## Current State Analysis
- **Backend**: Deployed on Render (https://airwise-api-ixcr.onrender.com) - APIs working but some providers disabled
- **Frontend**: Deployed on Render (https://airwise-web.onrender.com) - builds pass but some tests fail
- **Database**: Supabase project configured but migrations not applied
- **Auth**: Clerk primary + Supabase fallback - Google OAuth not enabled in Supabase
- **Test Status**: 33 passing, 19 failing (mostly auth-related and i18n tests)

## Phase 1: Fix Failing Tests & Core Issues (Priority: HIGH)

### 1.1 Fix AuthPage Tests
- [ ] Fix "Email address" label not found in signup/login forms
- [ ] Fix Google OAuth visibility test
- [ ] Fix expired callback link handling test

### 1.2 Fix App Tests (i18n)
- [ ] Fix Hindi welcome text not found
- [ ] Fix "Interface language" label not found in Settings

### 1.3 Fix Supabase Configuration
- [ ] Apply pending Supabase migrations (20261129000001, 20261130000001, 20261130000002)
- [ ] Verify RLS policies work correctly
- [ ] Test two-user isolation

### 1.4 Enable Google OAuth in Supabase
- [ ] Configure Google OAuth provider in Supabase Auth
- [ ] Add authorized redirect URIs
- [ ] Test OAuth flow end-to-end

## Phase 2: UI/UX Improvements (Priority: HIGH)

### 2.1 Today Page Enhancements
- [ ] Improve primary reading display with better visual hierarchy
- [ ] Add AQI category badge with proper color coding (non-color indicators too)
- [ ] Enhance pollutant strip with better readability
- [ ] Improve forecast preview with time-series chart
- [ ] Better indoor context card
- [ ] Improve data provenance disclosure

### 2.2 Explore/Map Page Enhancements
- [ ] Improve map performance (lazy loading, code splitting)
- [ ] Better station clustering and filtering
- [ ] Enhanced place search with better UX
- [ ] Add coordinate input validation improvements
- [ ] Improve fire hotspots display
- [ ] Better coverage panel integration

### 2.3 Plan Page Enhancements
- [ ] Better action cards with clearer status indicators
- [ ] Improved indoor guidance section
- [ ] Better time-of-day selection
- [ ] Enhanced routine/goals configuration

### 2.4 Trends/History Page Enhancements
- [ ] Better chart visualizations
- [ ] Improved data table alternative
- [ ] Better time range selection
- [ ] Export functionality

### 2.5 Settings Page Enhancements
- [ ] Better profile management
- [ ] Improved preferences (persona, budget, routine, goals)
- [ ] Account sync status
- [ ] Data export/delete
- [ ] Theme/language preferences

### 2.6 Authentication Flow Improvements
- [ ] Better signup/login forms with validation
- [ ] Password strength indicator
- [ ] Show/hide password toggle
- [ ] Google OAuth button
- [ ] Forgot/reset password flow
- [ ] Email verification handling
- [ ] Session expiry recovery

### 2.7 Navigation & Layout Improvements
- [ ] Responsive mobile navigation
- [ ] Better desktop navigation with active states
- [ ] Skip links for accessibility
- [ ] Improved focus management
- [ ] Better loading states

## Phase 3: Data Integration & Real Live Data (Priority: HIGH)

### 3.1 Enable All Environmental Providers
- [ ] Fix CPCB/data.gov.in timeout issue (increase timeout, add retry logic)
- [ ] Fix Open-Meteo weather 429 rate limit (add rate limiting)
- [ ] Enable OpenAQ v3 (already has API key)
- [ ] Enable NASA FIRMS (already has API key)
- [ ] Verify CAMS forecast works

### 3.2 Real Data Display
- [ ] Ensure no demo/synthetic data is shown
- [ ] Proper loading/error/stale states for all data
- [ ] Clear source attribution for all readings
- [ ] Freshness indicators
- [ ] Quality status badges

### 3.3 API Integration Improvements
- [ ] Better error handling with user-friendly messages
- [ ] Request cancellation on navigation
- [ ] Deduplication of identical requests
- [ ] Proper timeout handling

## Phase 4: Map Integration Enhancements (Priority: HIGH)

### 4.1 Map Performance
- [ ] Code-split map chunk (currently 1.1MB)
- [ ] Lazy load map only when needed
- [ ] Optimize marker rendering

### 4.2 Map Features
- [ ] Better clustering at low zoom levels
- [ ] Station popup with full provenance
- [ ] Filter by provider (CPCB, OpenAQ)
- [ ] Filter by pollutant
- [ ] Use map center as location
- [ ] Touch-friendly controls for mobile

### 4.3 Map Accessibility
- [ ] Keyboard navigation
- [ ] Screen reader support
- [ ] High contrast mode support
- [ ] Reduced motion support

## Phase 5: Accessibility & WCAG 2.2 AA Compliance (Priority: MEDIUM)

### 5.1 Keyboard Navigation
- [ ] All interactive elements focusable
- [ ] Logical tab order
- [ ] Focus visible indicators
- [ ] Skip links

### 5.2 Screen Reader Support
- [ ] Proper ARIA labels
- [ ] Live regions for dynamic content
- [ ] Semantic HTML structure
- [ ] Image alt text

### 5.3 Visual Accessibility
- [ ] Contrast ratios (4.5:1 minimum)
- [ ] Non-color status indicators
- [ ] Text sizing (rem/em units)
- [ ] Reduced motion support

## Phase 6: Performance Optimization (Priority: MEDIUM)

### 6.1 Bundle Size
- [ ] Code-split routes (already done with lazy loading)
- [ ] Optimize map chunk
- [ ] Remove unused dependencies

### 6.2 Runtime Performance
- [ ] Virtualize long lists
- [ ] Memoize expensive computations
- [ ] Optimize re-renders

## Phase 7: Testing & Quality Assurance (Priority: HIGH)

### 7.1 Test Coverage
- [ ] Fix all failing tests
- [ ] Add tests for new features
- [ ] E2E tests for critical journeys

### 7.2 Quality Gates
- [ ] TypeScript strict mode passes
- [ ] ESLint passes
- [ ] Build passes
- [ ] Bundle size within limits

## Phase 8: Production Deployment Readiness (Priority: HIGH)

### 8.1 Environment Configuration
- [ ] Set VITE_CLERK_PUBLISHABLE_KEY in Render frontend
- [ ] Set all backend secrets in Render backend
- [ ] Configure CORS origins
- [ ] Set up custom domains

### 8.2 Monitoring & Observability
- [ ] Health check endpoints
- [ ] Error tracking
- [ ] Performance monitoring

---

## Execution Order

1. **Week 1**: Phase 1 (Fix tests, Supabase, Google OAuth)
2. **Week 2**: Phase 2 (UI/UX improvements for all pages)
3. **Week 3**: Phase 3 & 4 (Data integration, Map enhancements)
4. **Week 4**: Phase 5, 6, 7 (Accessibility, Performance, Testing)
5. **Week 5**: Phase 8 (Production deployment)

---

## Success Criteria

- [ ] All tests passing (0 failures)
- [ ] TypeScript strict mode: 0 errors
- [ ] Build: 0 warnings (except known map chunk warning)
- [ ] All environmental providers returning real data
- [ ] No demo/synthetic data displayed
- [ ] WCAG 2.2 AA compliant
- [ ] Mobile-first responsive design works
- [ ] Authentication flows work end-to-end
- [ ] Map loads and functions correctly
- [ ] Real-time data updates work
- [ ] Production deployment successful