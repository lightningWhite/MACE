# ADR-0012 — Working with Claude: a brief out, changes back, review before trust

**Status:** Accepted

## Context

An author with a pitch ([ADR-0011](0011-story-first-authoring.md)) and a
language model could have a full first draft of their game in minutes:
places, people, items, quests, the scenes that join them. Then they would
spend their time on what they're best at, reading it and making it theirs,
instead of filling in forms one field at a time.

There are two ways to wire that up. MACE could call a model itself, which
means API keys, billing, a server (the Pages build has none), and sending
someone's unpublished game to a service from inside our code. Or MACE could
make itself easy for a model the author *already uses* to work with: Claude
Code in a terminal, or a claude.ai chat in a browser tab.

The second is possible because of decisions already made. The pack is plain,
hand-editable YAML ([ADR-0001](0001-yaml-as-authoring-format.md)), the
vocabulary is structured rather than magic strings
([ADR-0003](0003-structured-conditions-and-effects.md)), and every object is
schema-validated. A model can write that format as well as a person can,
provided it's told the format accurately.

Those two tools reach the pack differently. Claude Code can read and write
the files itself, and run `mace validate` to check its own work. A chat can
only hand back text for the author to paste. Both have to end up in the same
place: the author sees clearly what was drafted and decides what stays.

## Decision

**MACE never calls a model.** It does three things instead: it tells Claude
everything it needs (a **brief**), it lets Claude's work arrive by whichever
route suits the tool, and it shows the author **every change since they last
reviewed** before they trust it.

### The brief

`mace brief <pack>` (and a *Copy brief for Claude* button in the author
client, which works offline because it is just text to the clipboard)
produces one self-contained Markdown document:

- what a MACE game is, in a page;
- the content vocabulary, **generated** from `builders.py`, `language.py`
  and the JSON Schemas, so it can't fall out of date with the engine;
- the pack's `story.yml` (pitch, goal, spine, stubs) and an inventory of what
  already exists, with ids, so Claude builds on the game instead of next to
  it;
- the libraries the pack can draw from, so Claude borrows `fantasy.core`'s
  troll rather than inventing a fourth one;
- the rules: kebab-case ids, references only to things that exist or are
  created in the same change, no `expr` where a structured tag will do, a
  reason for every object;
- any notes the author left when rejecting earlier drafts;
- how to deliver the work, for both routes below.

### Two routes in

**Claude Code writes the pack directly.** This is the easy route for it,
since the pack is just files. A project skill, `.claude/skills/draft-mace-story/`,
gives it the working loop:

1. Run `mace brief <pack>` and read `.mace/story.yml`.
2. Write or edit objects in the pack's own YAML files, in the files where
   that collection already lives, keeping the author's comments.
3. Make stubs real by recording `becomes:` on them, and link beats to what
   carries them out (`realizedBy:`).
4. Record a reason for each object it touched in `.mace/changes.yml` (below).
5. Run `mace validate <pack>` and `mace story chart <pack>`, and fix what
   they report before handing back. Missing keys and deadlocks are Claude's
   to resolve, not the author's to discover.
6. Never touch `.mace/reviewed/` and never mark anything reviewed. Review
   is the author's.

**A chat hands back a bundle.** One YAML document the author pastes into
*Import changes* (author client or CLI):

```yaml
changes:
  title: First act — the river crossing
  summary: Builds beats 1–3 and the ferryman, locket, and chapel stubs.
  objects:
    entities:
      - id: ferryman
        why: Stub "the old ferryman"; gatekeeper of beat 1.
        value: { name: Old Tam, kind: actor, ... }
    locations:
      - id: drowned-chapel
        why: Stub "the drowned chapel"; where beat 3's locket is found.
        value: { name: The Drowned Chapel, ... }
  story:          # optional: beats/stubs added, or linked to what they became
    ...
```

