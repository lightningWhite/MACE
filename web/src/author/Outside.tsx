/**
 * What changed under the wizard: a notice, and a question per collision.
 *
 * Files edited on disk (Claude Code working in a terminal) are read in by the
 * wizard before it answers anything. Most of that is simply news, and waits in
 * Review. The exception is an object the author has unsaved edits to that was
 * also changed outside: the wizard will not save over either version, so it
 * asks. Inline, never a modal: the author can keep working around it, but a
 * save is refused until it is answered.
 */

import type { Collision } from "./protocol";

export function Outside({
  files,
  toReview,
  collisions,
  busy,
  onDismiss,
  onReview,
  onResolve,
}: {
  /** The files found changed, until dismissed. Empty for no notice. */
  files: string[];
  toReview: number;
  collisions: Collision[];
  busy: boolean;
  onDismiss: () => void;
  onReview: () => void;
  onResolve: (ref: string, keep: "mine" | "theirs") => void;
}) {
  if (files.length === 0 && collisions.length === 0) return null;
  return (
    <div className="outside">
      {files.length === 0 ? null : (
        <p className="outside-notice" role="status">
          {files.length} file{files.length === 1 ? "" : "s"} changed outside the
          wizard — {toReview} change{toReview === 1 ? "" : "s"} to review.{" "}
          {toReview === 0 ? null : (
            <button type="button" className="link-button" onClick={onReview}>
              Review
            </button>
          )}{" "}
          <button type="button" className="link-button" onClick={onDismiss}>
            Dismiss
          </button>
        </p>
      )}
      {collisions.map((one) => (
        <div className="outside-collision" key={one.ref} role="alert">
          <p>
            <strong>{one.ref}</strong> was changed here and outside the wizard.
            Nothing can be saved until you choose.
          </p>
          <div className="review-sides">
            <div className="review-side">
              <h4>Mine</h4>
              {one.fields.length === 0 ? (
                <pre className="review-yaml">{one.mineText}</pre>
              ) : (
                <ul className="review-facts">
                  {one.fields.map((field) => (
                    <li key={field.field}>
                      {field.field}: {field.mine}
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div className="review-side">
              <h4>Theirs</h4>
              {one.fields.length === 0 ? (
                <pre className="review-yaml">{one.theirsText}</pre>
              ) : (
                <ul className="review-facts">
                  {one.fields.map((field) => (
                    <li key={field.field}>
                      {field.field}: {field.theirs}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
          <div className="review-buttons">
            <button type="button" disabled={busy} onClick={() => onResolve(one.ref, "mine")}>
              Keep mine
            </button>
            <button
              type="button"
              className="quiet"
              disabled={busy}
              onClick={() => onResolve(one.ref, "theirs")}
            >
              Keep theirs
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}
