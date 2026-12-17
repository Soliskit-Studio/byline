# Byline

The canonical home of the shared commit-identity rules and PR gate machinery for the Soliskit Studio repositories.

- `.byline/commit_history.py` verifies every reachable commit for the required author and committer identity, which it reads from the `BYLINE_IDENTITY` environment variable. The Byline workflow sets it from the `BYLINE_IDENTITY` repository variable, as `Name <email>`, and verification stops without it. `message_rules.py` holds the commit message rules, and `git_hooks.py` runs both from local `commit-msg` and `pre-push` hooks. The workflow pins the hash of all three files.
- `.credit-guard/` holds the previous copy of these rules under their old names. Repositories that have not switched to the Byline workflow still run it, so it stays until they have.
- `.github/scripts/check_pr_title.py` and `check_pr_description.py` are the PR title and description checkers, with their trusted-base adapters `run_title_check.py` and `run_check.py`.
- `.github/repository-owners.json` lists the accounts allowed to own this repository.
- `tests/` holds the pytest suite for the gate Python. `.github/workflows/test.yml` runs it on every push and pull request.
- `.github/workflows/line-endings.yml` fails on CRLF line endings.
- `.github/workflows/byline.yml` produces the required check `Byline` for this repository.

Byline has no `.github/pull_request_template.md`, which `run_check.py` reads, so Byline itself gets the identity check and the tests but not the PR title and description gate.

The other Soliskit Studio repositories run the required check from this repository's current main, so a change to `.byline/` here applies to all of them at once. Changes here are held to the same identity check as the repositories that depend on it.
