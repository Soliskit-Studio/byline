# Byline

The canonical home of the shared commit-identity guard and PR gate machinery for the Soliskit Studio repositories.

- `.credit-guard/strict_guard.py` audits every reachable commit for the required author and committer identity. `publication_gate.py` is its pinned input.
- `.github/scripts/identity_check.py` is the CI check that judges the commits an event introduces.
- `.github/scripts/check_pr_title.py` and `check_pr_description.py` are the PR title and description checkers, with their trusted-base adapters `run_title_check.py` and `run_check.py`.
- `tests/` holds the pytest suite covering all of the gate Python. `.github/workflows/test.yml` runs it on every push and pull request.
- `.github/workflows/credit-identity.yml` produces the required check `Credit exact head v1` for this repository.

The Soliskit Studio repositories are being cut over to fetch this machinery at a pinned, hash-verified version. Until a repository's cutover lands, its own synced copy runs. Changes here are held to the same identity check as the repositories that depend on it.
