import React from 'react';
import { AlertTriangle, RotateCcw } from 'lucide-react';
import { Button } from './Button';

export class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, errorMessage: '' };
  }

  static getDerivedStateFromError(error) {
    const msg =
      error?.message ||
      (typeof error === 'string' ? error : 'An unexpected rendering error occurred.');
    return { hasError: true, errorMessage: msg };
  }

  componentDidCatch(error, info) {
    if (typeof console !== 'undefined' && console.error) {
      console.error('LegacyX UI ErrorBoundary caught:', error, info);
    }
  }

  handleReset = () => {
    this.setState({ hasError: false, errorMessage: '' });
    if (typeof this.props.onReset === 'function') {
      this.props.onReset();
    }
  };

  render() {
    if (this.state.hasError) {
      return (
        <div className="max-w-2xl mx-auto my-12 rounded-2xl border border-rose-200 bg-white p-6 shadow-sm space-y-4">
          <div className="flex items-center gap-2.5 text-rose-700">
            <AlertTriangle className="w-5 h-5 shrink-0" />
            <h2 className="text-base font-bold">Workspace Render Recovery</h2>
          </div>
          <p className="text-xs text-[#475569] font-mono break-words bg-rose-50/60 border border-rose-100 rounded-xl p-3">
            {this.state.errorMessage}
          </p>
          <Button type="button" variant="primary" onClick={this.handleReset}>
            <RotateCcw className="w-4 h-4" />
            Reset View
          </Button>
        </div>
      );
    }

    return this.props.children;
  }
}

export default ErrorBoundary;
