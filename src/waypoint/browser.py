import asyncio
import hashlib
import json
import time
from contextlib import suppress
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx
from playwright.async_api import Error as BrowserError
from playwright.async_api import async_playwright

from waypoint.models import Action, Element, Goal, Observation, RunResult
from waypoint.planner import Planner
from waypoint.policy import NetworkPolicy, PolicyViolation

SNAPSHOT = """() => {
  const visible = e => !!(e.getClientRects().length) && getComputedStyle(e).visibility !== 'hidden';
  const root = document.querySelector('main,[role="main"]') || document.body;
  const links = [...root.querySelectorAll('a[href]')].filter(visible).slice(0,100)
    .map(e => ({kind:'link',label:(e.innerText || e.getAttribute('aria-label') || '').slice(0,200),url:e.href}));
  const searches = [...document.querySelectorAll('form')].filter(f => f.method.toLowerCase()==='get')
    .flatMap(f => [...f.querySelectorAll('input[type=search], input[type=text]')].filter(visible)
      .filter(e => e.name).map(e => ({kind:'search',label:e.getAttribute('aria-label') || e.placeholder || e.name,
        url:f.action,field:e.name}))).slice(0,10);
  return {url:location.href,title:document.title,text:root.innerText.slice(0,16000),
    elements:[...links,...searches].map((e,id)=>({...e,id}))};
}"""


async def observe(page, policy: NetworkPolicy) -> Observation:
    data = await page.evaluate(SNAPSHOT)
    safe = []
    for item in data["elements"]:
        try:
            policy.check(item["url"], resolve=False)
            safe.append(Element.model_validate(item))
        except (PolicyViolation, ValueError):
            continue
    data["elements"] = safe
    return Observation.model_validate(data)


def verify(goal: Goal, observation: Observation) -> list[str]:
    if urlsplit(observation.url).path != goal.success_path:
        return []
    text = observation.text.casefold()
    return goal.required_text if all(term.casefold() in text for term in goal.required_text) else []


def action_url(action: Action, observation: Observation) -> str:
    element = next(
        (element for element in observation.elements if element.id == action.element_id), None
    )
    if element is None:
        raise ValueError("Action references an element absent from the latest observation")
    expected = "link" if action.kind == "click" else "search"
    if element.kind != expected:
        raise ValueError("Action kind does not match the observed element")
    if action.kind == "click":
        return element.url
    parsed = urlsplit(element.url)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query[element.field] = action.value
    return urlunsplit(parsed._replace(query=urlencode(query)))


async def run(
    goal: Goal,
    planner: Planner,
    output: Path,
    *,
    allow_loopback: bool = False,
    headless: bool = True,
) -> RunResult:
    policy = NetworkPolicy(goal.allowed_origins, allow_loopback=allow_loopback)
    policy.check(goal.start_url)
    output.mkdir(parents=True, exist_ok=True)
    trace: list[dict] = []
    blocked_requests: list[dict] = []
    status, reason, final_url, evidence = (
        "budget_exhausted",
        "Step budget exhausted",
        goal.start_url,
        [],
    )
    navigation_errors = 0
    seen: dict[str, int] = {}
    started = time.monotonic()
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=headless)
        context = await browser.new_context(service_workers="block", accept_downloads=False)
        context.set_default_timeout(5000)
        context.set_default_navigation_timeout(10000)

        async def intercept(route):
            try:
                await asyncio.to_thread(policy.check, route.request.url, route.request.method)
                # continue_ may follow a redirect without another route callback.
                # Fetch one response only and never expose a redirect to Chromium.
                response = await route.fetch(max_redirects=0, timeout=5000)
                if 300 <= response.status < 400 and response.headers.get("location"):
                    raise PolicyViolation("HTTP redirects are disabled")
                await route.fulfill(response=response)
            except (PolicyViolation, OSError, BrowserError) as error:
                blocked_requests.append(
                    {
                        "url": route.request.url,
                        "reason": "redirect"
                        if isinstance(error, PolicyViolation) and "redirect" in str(error)
                        else "network_policy",
                        "navigation": route.request.is_navigation_request(),
                    }
                )
                with suppress(BrowserError):
                    await route.abort("blockedbyclient")

        await context.route("**/*", intercept)
        await context.route_web_socket("**/*", lambda socket: socket.close())
        page = await context.new_page()
        await context.tracing.start(screenshots=True, snapshots=True, sources=False)
        try:
            async with asyncio.timeout(goal.deadline_seconds):
                await page.goto(goal.start_url, wait_until="domcontentloaded")
                for step in range(goal.max_steps + 1):
                    await asyncio.to_thread(policy.check, page.url)
                    observation = await observe(page, policy)
                    final_url = observation.url
                    evidence = verify(goal, observation)
                    if evidence:
                        status, reason = "succeeded", "URL and required visible evidence verified"
                        break
                    if step == goal.max_steps:
                        break
                    signature = hashlib.sha256(
                        (observation.url + observation.text).encode()
                    ).hexdigest()
                    seen[signature] = seen.get(signature, 0) + 1
                    if seen[signature] > 2:
                        status, reason = "failed", "Repeated page state detected"
                        break
                    try:
                        action = await planner.decide(goal, observation, trace)
                        record = {
                            "step": step + 1,
                            "url": observation.url,
                            "title": observation.title,
                            "elapsed_seconds": time.monotonic() - started,
                            "action": action.model_dump(),
                        }
                        trace.append(record)
                        if action.kind in {"finish", "fail"}:
                            status, reason = (
                                "failed",
                                "Planner stopped without verified goal evidence",
                            )
                            break
                        destination = action_url(action, observation)
                        await asyncio.to_thread(policy.check, destination)
                        # Resolve the observed link/form to a bounded GET navigation. This avoids
                        # executing arbitrary onclick handlers or submitting POST forms.
                        await page.goto(destination, wait_until="domcontentloaded")
                        record["outcome"] = "navigated"
                    except PolicyViolation:
                        status, reason = "blocked", "Action violated the network policy"
                        break
                    except (
                        ValueError,
                        KeyError,
                        IndexError,
                        BrowserError,
                        httpx.HTTPError,
                    ) as error:
                        navigation_errors += 1
                        trace.append(
                            {"step": step + 1, "url": page.url, "error": type(error).__name__}
                        )
                        if any(request["navigation"] for request in blocked_requests):
                            status, reason = (
                                "blocked",
                                "Navigation blocked before network continuation",
                            )
                            break
                        if navigation_errors >= 3:
                            status, reason = "failed", "Action error budget exhausted"
                            break
                await page.screenshot(path=str(output / "final.png"), full_page=False)
        except TimeoutError:
            status, reason = "budget_exhausted", "Wall-clock deadline exhausted"
        except PolicyViolation:
            status, reason = "blocked", "Navigation violated the network policy"
        except BrowserError:
            if any(request["navigation"] for request in blocked_requests):
                status, reason = "blocked", "Navigation blocked before network continuation"
            else:
                status, reason = "failed", "Browser navigation failed"
        finally:
            final_url = page.url
            await context.tracing.stop(path=str(output / "browser-trace.zip"))
            await context.close()
            await browser.close()
    result = RunResult(
        status=status,
        reason=reason,
        steps=len({row["step"] for row in trace}),
        final_url=final_url,
        evidence=evidence,
        trace=trace,
        blocked_requests=blocked_requests,
    )
    (output / "result.json").write_text(result.model_dump_json(indent=2) + "\n")
    (output / "run.json").write_text(
        json.dumps({"goal": goal.model_dump(), "planner": planner.name}, indent=2) + "\n"
    )
    return result
