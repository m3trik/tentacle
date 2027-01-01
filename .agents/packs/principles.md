# Principles

Every repo in this ecosystem follows these, whatever its language. One line each; the rationale is CODE_STANDARD (`§N`: `m3trik/docs/design/CODE_STANDARD.md` in the workspace, else https://github.com/m3trik/m3trik/blob/main/docs/design/CODE_STANDARD.md). A language pack spells them for that language; a repo's own AGENTS.md adds its shapes.

## Shape
- **One shape at every scale** (§0): a unit has one charter, a surface others touch, a host-free model under host adapters, parts in a declared order, seams, contracts and proof.
- **Libraries hold the logic, products the UI** (§14): a panel calls a library's API, never a host.
- **Contracts are declared once, as data**, in the lowest unit every reader reaches; other languages get generated types, and every restatement is checked.
- **A scene's data lives in its scene** (§14): what one scene is made with (the source it reads, the choices and edits made for it) is kept in that scene's own store (a DCC scene's data node, the engine asset that builds it), never in a file beside its source; a preset holds only what serves many scenes, chosen by name.
- **Depend only downward, in knowledge too** (§0): a unit imports, names, reads, branches on and tests against only what sits below it and the contracts declared there; data beyond the contract is a declared, optional extension it may handle or ignore, and it works fully without it. A rank is a role: what composes ranks above what it composes, and a lower part reaches an upper one only through a registry the composition root fills.
- **Public APIs are contracts** (§5): a removed or renamed public name gets a moved-names row naming its new home (a deprecation alias with a real `remove_in` only where callers need a window), a CHANGELOG line and a minor bump. Saved data (scenes, presets, manifests, serialized fields) is always published.

## Design
- **Composable primitives** over one-offs: public APIs take plain values (str, dict, callable) and hide factories.
- **Solve the general problem; the case is its configuration** (§14): before designing a tool, reduce the need to its basics and build the generic tool that answers those, the case that prompted it arriving as data (a template, a registered part, a settings file), never in its name or its shape. One real case proves it, and its needs bound it (YAGNI).
- **SOLID via composition**: extend through hooks, registries and strategy callables, never by editing stable paths or growing conditional trees; pass collaborators in. A large object is a facade over small collaborators; mixins only for capabilities several classes share.
- **Host behavior is injected**: a small adapter interface beside the model with a `Pure*` default, never a per-host subclass.
- **YAGNI**: no speculative features. **Unify over duplicate**: a drift-guarded vendored copy is the one sanctioned duplicate (§6).
- **Adopt before building** (§15): before writing a helper, a fixture or a tool, look for what already does the job: our own APIs, C# included, through `api.search` with the need in two or three wordings (MCP `api_search`; `python -m pythontk ops run api.search "query=<need>" 'also=["<other words>"]'`), then the host's built-ins, an open standard, a maintained library. Extend or use it when it fits our needs, licenses and dependency rules, else build and say why.
- **Tools behave as their users already expect** (§15): the host's conventions, progress and cancel, undo, preview, fixable errors, open formats that pass their reference validators. Deviate only with a stated reason.
- **A bridge reaches a person's session only by their hand** (§15): it acts on an app session they opened only when they invoke it, through a connection they enabled there (a plugin or package they installed), visible and switchable off in the app, its edits in the app's own undo.
- **Export is plug-and-play; previews overlay, never replace** (§13).

## Work
- **Session safety (hard rule)**: the tooling (agents, tests, MCP sessions, CI, any unattended run) never connects to, tests against or overwrites an application session a person opened (Maya, Blender, Unity, Painter...), a bridge's connection included. Launch a new instance first; later runs, tests included, may reuse an instance the tooling launched and still owns while no other run is using it, after reloading changed code; run headless wherever possible.
- **Issue-driven TDD** (§9): reproduce the bug, write the failing test (red first), fix, verify; the test stays. After a change, run the affected tests and report the real result.
- **Findings: fix now** (§14). The codebase is improved wherever work touches it: an obvious fix or improvement (a duplicate to merge, an API to extend, dead weight to drop) is made in the turn that found it. A less than obvious one is checked against the code and its recorded decisions first, and put to the maintainer where it is still a judgment. A genuine deferral is logged in the backlog, never left in chat. Fix every sibling copy of a repeated shape, or log each.
- **Evidence reopens a decision** (§14): once a design is built and tested, each decision behind it is held against what was measured; one a simpler or more general design would serve is replaced, and the verdict is written where the decision is.
- **Instructions stay small and stable**: actionable rules only; no work history, dates or counts (churn defeats prompt caching).
- **English only**, American spelling, test data included. **Public-repo hygiene** (§11): no client names or paths.
