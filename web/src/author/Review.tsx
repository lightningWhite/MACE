/**
 * Review: everything that changed since the author last looked.
 *
 * Nothing here knows what a change is. The wizard compared the project with
 * what the author last approved, grouped the differences by the beat they
 * serve, and wrote each side out for reading — English where it has some,
 * YAML where it does not. This file lays that out, and sends back what the
 * author decides: accept, edit (the object's ordinary editor, where saving is
 * approving), or reject with a note that goes into the next brief.
 * See docs/decisions/0012-claude-as-collaborator.md.
 */

import { useState } from "react";

import type { Change, ReviewScreen, Side } from "./protocol";

const MARKS: Record<Change["kind"], string> = {
  added: "+",
  changed: "~",
  removed: "-",
};

/** What a row says when nobody recorded a reason. */
const NO_REASON = "no reason given — edited outside the wizard";

function SideView({ title, side }: { title: string; side: Side }) {
  return (
    <div className="review-side">
      <h4>{title}</h4>
      {side.reads.length === 0 ? null : (
        <ul className="review-reads">
          {side.reads.map((line, index) => (
            <li key={index}>
              {line.text}
              {line.when === "always" ? null : (
                <span className="dim"> — if {line.when}</span>
              )}
            </li>
          ))}
        </ul>
      )}
      {side.facts.length === 0 ? null : (
        <ul className="review-facts dim">
          {side.facts.map((fact) => (
            <li key={fact.label}>
              {fact.label}: {fact.value}
            </li>
          ))}
        </ul>
      )}
      {/* The English above is what a reader wants; the file's own text is for
          the one who wants to check it, so it is there but closed — unless
          there is no English to read, when it is all there is. */}
      <details
        className="review-yaml-toggle"
        open={side.reads.length === 0 && side.facts.length === 0}
      >
        <summary>Show YAML</summary>
        <pre className="review-yaml">{side.text}</pre>
      </details>
    </div>
  );
}

function Detail({
  change,
  busy,
  onAccept,
  onReject,
  onEdit,
}: {
  change: Change;
  busy: boolean;
  onAccept: () => void;
  onReject: (note: string) => void;
  onEdit: () => void;
}) {
  const [rejecting, setRejecting] = useState(false);
  const [note, setNote] = useState("");
  return (
    <div className="review-detail">
      {change.diff.length === 0 ? null : (
        <ul className="review-diff">
          {change.diff.map((one) => (
            <li key={one.field}>
              <span className="review-field">{one.field}</span>
              <span className="review-was">{one.was}</span>
              <span className="review-arrow" aria-hidden="true">
                →
              </span>
              <span className="review-now">{one.now}</span>
            </li>
          ))}
        </ul>
      )}
      <div className="review-sides">
        {change.was === null ? null : (
          <SideView
            title={change.kind === "removed" ? "It used to be" : "Before"}
            side={change.was}
          />
        )}
        {change.now === null ? null : (
          <SideView title={change.kind === "added" ? "New" : "After"} side={change.now} />
        )}
      </div>
      <p className="dim review-home">in {change.home}</p>
      {rejecting ? (
        <div className="review-reject">
          <label>
            Why? (optional — it goes into the next brief for Claude)
            <textarea
              className="field-input"
              rows={2}
              value={note}
              onChange={(event) => setNote(event.target.value)}
            />
          </label>
          <div className="review-buttons">
            <button type="button" disabled={busy} onClick={() => onReject(note)}>
              Reject {change.name}
            </button>
            <button type="button" className="quiet" onClick={() => setRejecting(false)}>
              Cancel
            </button>
          </div>
        </div>
      ) : (
        <div className="review-buttons">
          <button type="button" disabled={busy} onClick={onAccept}>
            Accept
          </button>
          {change.editable ? (
            <button type="button" className="quiet" disabled={busy} onClick={onEdit}>
              Edit
            </button>
          ) : null}
          <button
            type="button"
            className="quiet"
            disabled={busy}
            onClick={() => setRejecting(true)}
          >
            Reject
          </button>
        </div>
      )}
    </div>
  );
}

export function Review({
  screen,
  busy,
  onAccept,
  onAcceptAll,
  onReject,
  onEdit,
  onChart,
}: {
  screen: ReviewScreen;
  busy: boolean;
  onAccept: (refs: string[]) => void;
  onAcceptAll: () => void;
  onReject: (refs: string[], note: string) => void;
  onEdit: (change: Change) => void;
  onChart: (changed: string[]) => void;
}) {
  const [open, setOpen] = useState<string | null>(null);

  if (screen.count === 0) {
    return (
      <section className="studio-section review">
        <h2>Review</h2>
        <p className="empty">Nothing to review. Everything is as you last left it.</p>
      </section>
    );
  }

  return (
    <section className="studio-section review">
      <h2>
        Review — {screen.count} change{screen.count === 1 ? "" : "s"} since you last
        looked
      </h2>
      <div className="review-bar">
        <button type="button" disabled={busy} onClick={onAcceptAll}>
          Accept all
        </button>
        <button
          type="button"
          className="link-button"
          onClick={() => onChart(screen.changed)}
        >
          See it on the chart
        </button>
      </div>
      {screen.groups.map((group) => (
        <div className="review-group" key={group.beat ?? "none"}>
          <h3>{group.beat === null ? group.title : `Beat: ${group.title}`}</h3>
          <ul className="review-list">
            {group.changes.map((change) => {
              const expanded = open === change.ref;
              return (
                <li key={change.ref} className={`review-item review-${change.kind}`}>
                  <button
                    type="button"
                    className="review-row"
                    aria-expanded={expanded}
                    aria-label={`${change.name}, ${change.label}`}
                    onClick={() => setOpen(expanded ? null : change.ref)}
                  >
                    <span className="review-mark" aria-hidden="true">
                      {MARKS[change.kind]}
                    </span>
                    <span className="review-name">{change.name}</span>
                    <span className="review-kind dim">{change.label}</span>
                    <span className="review-why">
                      {change.why === "" ? NO_REASON : `“${change.why}”`}
                    </span>
                  </button>
                  {expanded ? (
                    <Detail
                      change={change}
                      busy={busy}
                      onAccept={() => onAccept([change.ref])}
                      onReject={(note) => onReject([change.ref], note)}
                      onEdit={() => onEdit(change)}
                    />
                  ) : null}
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </section>
  );
}
