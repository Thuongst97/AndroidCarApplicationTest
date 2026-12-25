import httpx
import pytest
from helpers import FakeFigma, figma_frame, LAYERS

from ui_match.services import figma
from ui_match.store import spec_hash


def test_links():
    assert figma.parse_link("https://www.figma.com/design/AbC123/Climate?node-id=12-345&t=x") == ("AbC123", "12:345")
    assert figma.parse_link("https://www.figma.com/file/AbC123/Climate")[0] == "AbC123"
    for bad in ("", "https://evil.example/design/AbC123/x", "AbC 123"):
        with pytest.raises(figma.FigmaError):
            figma.parse_link(bad)


def test_token_only_goes_to_the_api_host():
    fake = FakeFigma()
    fake.client("figd_secret").images("FILE", ["1:1"], 1)
    for r in fake.requests:
        assert ("X-Figma-Token" in r.headers) == (r.url.host == "api.figma.com")
        assert "figd_secret" not in str(r.url)


@pytest.mark.parametrize("response, title", [
    (httpx.Response(403, json={"err": "Invalid token"}), "Sai token"),
    (httpx.Response(403, json={"err": "Token expired"}), "hết hạn"),
    (httpx.Response(403, json={"err": "Invalid scope(s): need file_content:read"}), "thiếu quyền"),
    (httpx.Response(404, json={"err": "Not found"}), "Không có quyền đọc file"),
    (httpx.Response(429, headers={"Retry-After": "86400"}), "hết lượt"),
    (httpx.Response(500), "500"),
])
def test_every_failure_says_what_to_do(response, title):
    fake = FakeFigma()
    fake.failure = response
    with pytest.raises(figma.FigmaError) as e:
        fake.client().frames("FILE")
    assert title in e.value.title


def test_short_rate_limit_is_waited_out():
    waits, answers = [], [httpx.Response(429, headers={"Retry-After": "3"}), httpx.Response(200, json={"document": {"children": []}})]
    client = figma.FigmaClient("t", transport=httpx.MockTransport(lambda r: answers.pop(0)), sleep=waits.append)
    assert client.frames("FILE") == [] and waits == [3]


def test_hidden_layers_and_repeated_names():
    frame = figma_frame([("row", (0, 0, 80, 40), None, "2:1"), ("row", (0, 50, 80, 40), None, "2:2"), ("gone", (0, 90, 10, 10), None, "2:3")])
    frame["children"][2]["visible"] = False
    assert [e["id"] for e in figma.to_spec(frame, "s", "F", "dp", None)["elements"]] == ["row_0", "row_1"]


def test_hash_ignores_the_time_of_the_sync():
    a, b = (figma.to_spec(figma_frame(LAYERS), "s", "F", "dp", None, at) for at in ("2026-01-01T00:00:00Z", "2026-02-01T00:00:00Z"))
    assert spec_hash(a) == spec_hash(b)
    assert spec_hash(a) != spec_hash(figma.to_spec(figma_frame(LAYERS[:2]), "s", "F", "dp", None))
