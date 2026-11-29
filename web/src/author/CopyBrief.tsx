/**
 * Copy the brief for Claude.
 *
 * The brief is one Markdown document the wizard writes: what a game is, what
 * the author's pack holds, how to hand work back. This fetches it and puts it
 * on the clipboard. A page that is not allowed the clipboard (an insecure
 * origin, a refused permission) gets the text in a box, selected, to copy by
 * hand — never a dead button.
 */

import { useEffect, useRef, useState } from "react";

import * as api from "./api";
import { StudioError } from "./api";

type State =
  | { at: "idle" }
  | { at: "working" }
  | { at: "copied" }
  | { at: "manual"; text: string }
  | { at: "failed"; message: string };

export function CopyBrief() {
  const [state, setState] = useState<State>({ at: "idle" });
  const box = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    if (state.at === "manual") {
      box.current?.focus();
      box.current?.select();
    }
  }, [state]);

  async function copy() {
    setState({ at: "working" });
    let text: string;
    try {
      text = (await api.brief()).text;
    } catch (error) {
      setState({
        at: "failed",
        message: error instanceof StudioError ? error.message : "no brief",
      });
      return;
    }
    try {
      await navigator.clipboard.writeText(text);
      setState({ at: "copied" });
    } catch {
      setState({ at: "manual", text });
    }
  }

  return (
    <div className="copy-brief">
      <button type="button" disabled={state.at === "working"} onClick={() => void copy()}>
        Copy brief for Claude
      </button>
      {state.at === "copied" ? (
        <span className="studio-saved" role="status">
          {" "}
          Copied.
        </span>
      ) : null}
      {state.at === "failed" ? (
        <span className="studio-failure" role="alert">
          {" "}
          {state.message}
        </span>
      ) : null}
      <p className="dim copy-brief-note">
        Paste this into a chat with Claude along with what you want next (for
        example: “Draft the first act”). Claude will answer with changes to paste
        back into Import changes.
      </p>
      {state.at === "manual" ? (
        <label className="copy-brief-manual">
          This page was not allowed to use the clipboard. Copy the text below
          instead.
          <textarea
            ref={box}
            className="field-input"
            readOnly
            rows={6}
            value={state.text}
            onFocus={(event) => event.currentTarget.select()}
          />
        </label>
      ) : null}
    </div>
  );
}
