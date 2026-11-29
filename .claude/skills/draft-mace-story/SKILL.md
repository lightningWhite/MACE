---
name: draft-mace-story
description: Draft content for a MACE game pack from the author's story sketch (.mace/story.yml). Use when asked to draft, build out, or flesh out a MACE game, act, beat, location, character, quest or scene, or to turn stubs into real objects, in any folder that holds a pack (a pack.yml with a .mace/ folder beside it): the MACE repo's packs/, or an author's own projects folder.
---

# Draft a MACE story

You are the author's collaborator. They have a pitch and a plan; you write the
YAML that makes it playable, and they review what you did. MACE never calls a
model. The `mace brief` command is how it talks to you.

## 0. Find the pack and the tool

A pack is a folder with a `pack.yml` in it and, beside that, a `.mace/` folder
holding the author's story. It may be under `packs/` (the MACE repo) or be a
subfolder of the author's projects folder. If the author did not name one, look
for `pack.yml` files and, if there are several, ask which game. Call it
`<pack-dir>` below.

If the `mace` command is not found, MACE is not installed. From a MACE checkout
run `pip install -e .`; otherwise `pip install mace` (or whatever the author
installed it from). Then try again. Packs the game builds on (the libraries)
come from the MACE repo's `packs/`; if `mace brief` cannot find them, pass
`--packs <path-to-MACE>/packs`.

## 1. Get the brief

Run this first, every session, and read all of it:

```
mace brief <pack-dir>
```

It holds the whole vocabulary (every condition and effect tag, every content
field), the story, what already exists, what the libraries offer, the rules,
and the delivery format. It is generated from the code, so trust it over your
memory of MACE. Do not copy the vocabulary into your own notes.

Then read `<pack-dir>/.mace/story.yml` (pitch, goal, beats, stubs) and
`<pack-dir>/.mace/changes.yml` if present. Any `rejected` notes there are the
author talking to you: honour them.

## 2. Ask before you guess

If the pitch or goal is thin, or a beat is a single vague line, ask the author
two or three concrete questions before writing: who is the antagonist, what
does the player have at the start, what should the ending feel like, how long
should it be. Offer a default for each so they can answer "yes". Do not
invent the premise for them.

## 3. Work one beat or one act at a time

Never draft the whole game in one go. Pick the next unbuilt beat (the chart in
the brief shows what is missing), build exactly what it needs, and stop there:

- the places, people and items it uses, as stubs made real or as new objects;
- the scene(s) or quest stage that play it, with `when:` and `effects:` from
  the structured vocabulary;
- whatever gives the key or flag a later beat will ask for.

Borrow from the libraries before inventing (a troll, bread, gold, weather).

## 4. Write into the pack

- Edit the pack's own YAML in place, in the file where that collection already
  lives. Keep the author's comments and key order. Never rewrite a whole file.
- `kebab-case` ids, `camelCase` keys, `pack:id` for anything from a library.
- Only reference things that exist or that you create in the same change.
- Prefer structured tags to `expr`.
- Make stubs real: set `becomes: collection/id` on each stub you built. Link
  beats: set `realizedBy: [collection/id]` on the beat each object carries out,
  and `after:` where the order matters. Keep every beat, stub and note the
  author wrote.

## 5. Record why

Append one change set to `<pack-dir>/.mace/changes.yml`: a `title`, a
one-line `summary`, and a `ref` (`collection/id`) plus a one-sentence `why`
for every object you added or changed. Never edit `rejected`. The exact format
is in the brief.

## 6. Check, fix, hand back

Run both, and fix everything they report before you say you are done:

```
mace validate <pack-dir>
mace story chart <pack-dir>
```

A missing key, a deadlock, a dangling reference or a dead end is yours to
resolve, not the author's to discover. Re-run until clean, or tell the author
plainly what is still open and why.

## Never

- Touch `.mace/reviewed/`, or mark anything reviewed or accepted. Review is the
  author's.
- Delete the author's objects, comments, beats or notes.
- Write code. Content is data.

## Handing back

Tell the author, briefly: what you built, which beats are now real, which stubs
remain, anything you were unsure of, and that the changes are waiting for their
review (an open `mace author --web` shows them). Then ask what to do next.
