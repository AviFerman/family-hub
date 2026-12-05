# Development workflow — every change is approved as a diff

## Flow
1. Claude (cloud session or Claude Code on aviserver) works on a `claude/<topic>` branch.
2. Claude opens a **pull request** to `main` and fills in the PR template.
3. The owner reviews the **Files changed** tab (diff) on GitHub — code *and* `.md` files — and either
   requests changes or approves and merges.
4. The server only runs `main` (`deploy/deploy.sh`).

## GitHub settings (one-time, owner)
Repo → Settings → Branches → *Add branch ruleset* for `main`:
- Require a pull request before merging (1 approval, dismiss stale approvals, require review from Code Owners)
- Require status checks: `backend`, `dashboard`, `scraper`, `compose`
- Block force pushes; restrict deletions
- (Optional) Require linear history

`CODEOWNERS` assigns `@AviFerman` to every path, so even documentation changes need approval.

> Note: GitHub does not let you approve your own PR. Because Claude's commits are pushed under your account,
> keep "Require approvals" at 0 but keep "Require a pull request" + status checks, **or** let Claude open PRs
> from a separate bot account and keep approvals at 1. Either way nothing reaches `main` without your merge click.

## Claude Code on aviserver
`.claude/settings.json` keeps Claude Code in ask-before-edit mode: every `Edit`/`Write` shows the diff and waits
for your approval; `git push` to `main` and force pushes are denied; `.env` files are unreadable.
Don't run Claude Code with `--dangerously-skip-permissions` in this repo.

## Commit style
`<area>: <imperative summary>` — e.g. `ingest: add Hapoalim xlsx parser`. Areas: backend, dashboard, scraper,
deploy, docs, ci, security.
