# Contributing to Klarbuchhaltung

The app interface is German. Write new repository documentation, issues, code comments and
commit messages in English. [AGENTS.md](AGENTS.md) defines the repository workflow.

Contribute to [itskeKs/klarbuchhaltung](https://github.com/itskeKs/klarbuchhaltung) through
its own issue tracker and pull requests. Report vulnerabilities privately using the
[security policy](SECURITY.md).

## Development environment

Use Python 3.13, Git 2.31 or later, Bash and Make. From the checkout root on macOS or Linux:

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -r hosted/requirements.txt pytest PyYAML
make hooks
make test
```

Install Chrome or Chromium for the hosted browser tests, which run headless at desktop
and mobile widths.
The Makefile uses `.venv/bin/python` when present and falls back to `python3`. To point it
at another environment, use `make test PYTHON=/path/to/venv/bin/python`.

Tests use disposable SQLite files with sample data. Hosted fixtures use a local gateway,
two isolated tenant processes and a stub banking client. Start a local demo with `BB_HOME`
pointing to a fresh temporary directory. Source execution without it can use the checkout
as the data root. See the [README](README.md) for the hosted deployment and local tool entry points.
Keep personal data, credentials and bank statements out of the repository.

## Checks

| Command | What it runs |
| --- | --- |
| `make lint` | Python compilation and Bash syntax checks. |
| `make test` | Agent rule contracts and then `python -m pytest`. The suite takes about 23 seconds on the onboarding machine. |
| `make test-agent-rules` | Paired rule parity, the `CLAUDE.md` symlink and supported Codex hook payloads. |
| `make docs-check` | Local links and images in tracked and new Markdown. It skips ignored files and `docs/archive/`. |
| `make hooks` | Enables the repository pre-commit hook, which runs lint and docs checks on the staged tree. |

Use `.venv/bin/python -m pytest tests/test_hosted.py` for the focused hosted suite.
The [Kit workflow](.github/workflows/tests-on-pr.yaml) runs `make lint`, `make test-agent-rules`
and `make docs-check` on Linux.
The [application workflow](.github/workflows/test.yml) runs the full application suite and
the disposable Compose deployment rehearsal on Linux.

## Agent host setup

`AGENTS.md` carries project-wide rules and `CLAUDE.md` is a symlink to it.
Claude Code reads `.claude/rules/*.md` and Cursor reads their `.cursor/rules/*.mdc`
counterparts. Keep descriptions, scopes and bodies equivalent. A Claude rule with `paths`
uses matching Cursor `globs` and `alwaysApply: false`. A Claude rule without `paths`
uses Cursor `alwaysApply: true`. Use quoted block lists for paths and globs. The Kit
adapter accepts its documented block-list format.

In Codex run **`/hooks` once per clone** to review and approve the two project handlers.
Review them again when either hook file changes. The adapter requires Python 3. It attaches
always-on Cursor rules at session start and attaches matching scoped rules when a supported
`apply_patch`, `Edit` or `Write` payload names a path. An opaque shell write can provide no
path context. The adapter fails open and the rules in [AGENTS.md](AGENTS.md) apply regardless
of hook approval. The Git hook enabled by `make hooks` is separate.

## Making a change

1. Start with an issue in the [fork tracker](https://github.com/itskeKs/klarbuchhaltung/issues).
   Use the [task template](.github/ISSUE_TEMPLATE/task.md) to describe the problem, the
   proposed change, the user check, acceptance criteria and exclusions. For a defect,
   verify the cause against current `main`. Read the owner's product decisions in
   issue comments headed “Owner decision”.
2. Use one branch and one PR per issue. Branch from `main` with a name such as
   `fix/bank-import-dedup`. If you lack write access, fork `itskeKs/klarbuchhaltung`,
   push the branch to your fork and open the PR against `itskeKs/klarbuchhaltung:main`.
   Never push directly to `main`.
3. For a behavior change, write the failing scenario and unit tests for edge and error
   cases using the [pytest conventions](features/README.md). See them fail before making
   the smallest change that passes them. Run the relevant tests during implementation.
4. Update the documentation that owns the changed behavior in the same PR. Update
   [feature status](docs/feature-status.md) when a status changes and
   [DESIGN.md](DESIGN.md) for a visible design or copy change.
5. Run `make lint` before each push, `make docs-check` for documentation and the full
   `make test` before merge. For a visible change, write the [user check](docs/acceptance/README.md)
   before implementation. Have an independent reviewer walk it in a real browser with
   synthetic data. Use the owner for steps requiring owner access.

## Commits and pull requests

Use `type(scope): lowercase imperative summary` for commit subjects. Explain the cause,
change and tests in the body. End with `Closes #N` only when every acceptance box is
satisfied. For partial work, use `Refs #N` and describe what remains.

Keep commits, PR descriptions, issues, comments and documentation free of AI attribution.
Omit `Co-Authored-By` trailers for assistants, “Generated with …” lines and credits to
assistants or agents.

Use the [PR template](.github/PULL_REQUEST_TEMPLATE.md). Describe the purpose, name the
scenarios and tests, state how they failed before the fix and report the checks. Explain
when a test does not apply. For visible changes, include before and after screenshots at
desktop width and 360 px. Record the outcome of each user check on the PR. Report findings
outside the issue's scope through the [existing issue workflow](AGENTS.md#work-comes-from-issues)
and link the record from the PR.

## Review and merge

With the owner's authorization for publication, the primary issue or maintainer session
may publish its branch and merge the PR after independent review and green CI. Hold the
[merge lock](AGENTS.md#context-economy) while updating the branch, verifying the result
and merging. Confirm that the PR head is the reviewed commit and that both CI workflows
passed on that SHA. If the head changes, review the changes and verify the checks on the
new head before merging.

Record the full reviewed SHA, the checks run on it and their results, the user check
outcome and links to any follow-up findings in the merge comment.

## Production approval

After a merge, the hosted deployment workflow checks both push workflows on `main`.
The repository owner must trigger the upstream workflow and the deployment run, including retries.
It deploys automatically when every merge since a verified deployment is a same-repository
pull request opened by the fork maintainer, `itskeKs`. Otherwise the maintainer must approve
the run through `production-approval` in GitHub Actions. Review changes to deployment
workflows and scripts before merging because they control access to production credentials.
Other releases, production access and provider activity require separate authorization.
See the [hosted deployment guide](hosted/README.md#deploy-merges-to-buhafoguapp).

Find the architecture, feature catalog and operations references in the
[documentation map](docs/README.md).
