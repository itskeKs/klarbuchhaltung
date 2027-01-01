---
name: Task
about: A change to build — the issue is the spec, one PR closes it
labels: task
---

## What

<!-- The problem or the capability, in plain words. What does a user see or need? -->

## Why it happens

<!-- For defects and gaps, begin with `Reproduced: <action> → <result>` or
`Not reproduced: <reason>`. Explain the cause with file references checked against current
main (`path/to/file:120`). Mark unconfirmed causes as assumptions. Omit for new capabilities. -->

## Proposed change

<!-- The smallest change that solves it. Name the files. For a new capability, start with
the mechanism it reuses, the routes, commands or screens it touches and what already works.
Check references (`path/to/file:120`) against current main. -->

## User check

<!-- What a user does and then sees, in their words, with concrete values worked out from the
domain (law, standard, a calculation by hand), never from the implementation. Who checks: agent,
or owner where an agent cannot go (real device, real mail, real payment). Leave out when no user
notices the change. See docs/acceptance/README.md. -->

Checked by: agent

## Acceptance

<!-- Checkboxes. A PR may say "Closes #N" only when every box is done; otherwise "Refs #N" plus
what remains. Delete lines that do not apply. -->

- [ ] Observable happy path in the existing pytest suite, red before the change and green after
- [ ] Edge and error cases as unit tests in the area's existing test file, each red without the fix
- [ ] The project's hard invariants hold for every new route or entry point (see `DESIGN.md` / `AGENTS.md`)
- [ ] Docs updated in the same PR: the page that owns the area, `docs/feature-status.md` if a status changed
- [ ] Screenshot in the PR for a visible UI change
- [ ] User check passed on the PR's state: the acceptance comment for `agent`, the owner's answer for `owner`
- [ ] A changed core journey is updated in `docs/acceptance/journeys.md` and its pytest coverage
- [ ] A fix for an acceptance finding first fails in an observable pytest scenario
- [ ] `make test`, `make lint` and `make docs-check` green

## Out of scope

<!-- What this issue deliberately does not do, and where it belongs instead (issue link).
Name every excluded location and explain why. Avoid blanket exclusions such as "elsewhere". -->
