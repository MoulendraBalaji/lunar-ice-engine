import React, { Component, ErrorInfo, ReactNode } from 'react';

interface Props {
  children: ReactNode;
}

interface State {
  hasError: boolean;
  message: string;
}

export default class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, message: '' };

  static getDerivedStateFromError(err: Error): State {
    return { hasError: true, message: err.message || 'Unexpected rendering error' };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error('Lunar Ice Engine UI error:', error, info);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="w-screen h-screen flex items-center justify-center p-6 bg-regolith-bg text-regolith-ink">
          <div className="panel-elevated max-w-lg w-full rounded-lg p-6 space-y-3">
            <h1 className="font-display text-2xl">Instrument View Interrupted</h1>
            <p className="text-sm text-regolith-muted">
              A WebGL or interface exception occurred while rendering the scene.
            </p>
            <pre className="font-data text-xs p-3 rounded bg-black/30 overflow-x-auto text-hazard">
              {this.state.message}
            </pre>
            <button
              type="button"
              onClick={() => window.location.reload()}
              className="px-4 py-2 rounded border border-white/20 hover:bg-white/10 text-sm font-medium"
            >
              Reload Console
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
