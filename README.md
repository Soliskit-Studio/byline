# Byline

The shared commit-identity guard for the soliskit repositories.

- `.credit-guard/strict_guard.py` audits every reachable commit for the required author and committer identity. `publication_gate.py` and `denied.json` are its pinned inputs.
- `.github/scripts/identity_check.py` is the CI check that judges the commits an event introduces.
- `.github/workflows/credit-identity.yml` produces the required check `Credit exact head v1` for this repository.

The soliskit repositories are meant to fetch this repository's `main` when their identity check runs. Changes here are held to the same identity check as the repositories that depend on it.

The required check is `Credit exact head v1`.