The bundle and `.mace/changes.yml` have models and JSON Schemas
(`schemas/bundle.schema.json`, `schemas/changes.schema.json`), and the
[schema reference](../04-schema-reference.md#mace-changesyml-and-the-chat-bundle)
has the field tables. The log is one `changeLog:` key holding `sets` (the
change sets, as above) and `rejected` (`{ref, note}`, written by review).
Importing does what Claude Code would have done by hand: it writes each
object into the pack through the normal `Step.write` path, comments and file
layout respected, and records the `title`, `summary` and each `why:` in
`.mace/changes.yml`. After that the two routes look exactly the same.

### Review: everything since you last looked

`.mace/reviewed/` holds a copy of the pack's content files **as the author
last approved them**. The review screen is the difference between that copy
and the files on disk, one entry per object, grouped by beat:

```
  REVIEW — 9 changes since you last looked             First act — the river crossing

    Beat: Find the locket
      + The Drowned Chapel      new place     "where beat 3's locket is found"
      + A tarnished locket      new item      "stub: the locket"
      ~ Sister Maud             changed       "now hints at the chapel"
    Beat: Earn Tam's trust
      + Old Tam                 new character "gatekeeper of beat 1"
    Not tied to a beat
      ~ north-road              changed       (no reason given — edited outside the wizard)

    [ Accept all ]  [ Show the chart as it would be ]
```

Each object is shown as it is everywhere else: in English via `language.py`
and the live preview, with a changed object's before and after side by side,
and with its `why:`. The dependency chart is drawn with the changed nodes
marked. Validation runs as normal. Per object:

- **Accept**: copy it into `.mace/reviewed/`. It's now part of the game you
  approved.
- **Edit**: open it in the ordinary editor. Saving there counts as approving
  your own edit.
- **Reject**: put the reviewed copy back (or delete the object if it's new),
  with an optional line saying why. Those lines go into the next brief, so
  "make the ferryman greedier" reaches Claude's next draft without the author
  having to explain it again.

Three rules make this hold together:

- **The author's own edits in the wizard are approved as they're saved.**
  Review is for changes the author didn't make through the wizard, not a
  second step for the ones they did.
- **No baseline means everything is approved.** The first time a pack is
  opened without `.mace/reviewed/`, the current files become the baseline,
  so an existing game doesn't open to "142 changes".
- **Unreviewed changes are live.** They're in the pack, so playtesting
  includes them, which is exactly how an author should judge a draft. The
  task list shows *9 changes to review*, and export warns about unreviewed
  changes but doesn't block, the same as everything else in the wizard.

**An open author client notices changes on disk.** With `mace author --web`
open while Claude Code works in a terminal, the studio checks whether any
pack file changed whenever the client asks for a screen. If one did, it
reloads the project and the review count goes up. If the author has an
unsaved edit to an object that also changed on disk, they're told and asked
which to keep, never silently overwritten. This is new: today the studio
loads a project once and keeps it.

## Alternatives

- **MACE calls the Claude API.** Rejected for now: keys, cost, a server the
  static build doesn't have, and the author's unpublished game leaving the
  machine because of code we wrote rather than a tool they chose. Nothing
  here rules it out later. A built-in call would just be a third route in,
  landing in the same review.
- **A separate proposals folder that nothing loads until accepted.** This was
  the first draft of this decision. Rejected because it gives Claude Code
  a worse job (writing a bundle instead of the files it can already write),
  keeps drafts out of playtests, and only covers the route it was built for.
  A baseline covers every route, hand-edits included, with one mechanism.
- **Git as the baseline.** Rejected as the requirement: most authors aren't
  git users, and a git diff reviews as text, not as a story. An author who
  uses git loses nothing, since `.mace/reviewed/` is just more files, and can
  leave it out of the repo with `.gitignore` if they like.
- **A hand-maintained prompt in the docs.** Rejected as the source of truth:
  it would go stale the first time a tag is added. Generating the vocabulary
  section from the code that defines it is the same rule the wizard's
  coverage tests enforce.

## Consequences

- Whatever Claude writes is untrusted input, the same as any content pack
  (rule 5): it goes through the same models and validator, and nothing in it
  is evaluated.
- The brief generator has to stay complete, so it gets the same guard as
  `builders.py`: a test that fails when a tag or a content field exists that
  the brief doesn't describe.
- Claude will sometimes write something the validator rejects. That's fine,
  because projects already tolerate wrong content
  ([Authoring § loading content that is still wrong](../09-authoring-and-wizard.md#the-project-and-loading-content-that-is-still-wrong))
  and the review shows the problem against the object.
- `.mace/reviewed/` roughly doubles a pack's size on disk. Packs are
  kilobytes of YAML, so that's acceptable. It's authoring metadata, so it's
  never exported or shared. An author's own backups do carry it: the
  whole-project zip and the private `mace-projects` repo
  ([ADR-0013](0013-the-wizard-runs-in-the-tab.md),
  [ADR-0014](0014-games-live-in-their-authors-repos.md)). Without it, a
  restore would have no baseline and would silently approve what was waiting
  for review.
- The studio picks up a reload-on-change check, which is the one part of
  this that touches existing code paths rather than adding new ones.
- The same machinery serves an author with no AI at all. A friend's bundle,
  or an evening of hand-editing YAML, reviews the same way.
