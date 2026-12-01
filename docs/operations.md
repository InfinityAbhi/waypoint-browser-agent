# Browser runtime boundaries

Run in a disposable non-root container or VM with an egress proxy/firewall. Application
origin and IP checks are not a hardened network sandbox. DNS resolution checks and the
browser connection are separate operations, leaving DNS-rebinding/time-of-check races.
Browser-internal protocols and browser-engine vulnerabilities also require infrastructure
controls. The container definition is supplied but was not built locally; Docker was absent.

Allow only the origins needed for a task. The policy applies to subresources,
not just model-selected navigations. Every intercepted request uses `route.fetch(max_redirects=0)`.
A redirect response is aborted rather than passed to Chromium, because route callbacks
are not a reliable guard for every hop of a redirect chain. All HTTP redirects, including
same-origin redirects, are currently disabled. Use canonical URLs. Only GET/HEAD requests are allowed. Note that a poorly
designed site can mutate server state on GET; use trusted read-only sites. Page JavaScript
still runs, even though the agent never evaluates model-written code. WebSockets and
service workers are blocked. No authenticated browser profile is reused.

Public CLI runs cannot enable private-network access. The temporary local fixture enables
loopback explicitly, while retaining exact-origin checks. Never point the demo exception
at internal services. Add separate approvals and scoped credentials before introducing
side-effecting browser capabilities.

The run is bounded by steps, an interaction deadline, repeated page-state detection and
an error budget. Browser startup and artifact cleanup are outside the interaction timeout.
Playwright sets navigation and action timeouts. The runner closes contexts and the browser
on success, expected failure or cancellation.

`artifacts/` may contain page screenshots, full Playwright snapshots, URLs, query strings
and page content. It is ignored by Git. Keep traces private on authenticated sites and
apply retention limits. Committed reports and screenshots use public documentation or
authored local fixture pages only. Never put credentials into a goal URL or form query.

The visible-text verifier is deliberately simple and deterministic. Use an independent
task evaluator appropriate to your domain before relying on completion for important work.
