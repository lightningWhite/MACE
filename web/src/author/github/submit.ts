/**
 * "Submit to the gallery": the pre-filled issue form for a published game.
 *
 * Submitting is a GitHub issue in the MACE repository, made from the form at
 * `.github/ISSUE_TEMPLATE/gallery-submission.yml`. GitHub fills a form's
 * fields from query parameters named after the field ids, so this is a link,
 * not an API call: the author reviews the form on GitHub and presses the
 * button there themselves. Nothing is sent from the client.
 */

/** The form's own file name, which is also its `template=` value. */
export const SUBMISSION_TEMPLATE = "gallery-submission.yml";

/** The form's field ids, as written in the template (a test keeps them in step). */
export const SUBMISSION_FIELDS = {
  title: "game_title",
  repo: "repo",
  path: "path",
  commit: "commit",
} as const;

/** What a submission says about one published game. */
export interface Submission {
  /** The game's name. */
  title: string;
  /** The public repository holding it, `owner/name`. */
  repo: string;
  /** The game's folder in that repository. */
  path: string;
  /** The 40-hex commit holding exactly this version. */
  commit: string;
}

/** A full commit hash: the check has to be of exactly one version. */
export function isCommitSha(text: string): boolean {
  return /^[0-9a-f]{40}$/.test(text);
}

/**
 * The link that opens the submission form with this game filled in.
 *
 * @param web - GitHub's web address (`https://github.com`).
 * @param galleryRepo - the MACE repository the issue is filed in.
 */
export function submissionUrl(web: string, galleryRepo: string, one: Submission): string {
  const query = new URLSearchParams({
    template: SUBMISSION_TEMPLATE,
    title: `Gallery submission: ${one.title}`,
    [SUBMISSION_FIELDS.title]: one.title,
    [SUBMISSION_FIELDS.repo]: one.repo,
    [SUBMISSION_FIELDS.path]: one.path,
    [SUBMISSION_FIELDS.commit]: one.commit,
  });
  // URLSearchParams writes a space as `+`; GitHub's forms want `%20`.
  return `${web}/${galleryRepo}/issues/new?${query.toString().replace(/\+/g, "%20")}`;
}
