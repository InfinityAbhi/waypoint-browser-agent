import json

import httpx

from waypoint.fixtures import goals
from waypoint.models import Element, Observation
from waypoint.planner import ModelPlanner


async def test_model_only_receives_current_element_ids(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://model.example/v1")
    monkeypatch.setenv("LLM_MODEL", "test")
    observed = Observation(
        url="https://example.com/catalog",
        title="Catalog",
        text="Atlas",
        elements=[Element(id=7, kind="link", label="Atlas", url="https://example.com/atlas")],
    )

    def handle(request):
        body = json.loads(request.content)
        schema = body["response_format"]["json_schema"]["schema"]
        assert schema["properties"]["element_id"]["anyOf"][0]["enum"] == [7]
        return httpx.Response(
            200, json={"choices": [{"message": {"content": '{"kind":"click","element_id":7}'}}]}
        )

    original = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: original(transport=httpx.MockTransport(handle), **kwargs),
    )
    action = await ModelPlanner().decide(goals("https://example.com")[3], observed, [])
    assert action.element_id == 7
