# Byline

The canonical home of the shared commit-identity guard and PR gate machinery for the Soliskit Studio repositories.

- `.credit-guard/strict_guard.py` audits every reachable commit for the required author and committer identity. `publication_gate.py` is its pinned input.
- `.github/scripts/identity_check.py` is the CI check that judges the commits an event introduces.
- `.github/scripts/check_pr_title.py` and `check_pr_description.py` are the PR title and description checkers, with their trusted-base adapters `run_title_check.py` and `run_check.py`.
- `.github/scripts/gate_loader.py` is the loader other repositories embed. It fetches the machinery at a pinned commit sha, checks each file against `gate-manifest.json` at that ref, and takes `credit-owner.json` and the PR template from the target repository's own trusted base. The PR head is never read.
- `gate-manifest.json` lists the sha256 of each file the loader may fetch. `owner-identity.json` holds the required author and committer identity, and `.github/credit-owner.json` lists the accounts allowed to own this repository.
- `.credit-guard/hook_entry.py` remains pinned by the required Credit workflow. No repository Git hook installs or runs it.
- `tests/` holds the pytest suite for the gate Python. `.github/workflows/test.yml` runs it on every push and pull request.
- `.github/workflows/credit-check.yml` checks the identity of newly introduced commits on every push and pull request, and `.github/workflows/line-endings.yml` fails on CRLF line endings.
- `.github/workflows/credit-identity.yml` produces the required check `Credit exact head v1` for this repository.

Byline has no `.github/pull_request_template.md`, which `run_check.py` and the loader read, so Byline itself gets the identity check and the tests but not the PR title and description gate.

The Soliskit Studio repositories are being cut over to fetch this machinery at a pinned, hash-verified version. Until a repository's cutover lands, its own synced copy runs. Changes here are held to the same identity check as the repositories that depend on it.
