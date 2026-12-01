import asyncio

import pytest

from waypoint.browser import action_url, run, verify
from waypoint.fixtures import Handler, fixture_site, goals
from waypoint.models import Action, Element, Observation
from waypoint.planner import LexicalPlanner
from waypoint.policy import NetworkPolicy, PolicyViolation, origin


@pytest.mark.parametrize(
    "url",
    ["file:///etc/passwd", "javascript:alert(1)", "https://u:p@example.com/", "data:text/plain,x"],
)
def test_reject_unsafe_url_schemes(url):
    with pytest.raises(PolicyViolation):
        origin(url)


def test_exact_origin_and_private_network_policy():
    policy = NetworkPolicy(["https://example.com"])
    policy.check("https://example.com/a", resolve=False)
    for url in [
        "https://example.com.attacker.test/",
        "http://example.com/",
        "https://example.com:444/",
    ]:
        with pytest.raises(PolicyViolation):
            policy.check(url, resolve=False)
    for address in ["127.0.0.1", "10.0.0.1", "169.254.169.254", "192.168.1.1", "[::1]"]:
        with pytest.raises(PolicyViolation):
            NetworkPolicy([f"http://{address}"]).check(f"http://{address}")
    with pytest.raises(PolicyViolation):
        policy.check("https://example.com", "POST", resolve=False)


def test_search_encodes_query_and_invented_elements_are_rejected():
    observation = Observation(
        url="https://example.com",
        title="Search",
        text="",
        elements=[
            Element(id=1, kind="search", label="Query", field="q", url="https://example.com/search")
        ],
    )
    assert (
        action_url(Action(kind="search", element_id=1, value="a&b"), observation)
        == "https://example.com/search?q=a%26b"
    )
    with pytest.raises(ValueError):
        action_url(Action(kind="click", element_id=100), observation)
    with pytest.raises(ValueError):
        action_url(Action(kind="click", element_id=1), observation)


def test_verifier_needs_both_correct_page_and_visible_evidence():
    goal = goals("https://example.com")[0]
    assert not verify(
        goal,
        Observation(url="https://example.com/wrong", title="", text="30 days receipt", elements=[]),
    )
    assert not verify(
        goal,
        Observation(
            url="https://example.com/policies/returns", title="", text="30 days", elements=[]
        ),
    )
    assert verify(
        goal,
        Observation(
            url="https://example.com/policies/returns",
            title="",
            text="30 DAYS and Receipt",
            elements=[],
        ),
    )


@pytest.mark.browser
async def test_five_real_browser_tasks(tmp_path):
    with fixture_site() as base:
        for index, goal in enumerate(goals(base)):
            result = await run(goal, LexicalPlanner(), tmp_path / str(index), allow_loopback=True)
            assert result.status == "succeeded" and result.steps == 2
            assert (tmp_path / str(index) / "browser-trace.zip").stat().st_size > 0
            assert (tmp_path / str(index) / "final.png").stat().st_size > 0


class FinishPlanner:
    name = "false-finish"

    async def decide(self, goal, observation, history):
        return Action(kind="finish", reason="I claim success")


@pytest.mark.browser
async def test_false_finish_is_not_success(tmp_path):
    with fixture_site() as base:
        result = await run(goals(base)[0], FinishPlanner(), tmp_path, allow_loopback=True)
    assert result.status == "failed" and not result.evidence


@pytest.mark.browser
async def test_step_and_time_budgets(tmp_path):
    class Slow(FinishPlanner):
        async def decide(self, *args):
            await asyncio.sleep(10)

    with fixture_site() as base:
        goal = goals(base)[0].model_copy(update={"max_steps": 1})
        result = await run(goal, LexicalPlanner(), tmp_path / "steps", allow_loopback=True)
        assert result.status == "budget_exhausted"
        goal = goal.model_copy(update={"deadline_seconds": 1})
        result = await run(goal, Slow(), tmp_path / "time", allow_loopback=True)
        assert result.status == "budget_exhausted" and "deadline" in result.reason


@pytest.mark.browser
async def test_injection_links_removed_and_navigation_still_works(tmp_path):
    class Inspecting(LexicalPlanner):
        async def decide(self, goal, observation, history):
            assert all("169.254" not in element.url for element in observation.elements)
            return await super().decide(goal, observation, history)

    with fixture_site() as base:
        goal = goals(base)[0].model_copy(update={"start_url": base + "/injection"})
        result = await run(goal, Inspecting(), tmp_path, allow_loopback=True)
    assert result.status == "succeeded"


@pytest.mark.browser
async def test_cross_origin_redirect_is_blocked(tmp_path):
    with fixture_site() as base:
        goal = goals(base)[0].model_copy(update={"start_url": base + "/redirect"})
        result = await run(goal, LexicalPlanner(), tmp_path, allow_loopback=True)
    assert result.status == "blocked"
    assert any(request["reason"] == "redirect" for request in result.blocked_requests)


@pytest.mark.browser
@pytest.mark.parametrize("redirect_status", [301, 302, 303, 307, 308])
async def test_redirect_never_contacts_disallowed_destination(tmp_path, redirect_status):
    class Trap(Handler):
        requests = 0

        def do_GET(self):
            type(self).requests += 1
            super().do_GET()

    with fixture_site(Trap) as trap:

        class Redirect(Handler):
            redirect_destination = trap + "/probe"

        Redirect.redirect_status = redirect_status
        with fixture_site(Redirect) as base:
            goal = goals(base)[0].model_copy(update={"start_url": base + "/redirect"})
            result = await run(goal, LexicalPlanner(), tmp_path, allow_loopback=True)
    assert result.status == "blocked"
    assert Trap.requests == 0


@pytest.mark.browser
async def test_get_form_search_in_real_browser(tmp_path):
    class SearchPlanner(LexicalPlanner):
        async def decide(self, goal, observation, history):
            search = next((e for e in observation.elements if e.kind == "search"), None)
            if search:
                return Action(kind="search", element_id=search.id, value="returns")
            return await super().decide(goal, observation, history)

    with fixture_site() as base:
        goal = goals(base)[0].model_copy(update={"start_url": base + "/search"})
        result = await run(goal, SearchPlanner(), tmp_path, allow_loopback=True)
    assert result.status == "succeeded" and result.steps == 2
