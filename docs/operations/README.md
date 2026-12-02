# Operations

| Task | Reference |
| --- | --- |
| Deploy and sign in to the web app | [Project README](../../README.md#deploy-and-sign-in) introduces the hosted setup. |
| Run local tools or find existing ledger data | [Local tools and legacy data](../../README.md#local-tools-and-legacy-data). |
| Exercise a local scenario | [Contributing](../../CONTRIBUTING.md) covers test setup. [Acceptance](../acceptance/README.md) covers isolated hosted fixtures and representative user checks. |
| Configure the authorized hosted deployment | [Hosted guide](../../hosted/README.md) covers provisioning, reverse proxy settings, bank consent, backup and restore. |
| Report a vulnerability privately | [Security policy](../../SECURITY.md). |

Keep the full tenant volume with its corresponding backup. Protect secrets and backups
separately from engineering artifacts. Restore into the matching tenant only.
A contribution, branch check or acceptance run uses temporary roots and synthetic data.
Deployments, host access, production data changes and provider setup require separate
authorization.
