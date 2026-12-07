"""Phase 4 tests for scheme resolution."""

from __future__ import annotations

from backend import schemes


def test_resolves_each_scheme_alias() -> None:
    cases = {
        "What is the expense ratio of HDFC Large Cap Fund Direct Growth?": "hdfc-large-cap-direct-growth",
        "exit load for hdfc flexi cap": "hdfc-flexi-cap-direct-growth",
        "lock-in for HDFC ELSS Tax Saver": "hdfc-elss-tax-saver-direct-growth",
        "minimum sip for hdfc mid cap fund": "hdfc-mid-cap-direct-growth",
    }
    for query, expected in cases.items():
        resolution = schemes.resolve_scheme(query)
        assert resolution.status == "resolved"
        assert resolution.doc_id == expected


def test_resolves_amc_aliases() -> None:
    for query in ("Tell me about HDFC Mutual Fund", "HDFC AMC", "the fund house"):
        resolution = schemes.resolve_scheme(query)
        assert resolution.status == "resolved"
        assert resolution.doc_id == schemes.AMC_DOC_ID


def test_specific_scheme_wins_over_amc_alias() -> None:
    resolution = schemes.resolve_scheme(
        "HDFC Mutual Fund large cap fund expense ratio"
    )
    assert resolution.status == "resolved"
    assert resolution.doc_id == "hdfc-large-cap-direct-growth"


def test_multiple_schemes_are_ambiguous() -> None:
    resolution = schemes.resolve_scheme("Compare HDFC Large Cap and HDFC Mid Cap")
    assert resolution.status == "ambiguous"
    assert set(resolution.candidates) == {
        "hdfc-large-cap-direct-growth",
        "hdfc-mid-cap-direct-growth",
    }


def test_other_amc_is_out_of_scope() -> None:
    resolution = schemes.resolve_scheme("What is the expense ratio of Axis Bluechip Fund?")
    assert resolution.status == "out_of_scope"


def test_no_scheme_returns_none() -> None:
    resolution = schemes.resolve_scheme("What is an expense ratio?")
    assert resolution.status == "none"


def test_empty_query_returns_none() -> None:
    assert schemes.resolve_scheme("   ").status == "none"


def test_get_scheme_and_list_schemes() -> None:
    page = schemes.get_scheme("hdfc-mid-cap-direct-growth")
    assert page is not None
    assert page["page_type"] == "scheme"
    assert schemes.get_scheme("does-not-exist") is None
    assert len(schemes.list_schemes()) == 4
