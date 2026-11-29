# MACE sign-in helper

A tiny [Cloudflare Worker](https://developers.cloudflare.com/workers/) that
finishes "Sign in with GitHub" for the author client. It swaps GitHub's
one-time code for a token, which needs the GitHub App's client secret and
cannot be done from a browser. It stores nothing, logs nothing, and never sees
anyone's game: the client talks to GitHub directly for everything else. It
answers only `POST`, only for the Pages origin and `localhost`, and has no
other routes. The free plan is far more than enough.

It is the same Worker as the one in
[my-schema](https://github.com/lightningWhite/my-schema/tree/main/worker),
deployed separately because it belongs to a separate GitHub App.

The full one-time setup (registering the app, deploying this, and telling the
Pages build about both) is in [docs/github-setup.md](../docs/github-setup.md).
Short version, from this folder:

```sh
npx wrangler login
npx wrangler secret put GITHUB_CLIENT_ID
npx wrangler secret put GITHUB_CLIENT_SECRET
npx wrangler deploy
```

`deploy` prints the Worker's address. That address is the repository variable
`MACE_AUTH_WORKER_URL`.

Change `ALLOWED_ORIGIN` in `wrangler.toml` first if the client is served from
somewhere other than `https://lightningwhite.github.io`.
