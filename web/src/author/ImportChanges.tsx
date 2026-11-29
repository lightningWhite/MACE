/**
 * Import changes: paste what Claude answered with.
 *
 * The wizard parses the bundle and writes it into the pack; none of it is
 * approved yet, so it all turns up in Review with the reason Claude gave. A
 * bundle that does not parse is refused with what is wrong and nothing is
 * written, and the text stays in the box to be fixed.
 */

import { useState } from "react";

import * as api from "./api";
import { StudioError } from "./api";
import { isImported, type Frame, type Imported } from "./protocol";

export function ImportChanges({
  onFrame,
  onReview,
}: {
  /** Take in the reply, so the header and the review count move. */
  onFrame: (frame: Frame) => void;
  onReview: () => void;
}) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<{ imported: Imported; waiting: number } | null>(
    null,
  );

  async function send() {
    setBusy(true);
    setError(null);
    setDone(null);
    try {
      const frame = await api.importChanges(text);
      onFrame(frame);
      if (isImported(frame.screen)) {
        setDone({
          imported: frame.screen.imported,
          waiting: frame.desk.toReview ?? 0,
        });
        setText("");
      }
    } catch (failure) {
      setError(
        failure instanceof StudioError ? failure.message : "something went wrong",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="studio-section import-changes">
      <h2>Import changes</h2>
      <label>
        <span className="dim">Paste Claude’s answer here</span>
        <textarea
          className="field-input import-box"
          rows={14}
          value={text}
          placeholder={"changes:\n  title: …\n  objects:\n    locations:\n      - id: …"}
          disabled={busy}
          onChange={(event) => setText(event.target.value)}
        />
      </label>
      <div className="review-buttons">
        <button
          type="button"
          disabled={busy || text.trim() === ""}
          onClick={() => void send()}
        >
          Import
        </button>
      </div>
      {error === null ? null : (
        <p className="studio-failure import-error" role="alert">
          {error}
          {/[.!?]$/.test(error) ? "" : "."}
          <span className="dim"> Nothing was written.</span>
        </p>
      )}
      {done === null ? null : (
        <div className="import-result" role="status">
          <p>
            <strong>Imported: {done.imported.title}</strong>
          </p>
          {done.imported.summary === "" ? null : <p>{done.imported.summary}</p>}
          <p>
            {done.imported.added.length} new, {done.imported.replaced.length} replaced
            {done.imported.story.length === 0
              ? ""
              : `; story: ${done.imported.story.join(", ")}`}
            .
          </p>
          {done.imported.problems.length === 0 ? null : (
            <>
              <p>The new content has problems (imported anyway):</p>
              <ul className="problems">
                {done.imported.problems.map((one) => (
                  <li key={one}>{one}</li>
                ))}
              </ul>
            </>
          )}
          <p>
            <button type="button" className="link-button" onClick={onReview}>
              {done.waiting} change{done.waiting === 1 ? "" : "s"} to review
            </button>
          </p>
        </div>
      )}
    </section>
  );
}
