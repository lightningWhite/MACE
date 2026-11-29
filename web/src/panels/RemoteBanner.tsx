/**
 * Who made the game being played, when it is not one MACE ships.
 *
 * A game opened from a link is somebody's, not ours: nobody here has read it.
 * The engine runs it through the same validators as everything else and it
 * cannot do anything but be a game, but a player is still owed being told
 * whose it is and that nobody checked it. The repo link is how they find out.
 */

import type { GameLink } from "../remote";

export function RemoteBanner({ link, name }: { link: GameLink; name: string }) {
  return (
    <p className="remote-banner" role="note">
      Playing <strong>{name}</strong> from{" "}
      <a href={link.repoUrl} target="_blank" rel="noopener noreferrer">
        github.com/{link.owner}/{link.repo}
      </a>{" "}
      — not reviewed by MACE.
    </p>
  );
}
