import pytest
from verify_description_release import FILES, SOURCE_REPO, verify


def test_uses_exact_release_and_checks_every_copy():
    commit = "a" * 40
    requested = []

    def upstream(pin, path):
        requested.append((pin, path))
        return FILES[path].encode()

    verify("o/r", commit, str.encode, upstream)
    assert requested == [(commit, path) for path in FILES]


@pytest.mark.parametrize("pin", [None, "main", "a" * 39, "A" * 40])
def test_rejects_non_immutable_consumer_pin(pin):
    with pytest.raises(ValueError, match="exact Byline commit"):
        verify("o/r", pin, None, None)


def test_refuses_mismatched_copy():
    with pytest.raises(ValueError, match="differs from pinned Byline"):
        verify("o/r", "a" * 40, lambda _: b"changed", lambda *_: b"canonical")


def test_canonical_repository_does_not_fetch_itself():
    verify(SOURCE_REPO, None, None, None)
    with pytest.raises(ValueError, match="canonical repository"):
        verify(SOURCE_REPO, "a" * 40, None, None)
