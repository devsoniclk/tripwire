"""Tests for tripwire.proxy."""

import pytest
from fastapi.testclient import TestClient
from tripwire.proxy import create_proxy_app
from tripwire.budget import Budget


def test_proxy_app_creation():
    app = create_proxy_app(upstream="https://api.openai.com", budget=Budget(max_usd=10))
    assert app is not None


def test_proxy_health():
    """Verify the app starts and responds to an unknown route with 404."""
    app = create_proxy_app(upstream="https://api.openai.com", budget=Budget(max_usd=10))
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 404  # No health endpoint, just checking app works


UPSTREAM = "https://upstream.test"
BODY = {"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}]}


def _completion(prompt_tokens, completion_tokens):
    return {
        "choices": [{"message": {"role": "assistant", "content": "ok"}}],
        "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens},
    }


def test_tripped_budget_blocks_before_reaching_upstream():
    import httpx
    import respx

    with respx.mock(base_url=UPSTREAM) as mock:
        route = mock.post("/v1/chat/completions").mock(
            return_value=httpx.Response(200, json=_completion(100_000, 100_000))
        )
        client = TestClient(create_proxy_app(upstream=UPSTREAM, budget=Budget(max_usd=0.01)))

        first = client.post("/v1/chat/completions", json=BODY)
        second = client.post("/v1/chat/completions", json=BODY)

    assert first.status_code == 429
    assert second.status_code == 429
    assert route.call_count == 1


def test_tripped_budget_blocks_streaming_requests():
    import httpx
    import respx
    from tripwire.budget import BudgetExceeded

    budget = Budget(max_calls=1)
    with pytest.raises(BudgetExceeded):
        budget.check(model="gpt-4o", input_tokens=1, output_tokens=1)

    with respx.mock(base_url=UPSTREAM, assert_all_called=False) as mock:
        route = mock.post("/v1/chat/completions").mock(return_value=httpx.Response(200, text="data: [DONE]\n"))
        client = TestClient(create_proxy_app(upstream=UPSTREAM, budget=budget))
        resp = client.post("/v1/chat/completions", json={**BODY, "stream": True})

    assert resp.status_code == 429
    assert route.call_count == 0


def test_compressed_upstream_response_reaches_client_intact():
    import gzip
    import json

    import httpx
    import respx

    payload = _completion(10, 10)
    with respx.mock(base_url=UPSTREAM) as mock:
        mock.post("/v1/chat/completions").mock(
            return_value=httpx.Response(
                200,
                content=gzip.compress(json.dumps(payload).encode()),
                headers={"content-encoding": "gzip", "content-type": "application/json"},
            )
        )
        client = TestClient(create_proxy_app(upstream=UPSTREAM, budget=Budget(max_usd=10)))
        resp = client.post("/v1/chat/completions", json=BODY)

    assert resp.status_code == 200
    assert resp.json() == payload
