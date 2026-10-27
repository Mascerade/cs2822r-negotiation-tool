from __future__ import annotations

from app.citations import quote_in_text

DOC = (
    "Local authorities will be compensated at the rate set by the Border Authority, currently 6 Sitwani "
    "dinars (SD) per detained person per day.\n\nClaims must be accompanied by a verified register."
)


def test_exact_quote_verifies():
    assert quote_in_text("currently 6 Sitwani dinars (SD) per detained person per day", DOC)


def test_whitespace_case_and_smart_quotes_are_ignored():
    assert quote_in_text("CLAIMS   must be\naccompanied by a “verified” register", DOC)


def test_small_wording_slip_still_verifies():
    assert quote_in_text("local authorities are compensated at the rate set by the Border Authority, currently 6", DOC)


def test_paraphrase_does_not_verify():
    assert not quote_in_text("towns get paid a few dinars for each person they hold every day", DOC)


def test_short_quotes_need_an_exact_match():
    assert quote_in_text("verified register", DOC)
    assert not quote_in_text("verified registry", DOC)


def test_empty_quote_does_not_verify():
    assert not quote_in_text("  ...  ", DOC)
