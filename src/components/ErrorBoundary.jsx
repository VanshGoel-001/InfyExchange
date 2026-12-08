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
