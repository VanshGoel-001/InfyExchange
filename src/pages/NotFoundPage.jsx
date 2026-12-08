import { Button } from '../components/ui/index.js';

export default function NotFoundPage() {
  return (
    <main className="sys">
      <span className="sys-code" aria-hidden="true">404</span>
      <h1>This page isn't here</h1>
      <p>It may have been moved, or the listing was taken down.</p>
      <div className="sys-actions">
        <Button to="/listings">Browse listings</Button>
        <Button variant="tertiary" to="/needs">Requests</Button>
        <Button variant="tertiary" to="/">Home</Button>
      </div>
    </main>
  );
}
