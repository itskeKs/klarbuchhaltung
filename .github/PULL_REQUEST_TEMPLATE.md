<!-- Commit subjects: type(scope): lowercase imperative summary. Body: cause → change → tests.
See CONTRIBUTING.md, "Commits and pull requests". Omit AI attribution throughout. -->

## What this change is for

<!-- One or two sentences. `Closes #N` only when every acceptance box of the issue is done, otherwise
`Refs #N` plus what remains. -->

Refs #

## Scenarios and tests

<!-- Name the pytest scenarios added or changed. State how they failed before the fix.
Explain when no test applies. -->

## Fixed in passing

<!-- For each small defect allowed by AGENTS.md under "Work comes from issues", give the file,
the defect and the test that proves the fix on one line. Delete this section when empty. -->

## User check

<!-- Copy the issue's user check. The acceptance run on this state reports here as a comment
(passed / not passed per point, findings); for `owner` checks the owner answers here. Delete when
the issue has no user check. -->

## Checks

<!-- Report the results for this PR head. Update them when the head changes. -->

- [ ] `make lint` green
- [ ] `make test` green (rule contracts and the whole pytest suite using disposable SQLite files)
- [ ] `make docs-check` green
- [ ] Docs updated in the same PR (owning page, `docs/feature-status.md` if a status changed)
- [ ] Screenshots section filled in if the UI changed; `DESIGN.md` updated if look or copy changed

## Screenshots

<!-- Mandatory for a visible UI change, otherwise delete this section. Before and after, desktop
and narrow (360 px), taken from a local instance with representative test data — never from a production instance. -->

| | Desktop | Narrow (360 px) |
| --- | --- | --- |
| Before | | |
| After | | |

## Notes for the reviewer

<!-- Only facts the diff does not show: stack and merge order, migration number, where the evidence is.
Link any out-of-scope findings recorded in the tracker. No risks, no rationale, no "look here first":
the reviewer reads the diff without them. Delete if empty. -->
