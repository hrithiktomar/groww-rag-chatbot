"""Phase 1 tests for the Loading stage."""

from __future__ import annotations

import json

import pytest

from backend import config
from ingestion import loader


def _scheme_html() -> str:
    next_data = {
        "props": {
            "pageProps": {
                "mfServerSideData": {
                    "scheme_name": "HDFC Test Fund Direct Growth",
                    "fund_house": "HDFC Mutual Fund",
                    "category": "Equity",
                    "sub_category": "ELSS",
                    "expense_ratio": "1.0",
                    "exit_load": "Exit load of 1% if redeemed within 1 year",
                    "min_sip_investment": 100,
                    "min_investment_amount": 100,
                    "mini_additional_investment": 100,
                    "benchmark_name": "NIFTY 100 Total Return Index",
                    "lock_in": {"years": 3, "months": 0, "days": 0},
                    "fund_manager": "Test Manager",
                    "launch_date": "01-Jan-2013",
                    "aum": 1234.5,
                    "nav": 99.9,
                    "nav_date": "04-Dec-2026",
                    "stamp_duty": "0.005% (from July 1st, 2020)",
                }
            }
        }
    }
    body = """
    <div class="header2025_headerContainer__x"><div>MENU NOISE SHOULD DISAPPEAR</div></div>
    <div>
      <div>HDFC Test Fund Direct Growth</div>
      <div>Very High Risk</div>
      <div>Minimum investments</div>
      <div>Min. for SIP</div><div>₹100</div>
      <div>Understand terms</div>
      <div>Exit load, stamp duty and tax</div>
      <div>Exit load</div>
      <div>Exit load of 1% if redeemed within 1 year</div>
      <div>Check past data</div>
      <div>About</div>
      <div>HDFC Test Fund Direct Growth is a Equity Mutual Fund Scheme launched by HDFC Mutual Fund. This scheme was made available to investors on 10 Dec 1999. Test Manager is the Current Fund Manager of HDFC Test Fund Direct Growth fund. The fund currently has an Asset Under Management(AUM) of ₹9,33,671 Cr and the Latest NAV as of 04 Dec 2026 is ₹99.90.</div>
      <div>The HDFC Test Fund Direct Growth is rated Very High risk. Minimum SIP Investment is set to ₹100.</div>
      <div>Investment Objective</div>
      <div>The scheme seeks long-term capital appreciation.</div>
      <div>Fund benchmark</div>
      <div>NIFTY 100 Total Return Index</div>
      <div>Scheme Information Document(SID)</div>
      <div>Fund house</div>
      <div>HDFC Mutual Fund</div>
      <div>Phone</div><div>022-1234567</div>
      <div>E-mail</div><div>test@example.com</div>
    </div>
    """
    return (
        "<html><body>"
        f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(next_data)}</script>'
        f"{body}</body></html>"
    )


def _page() -> dict:
    return {
        "doc_id": "hdfc-test-direct-growth",
        "url": "https://groww.in/mutual-funds/hdfc-test-direct-growth",
        "page_title": "HDFC Test Fund Direct Growth",
        "page_type": "scheme",
        "scheme_name": "HDFC Test Fund Direct Growth",
        "category": "ELSS",
    }


# --- Allowlist -------------------------------------------------------------
def test_fetch_html_rejects_unapproved_url(monkeypatch) -> None:
    def boom(*args, **kwargs):  # pragma: no cover - must not run
        raise AssertionError("network must not be called for a rejected URL")

    monkeypatch.setattr(loader.requests, "get", boom)
    with pytest.raises(loader.LoadingError):
        loader.fetch_html("https://example.com/fund")


