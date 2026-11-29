import { Component, type ErrorInfo, type ReactNode } from 'react';

type ErrorBoundaryProps = {
  children: ReactNode;
};

type ErrorBoundaryState = {
  hasError: boolean;
  message: string;
};

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = {
    hasError: false,
    message: '',
  };

  static getDerivedStateFromError(error: unknown): ErrorBoundaryState {
    return {
      hasError: true,
      message:
        error instanceof Error
          ? error.message
          : 'An unexpected interface error occurred while rendering this view.',
    };
  }

  componentDidCatch(_error: Error, _info: ErrorInfo) {
    // Intentionally avoid logging sensitive browser state or tokens
  }

  private handleReset = () => {
    this.setState({ hasError: false, message: '' });
  };

  render() {
    if (this.state.hasError) {
      return (
        <main className="main-stage">
          <section className="state-panel" role="alert">
            <span className="eyebrow">INTERFACE RECOVERY</span>
            <h1>This view encountered an unexpected error</h1>
            <p>
              Your saved checks and account session remain intact. Reload the view or return to
              Today’s air summary.
            </p>
            <div style={{ display: 'flex', gap: '12px', flexWrap: 'wrap', justifyContent: 'center' }}>
              <button type="button" className="btn btn--primary" onClick={this.handleReset}>
                Try rendering again
              </button>
              <a
                href="/"
                className="btn btn--secondary"
                onClick={() => {
                  this.setState({ hasError: false, message: '' });
                }}
              >
                Return to Today
              </a>
            </div>
          </section>
        </main>
      );
    }

    return this.props.children;
  }
}
