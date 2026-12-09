"""Fetch the gate machinery from byline at a pinned ref and run one check.

The calling workflow embeds the byline ref (a full commit sha) and this
file's sha256, so the only unverified byte a repository ever runs is none:
this loader arrives hash-verified, and every file it loads is verified
against the hash manifest at the pinned ref before use. The PR head is
never read; repository-local inputs (credit-owner.json and the PR template)
come from the target repository's own trusted base, validated as exact
SHAs, exactly as the inline loaders did before.
"""

import hashlib
import json
import os
import re
import runpy
import sys
import tempfile
import urllib.request
from pathlib import Path

BYLINE_REPO = "Soliskit-Studio/byline"
MANIFEST = "gate-manifest.json"
RUNNERS = {
    "title": "run_title_check.py",
    "description": "run_check.py",
}
# Repository-local inputs each runner reads from its working directory.
BASE_INPUTS = {
    "title": ("credit-owner.json",),
    "description": ("credit-owner.json", "pull_request_template.md"),
}
SHA_RE = re.compile(r"[0-9a-f]{40}")


def fail(why):
    print("GATE LOADER FAILED CLOSED: " + why)
    sys.exit(1)


def github_fetch(repo, path, ref, token=None):
    if repo == BYLINE_REPO:
        # Every byline byte is verified against the pinned manifest before
        # use, so the unauthenticated raw host is sufficient and avoids the
        # API rate limit the shared runner IPs would otherwise hit.
        url = (
            "https://raw.githubusercontent.com/" + repo + "/" + ref + "/" + path
        )
        with urllib.request.urlopen(url, timeout=30) as response:
            return response.read()
    headers = {
        "Accept": "application/vnd.github.raw+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(
        "https://api.github.com/repos/" + repo + "/contents/" + path + "?ref=" + ref,
        headers=headers,
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def base_sha(repo, token):
    request = urllib.request.Request(
        "https://api.github.com/repos/" + repo + "/git/ref/heads/main",
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        sha = json.load(response)["object"]["sha"]
    if not SHA_RE.fullmatch(sha):
        fail("invalid base SHA from the API")
    return sha


def post_status(repo, sha, token, state, description, context):
    request = urllib.request.Request(
        "https://api.github.com/repos/" + repo + "/statuses/" + sha,
        data=json.dumps(
            {"state": state, "context": context, "description": description}
        ).encode(),
        method="POST",
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        response.read()


def event_head_sha(env):
    with open(env["GITHUB_EVENT_PATH"]) as event_file:
        event = json.load(event_file)
    sha = event["pull_request"]["head"]["sha"]
    if not SHA_RE.fullmatch(sha):
        fail("invalid event head SHA")
    return sha


def verified_files(fetcher, ref, names, hashes):
    files = {}
    for name in names:
        if name not in hashes:
            fail(name + " is not in the pinned manifest")
        raw = fetcher(BYLINE_REPO, name, ref)
        actual = hashlib.sha256(raw).hexdigest()
        if actual != hashes[name]:
            fail(name + " hash differs from the pinned manifest")
        files[name] = raw
    return files


def run(check, byline_ref, expected_version, env, fetcher, resolve_base):
    if check not in RUNNERS:
        fail("unknown check " + repr(check))
    pending_sha = None
    if check == "title":
        # Parity with the old inline loaders: the title status goes pending
        # before any work and error if the loader itself fails closed. The
        # description runner manages its own statuses, including recovery.
        pending_sha = event_head_sha(env)
        post_status(
            env["GITHUB_REPOSITORY"], pending_sha, env["GH_TOKEN"],
            "pending", "Checking the current title.", "PR title",
        )
    try:
        return dispatch(check, byline_ref, expected_version, env, fetcher, resolve_base)
    except BaseException:
        if pending_sha is not None:
            post_status(
                env["GITHUB_REPOSITORY"], pending_sha, env["GH_TOKEN"],
                "error", "Title could not be verified.", "PR title",
            )
        raise


def dispatch(check, byline_ref, expected_version, env, fetcher, resolve_base):
    if not SHA_RE.fullmatch(byline_ref):
        fail("BYLINE_REF must be a full commit sha")
    repo = env["GITHUB_REPOSITORY"]
    token = env["GH_TOKEN"]
    manifest_raw = fetcher(BYLINE_REPO, MANIFEST, byline_ref)
    try:
        manifest = json.loads(manifest_raw.decode("utf-8"))
        hashes = manifest["files"]
        version = manifest["version"]
    except (ValueError, KeyError, UnicodeError) as error:
        fail("manifest at the pinned ref is malformed: " + str(error))
    if version != expected_version:
        fail("manifest version " + repr(version) + " != pinned " + repr(expected_version))
    runner = RUNNERS[check]
    names = [runner]
    if runner == "run_title_check.py":
        names.append("check_pr_title.py")
    else:
        names.append("check_pr_description.py")
    files = verified_files(fetcher, byline_ref, names, hashes)
    files[MANIFEST] = manifest_raw
    base = resolve_base(repo, token)
    with tempfile.TemporaryDirectory() as work:
        target = Path(work)
        for name, raw in files.items():
            (target / Path(name).name).write_bytes(raw)
        for name in BASE_INPUTS[check]:
            raw = fetcher(repo, ".github/" + name, base, token)
            (target / name).write_bytes(raw)
        previous = os.getcwd()
        os.chdir(target)
        try:
            result = runpy.run_path(str(target / runner))["main"]()
        finally:
            os.chdir(previous)
    return result


def main():
    check = os.environ.get("GATE_CHECK", "")
    byline_ref = os.environ.get("BYLINE_REF", "")
    expected_version = os.environ.get("BYLINE_VERSION", "gate-v1")
    result = run(
        check, byline_ref, expected_version, os.environ, github_fetch, base_sha
    )
    return bool(result)


if __name__ == "__main__":
    sys.exit(main())
