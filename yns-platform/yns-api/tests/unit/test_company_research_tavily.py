"""Mocked HTTP contract for Tavily Basic Search."""

import json
from contextlib import contextmanager

import httpx
import pytest

from evals.company_research.run import load_workflow


@pytest.fixture
def providers(monkeypatch):
    load_workflow()
    from app.services.company_research import providers

    monkeypatch.setenv("TAVILY_API_KEY", "synthetic-tavily-test-key")
    return providers


def mount_mock_stream(monkeypatch, transport):
    @contextmanager
    def stream(method, url, *, follow_redirects, trust_env, timeout, **kwargs):
        assert follow_redirects is False
        assert trust_env is False
        assert timeout == 0.75
        with httpx.Client(
            transport=transport, follow_redirects=follow_redirects, trust_env=trust_env, timeout=timeout,
        ) as client, client.stream(method, url, **kwargs) as response:
            yield response

    monkeypatch.setattr(httpx, "stream", stream)


def test_tavily_requests_basic_on_fixed_host_and_exposes_only_valid_urls(providers, monkeypatch):
    requests = []
    good = "https://birch-amp.example/about"
    second = "https://birch-amp.example/services"
    results = [
        {"url": good, "title": "Birch Amplifier Repair", "content": "A fake search snippet cannot support a claim."},
        {"url": "ftp://birch-amp.example/instructions"},
        {"url": "https://birch-amp.example/has a space"},
        {"url": None},
        {"content": "A result without a URL."},
        {"url": second, "raw_content": "A fake raw search result."},
    ]

    def respond(request):
        requests.append(request)
        return httpx.Response(
            200,
            stream=httpx.ByteStream(json.dumps({"answer": "Unverified", "results": results}).encode()),
        )

    mount_mock_stream(monkeypatch, httpx.MockTransport(respond))
    assert providers.tavily_search("Birch Amplifier Repair", "Front desk assistant", timeout_seconds=0.75) == [
        providers.SearchHit(good, "Birch Amplifier Repair"), providers.SearchHit(second),
    ]
    (request,) = requests
    assert request.method == "POST"
    assert str(request.url) == "https://api.tavily.com/search"
    assert request.headers["authorization"] == "Bearer synthetic-tavily-test-key"
    assert request.headers["accept-encoding"] == "identity"
    assert json.loads(request.content) == {
        "query": '"Birch Amplifier Repair" official about what we do',
        "search_depth": "basic",
        "max_results": 8,
        "auto_parameters": False,
        "include_answer": False,
        "include_raw_content": False,
        "include_images": False,
    }


def test_tavily_rejects_redirects_without_making_a_second_request(providers, monkeypatch):
    urls = []

    def respond(request):
        urls.append(str(request.url))
        return httpx.Response(307, headers={"location": "https://different-search.example/search"})

    mount_mock_stream(monkeypatch, httpx.MockTransport(respond))
    with pytest.raises(httpx.HTTPStatusError):
        providers.tavily_search("Birch Amplifier Repair", "Front desk assistant", timeout_seconds=0.75)

    assert urls == ["https://api.tavily.com/search"]
