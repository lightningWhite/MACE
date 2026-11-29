/**
 * The last line of defence: a render that throws.
 *
 * Without this a crash anywhere in the tree unmounts the whole page and
 * leaves a blank screen with no way forward, which is what a player saw when
 * a deploy's new client met last build's engine bundle. Saves live in
 * `localStorage` and the wizard's projects in browser storage, so a reload
 * costs nothing that was kept; the message says so.
 */

import { Component, type ErrorInfo, type ReactNode } from "react";

interface State {
  error: Error | null;
}

export class Crashed extends Component<{ children: ReactNode }, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("MACE crashed", error, info.componentStack);
  }

  render(): ReactNode {
    const { error } = this.state;
    if (error === null) return this.props.children;
    return (
      <main className="opening crashed" role="alert">
        <h1>Something broke</h1>
        <p>
          The page tripped over itself. Your save and your games are kept on this device, so
          reloading loses nothing that was saved.
        </p>
        <p className="dim">
          If a new version was just published, reloading usually fixes it.
        </p>
        <button type="button" className="primary" onClick={() => window.location.reload()}>
          Reload
        </button>
        <details>
          <summary className="dim">What went wrong</summary>
          <pre className="crashed-detail">{error.message}</pre>
        </details>
      </main>
    );
  }
}
