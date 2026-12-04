"""web_search with a FAKE Anthropic client (no network, no cost)."""
from types import SimpleNamespace as NS

import pytest

from agent.registry import build_default_registry
from tools.db import ToolError
from tools.web_search import looks_official, web_search


def fake_response():
    return NS(usage=NS(input_tokens=900, output_tokens=120), content=[
        NS(type="server_tool_use", input={"query": "Germany student visa Baku"}),
        NS(type="web_search_tool_result", content=[
            NS(url="https://baku.diplo.de/visa", title="Visa - German Embassy Baku", page_age="2026-10-01"),
            NS(url="https://someblog.example.com/visa-tips", title="My visa story", page_age=None)]),
        NS(type="text", text="The embassy lists the documents on its visa page.",
           citations=[NS(url="https://baku.diplo.de/visa", title="Visa - German Embassy Baku")]),
    ])


class FakeClient:
    def __init__(self, response=None, error=None):
        self.calls, self.response, self.error = [], response, error
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.response


def test_search_uses_the_server_tool_and_returns_sources():
    client = FakeClient(fake_response())
    res = web_search("Germany student visa documents", client=client)
    tool = client.calls[0]["tools"][0]
    assert tool["name"] == "web_search" and tool["type"].startswith("web_search_") and tool["max_uses"] == 2
    assert res["summary"].startswith("The embassy")
    assert [s["url"] for s in res["sources"]] == ["https://baku.diplo.de/visa", "https://someblog.example.com/visa-tips"]
    assert res["official_sources_found"] and "NOT VERIFIED" in res["note"]
    assert res["searches_made"] == ["Germany student visa Baku"]


def test_official_heuristic():
    assert looks_official("https://www.daad.de/en/")
    assert looks_official("https://www.gov.uk/student-visa")
    assert not looks_official("https://someblog.example.com/visa")


def test_errors_become_readable_tool_errors():
    with pytest.raises(ToolError, match="temporary"):
        web_search("x visa", client=FakeClient(error=RuntimeError("connection reset")))
    with pytest.raises(ToolError):
        web_search("  ", client=FakeClient(fake_response()))
    only_error = NS(usage=None, content=[NS(type="web_search_tool_result", content=NS(error_code="max_uses_exceeded"))])
    with pytest.raises(ToolError, match="max_uses_exceeded"):
        web_search("x", client=FakeClient(only_error))


def test_missing_key_is_explained(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: None)
    with pytest.raises(ToolError, match="ANTHROPIC_API_KEY"):
        web_search("x")


def test_registry_switch(env):
    on = build_default_registry(db_path=env["db"], rates_path=env["rates"], search_client=FakeClient(fake_response()))
    off = build_default_registry(db_path=env["db"], rates_path=env["rates"], enable_web_search=False)
    assert "web_search" in {s["name"] for s in on.schemas()}
    assert "web_search" not in {s["name"] for s in off.schemas()}


def test_visa_question_searches_only_official_sites():
    client = FakeClient(fake_response())
    res = web_search("Germany student visa documents", client=client)
    tool = client.calls[-1]["tools"][0]
    assert "baku.diplo.de" in tool["allowed_domains"] and "gov.uk" in tool["allowed_domains"]
    assert not any(d == "diplo.de" for d in tool["allowed_domains"])   # would allow other embassies (Kigali)
    assert res["official_sites_only"] is True


def test_normal_question_is_not_restricted():
    client = FakeClient(fake_response())
    res = web_search("TU Munich data science master deadline", client=client)
    assert "allowed_domains" not in client.calls[-1]["tools"][0]
    assert res["official_sites_only"] is False
