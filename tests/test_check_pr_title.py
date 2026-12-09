import check_pr_title


def test_plain_title_passes():
    assert check_pr_title.check("Fix the thing") == []


def test_leading_tag_fails():
    errors = check_pr_title.check("[CI] Fix the thing")
    assert errors == [
        'Start the title without a leading bracketed tag such as "[CI]".'
    ]


def test_tag_later_in_title_passes():
    assert check_pr_title.check("Fix the [CI] thing") == []


def test_empty_title_passes():
    assert check_pr_title.check("") == []


def test_unclosed_bracket_passes():
    assert check_pr_title.check("[unclosed title") == []
