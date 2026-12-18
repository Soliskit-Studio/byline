# Byline

The canonical home of the shared commit-identity rules and PR gate machinery for the Soliskit Studio repositories.

- `.byline/commit_history.py` verifies every reachable commit for the required author and committer identity, which it reads from the `BYLINE_IDENTITY` environment variable. The Byline workflow sets it from the `BYLINE_IDENTITY` organization variable, as `Name <email>`, and verification stops without it. `message_rules.py` holds the commit message rules. The workflow pins the hashes of both files.
- `.github/scripts/check_pr_title.py` and `check_pr_description.py` are the PR title and description checkers, with their trusted-base adapters `run_title_check.py` and `run_check.py`. The description checker also refuses a tool or co-author credit line, judged by its shape as the commit rules judge one.
- `.github/repository-owners.json` lists the accounts allowed to own this repository.
- `tests/` holds the pytest suite for the gate Python. `.github/workflows/test.yml` runs it on every push and pull request.
- `.github/workflows/line-endings.yml` fails on CRLF line endings.
- `.github/workflows/byline.yml` produces the required check `Byline` for this repository.
- `.github/workflows/verify-bylines.yml` is the shared Byline check that the other repositories call.

Byline publishes the canonical pull request template and description checker. Each consuming repository keeps a byte-identical template for GitHub's PR form, copies the scripts, and sets `source_commit` in `.github/description-policy.json` to the approved Byline commit, the same commit its Byline caller pins. The shared Byline check refuses a pull request that leaves the two apart. Both the event check and exact-head recovery load only trusted main files and verify the copies against that pin before running them. Byline itself uses its trusted main directly. PR title policies keep their existing configuration.

The policy lists the repository's own code directories and files in `code_prefixes` and `code_files`, and may name extra test-only directories and exact test files for Test Change. Workflows under `.github/workflows/` always count as code, listed or not. Changes to code paths and test paths, including `tests/`, always require a class, so No Class Needed cannot cover them. A test path may not overlap a code path or a workflow in either direction, and Test Change refuses any code or workflow path. Test Change stands alone, applies only when every changed path is a test (both paths count for renames), and requires the existing requirement or contract and related tests. The reviewer still checks the meaning of the answers; the checker only checks structure and paths.

The other Soliskit Studio repositories produce the required check `Byline` by calling `verify-bylines.yml` from their own `.github/workflows/byline.yml`, pinned to one commit of this repository. A change to that shared workflow reaches a repository only when its pin moves. A pull request there may change the caller only by moving the pin forward to a later commit on this repository's main; any other change to the caller needs a separate trusted bootstrap. The commit rules themselves still come from this repository's current main, so a change to `.byline/` here applies to all of them at once. Changes here are held to the same identity check as the repositories that depend on it.