def test_fetch_html_retries_transient_failure(monkeypatch) -> None:
    calls = {"n": 0}

    class Response:
        status_code = 200
        content = b"<html><body>ok</body></html>"
        text = "<html><body>ok</body></html>"

    def fake_get(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            class Bad:
                status_code = 503
                content = b""
                text = ""
            return Bad()
        return Response()

    monkeypatch.setattr(loader.requests, "get", fake_get)
    monkeypatch.setattr(loader.time, "sleep", lambda *_: None)

    html = loader.fetch_html(config.SOURCE_PAGES[1]["url"])
    assert "ok" in html
    assert calls["n"] == 2


# --- Extraction ------------------------------------------------------------
def test_extract_scheme_text_has_exact_facts() -> None:
    text = loader.extract_main_text(_scheme_html(), page_type="scheme")
    assert "Expense ratio: 1.00%" in text
    assert "Exit load: Exit load of 1% if redeemed within 1 year" in text
    assert "Minimum SIP investment: ₹100" in text
    assert "Fund benchmark: NIFTY 100 Total Return Index" in text
    assert "Lock-in period: 3 years" in text
    assert "Riskometer: Very High Risk" in text


def test_extract_scheme_text_drops_chrome_and_contact_details() -> None:
    text = loader.extract_main_text(_scheme_html(), page_type="scheme")
    assert "MENU NOISE" not in text
    assert "test@example.com" not in text
    assert "022-1234567" not in text


def test_extract_scheme_text_drops_stale_about_sentences() -> None:
    text = loader.extract_main_text(_scheme_html(), page_type="scheme")
    assert "9,33,671" not in text
    assert "Current Fund Manager" not in text
    assert "launched by HDFC Mutual Fund" in text


def test_extract_amc_text_excludes_contact_details() -> None:
    html = """
    <html><body><div>
      <div>Key information</div>
      <div>about HDFC Mutual Fund</div>
      <div>Mutual fund name</div><div>HDFC Mutual Fund</div>
      <div>AMC Incorporation Date</div><div>10 Dec 1999</div>
      <div>Phone</div><div>022-1234567</div>
      <div>E-mail</div><div>test@example.com</div>
      <div>How to invest in HDFC Mutual Funds?</div>
      <div>You can invest online or offline through an application form.</div>
      <div>The applicant should be KYC compliant.</div>
    </div></body></html>
    """
    text = loader.extract_main_text(html, page_type="amc")
    assert "HDFC Mutual Fund" in text
    assert "test@example.com" not in text
    assert "022-1234567" not in text
    assert "KYC compliant" not in text


def test_extract_rejects_short_text() -> None:
    with pytest.raises(loader.LoadingError):
        loader.extract_main_text("<html><body><div>tiny</div></body></html>")


# --- Documents -------------------------------------------------------------
def test_load_page_metadata(monkeypatch) -> None:
    monkeypatch.setattr(loader, "fetch_html", lambda url: _scheme_html())
    document = loader.load_page(_page())

    assert document["doc_id"] == "hdfc-test-direct-growth"
    assert document["source_url"] == _page()["url"]
    assert document["page_type"] == "scheme"
    assert document["ingested_at"] == config.SOURCE_UPDATED_AT
    assert document["content_hash"].startswith("sha256:")
    assert document["http_status"] == 200
    assert len(document["text"]) >= loader.MIN_TEXT_CHARS


def test_load_all_pages_reports_failures(monkeypatch) -> None:
    def fake_load(page):
        if page["doc_id"] in {"hdfc-large-cap-direct-growth", "hdfc-mid-cap-direct-growth"}:
            raise loader.LoadingError("simulated failure")
        return {
            "doc_id": page["doc_id"],
            "source_url": page["url"],
            "page_title": page["page_title"],
            "page_type": page["page_type"],
            "scheme_name": page["scheme_name"],
            "category": page["category"],
            "amc": config.AMC_NAME,
            "text": "x" * 300,
            "fetched_at": "2026-12-06T00:00:00Z",
            "ingested_at": config.SOURCE_UPDATED_AT,
            "content_hash": "sha256:test",
            "http_status": 200,
            "extraction_warnings": [],
        }

    monkeypatch.setattr(loader, "load_page", fake_load)
    documents, report = loader.load_all_pages()

    assert len(documents) == 3
    assert len(report["failed"]) == 2
    assert report["failed"][0]["error"] == "simulated failure"


def test_load_all_pages_aborts_below_three(monkeypatch) -> None:
    def fake_load(page):
        raise loader.LoadingError("down")

    monkeypatch.setattr(loader, "load_page", fake_load)
    with pytest.raises(loader.LoadingError):
        loader.load_all_pages()


def test_save_documents(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(loader.config, "RAW_DIR", tmp_path)
    documents = [{"doc_id": "doc-a", "text": "hello"}]
    report = {"loaded": ["doc-a"], "failed": [], "warnings": [], "ingested_at": "2026-12-06"}

    loader.save_documents(documents, report)

    assert (tmp_path / "doc-a.json").exists()
    assert (tmp_path / "ingestion_report.json").exists()
    saved = json.loads((tmp_path / "doc-a.json").read_text(encoding="utf-8"))
    assert saved["doc_id"] == "doc-a"
