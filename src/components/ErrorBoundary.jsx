import { Component } from 'react';
import logoSvg from '../assets/InfyExchange-logo-v2.svg';
import { Button, Icon } from './ui/index.js';

export class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, error };
  }

  componentDidCatch(error, errorInfo) {
    console.error('Unhandled Application Render Error:', error, errorInfo);
  }

  handleReload = () => {
    this.setState({ hasError: false, error: null });
    window.location.reload();
  };

  render() {
    if (!this.state.hasError) return this.props.children;
    // The technical message is for developers; people do not need it.
    const detail = import.meta.env.DEV && this.state.error?.message;
    const body = (
      <div className="sys">
        <span className="sys-icon is-danger"><Icon name="alert" size={24} /></span>
        <h1>Something went wrong</h1>
        <p>This page hit an error. Reloading usually fixes it. Anything you posted is saved.</p>
        {detail && <pre className="ix-crash-detail">{this.state.error.message}</pre>}
        <Button onClick={this.handleReload}>Reload the page</Button>
      </div>
    );
    // Inside the app shell the bar stays, so only the page area is replaced.
    if (this.props.inShell) return body;
    // Last resort, outside the router and the login state: plain markup that needs neither.
    return (
      <>
        <div className="ix-top" role="banner">
          <div className="ix-top-in">
            <a className="ix-logo" href="/" aria-label="InfyExchange home">
              <img src={logoSvg} alt="" width="36" height="36" />
              <span>InfyExchange</span>
            </a>
          </div>
        </div>
        <div className="ix-content">{body}</div>
      </>
    );
  }
}

export function SkeletonCard() {
  return (
    <div
      className="product"
      style={{
        border: '1px solid #edf0f4',
        borderRadius: '9px',
        overflow: 'hidden',
        background: '#fff',
        opacity: 0.7,
      }}
    >
      <div
        style={{
          height: '155px',
          background: 'linear-gradient(90deg, #f0f2f5 25%, #e6e8eb 50%, #f0f2f5 75%)',
          backgroundSize: '200% 100%',
          animation: 'skeleton-pulse 1.5s infinite',
        }}
      />
      <div style={{ padding: '12px', display: 'grid', gap: '8px' }}>
        <div style={{ height: '18px', width: '70%', background: '#e6e8eb', borderRadius: '4px' }} />
        <div style={{ height: '14px', width: '40%', background: '#edf0f4', borderRadius: '4px' }} />
        <div style={{ height: '16px', width: '50%', background: '#e6e8eb', borderRadius: '4px' }} />
      </div>
    </div>
  );
}
