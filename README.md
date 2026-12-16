# Byline

The canonical home of the shared commit-identity guard and PR gate machinery for the Soliskit Studio repositories.

- `.credit-guard/strict_guard.py` audits every reachable commit for the required author and committer identity, which it reads from the `CREDIT_IDENTITY` environment variable. The Credit workflow sets it from the `CREDIT_IDENTITY` repository variable, as `Name <email>`, and the audit fails closed without it. `publication_gate.py` holds the commit message credit rules and is its pinned input.
- `.github/scripts/check_pr_title.py` and `check_pr_description.py` are the PR title and description checkers, with their trusted-base adapters `run_title_check.py` and `run_check.py`.
- `.github/credit-owner.json` lists the accounts allowed to own this repository.
- `.credit-guard/hook_entry.py` remains pinned by the required Credit workflow. No repository Git hook installs or runs it.
- `tests/` holds the pytest suite for the gate Python. `.github/workflows/test.yml` runs it on every push and pull request.
- `.github/workflows/line-endings.yml` fails on CRLF line endings.
- `.github/workflows/credit-identity.yml` produces the required check `Credit exact head v1` for this repository.

Byline has no `.github/pull_request_template.md`, which `run_check.py` reads, so Byline itself gets the identity check and the tests but not the PR title and description gate.

The other Soliskit Studio repositories run the required check from this repository's current main, so a change to `.credit-guard/` here applies to all of them at once. Changes here are held to the same identity check as the repositories that depend on it.
