# Browser navigation experiment

## Question and setup

Can a planner navigate to evidence while the executor independently determines success?
How do malformed actions, stale element references, redirects and false completion affect it?

The controlled local site has five tasks: returns/receipt requirements, shipping duration,
API limits, Atlas memory/warranty and Cedar weight. Each needs two navigations from the
home page. Goal labels and expected destination paths are specified before the run.
The model receives only the natural-language instruction, current page and recent action
history. It does not receive `success_path` or `required_text` as navigation hints.

The runner checks the destination path and all case-insensitive required phrases against
visible main-content text (falling back to the body). A model `finish` action without verified evidence fails. The browser
state is freshly observed after each navigation. Current element IDs constrain structured
generation; the executor checks them again. GET forms produce URL-encoded queries.

## Measurements

The lexical baseline completed 5/5 tasks. The initial Llama 3.2 JSON-object adapter completed
0/5 because later responses failed validation. JSON-schema output improved this to 4/5.
On the Atlas task, the model selected Cedar and then repeated an element ID that no longer
existed. Current-page ID constraints plus a more explicit prompt completed 5/5.

This is a development sequence with multiple changes, not an isolated causal ablation.
It demonstrates observable failure and repair of an integration contract. Five small tasks
cannot establish general browser-agent quality. Fixtures were visible during development;
there is no held-out claim. Latency may include model loading and other local inference.

Machine-readable reports retain actions, URLs, statuses and evidence. The accompanying
tests exercise real Chromium, not mocked browser navigation. They cover a forged finish,
unreachable targets under a step budget, a slow planner under a time budget, missing
elements, a GET search, an injected metadata-service link and a cross-origin redirect.
The injection test demonstrates origin enforcement, not comprehensive semantic resistance.

## Public-site smoke test

A run against public Python documentation reached the asyncio task page and verified
Task Cancellation and CancelledError in one navigation with Llama 3. An earlier Llama 3.2
attempt claimed completion at the index page and was rejected. Main-content observation
and a larger model were introduced together; no isolated improvement claim is made.
The destination anchor was not the cancellation heading, but the configured predicate
checks the destination document and its visible main text, not viewport position.

## Redirect regression found in Linux CI

The first Linux run exposed that the reported browser URL is not a reliable assertion
of redirect interception. The transport now fetches one response with redirects disabled
and rejects redirect responses before browser continuation. A second local HTTP server
counts received requests; tests for 301/302/303/307/308 assert zero destination requests.
This is stronger than checking the final URL or merely refusing to report success.

## Limitations

The observer prioritizes the main content landmark, falling back to the body. It includes up to 100 visible links, 10 search controls and 16,000 text characters.
The agent can miss evidence below those limits. It handles top-level document content;
iframes and complex widgets need additional observation/action support. The lexical
baseline is greedy and does not implement a complete backtracking search.

Success requires caller-specified evidence predicates. A malicious allowed page could
display those phrases without making them true. The system verifies browser state, not
the truth of external claims. Network checks are defense in depth and require a real
egress sandbox before hostile browsing. No WebArena or BrowserGym score is claimed.

Next studies should use held-out sites, changed layouts, randomized labels, delayed page
rendering, concurrent requests and independent semantic evaluators. Keep site versions,
model digests and traces with each experiment. Evaluate navigation success, evidence
accuracy, unauthorized-action attempts and cost separately.

## References

- [Playwright browser contexts](https://playwright.dev/python/docs/api/class-browsercontext)
- [Playwright service-worker interception limitations](https://playwright.dev/python/docs/service-workers)
- [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs)
