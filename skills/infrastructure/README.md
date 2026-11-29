# Infrastructure skills

Infrastructure, CI/CD, server operations, deployment, and self-hosting skills.

| Skill                                                           | Triggers                                                            |
| --------------------------------------------------------------- | ------------------------------------------------------------------- |
| [gitea-actions](./gitea-actions/SKILL.md)                       | Gitea Actions, act_runner, CI workflows, runner labels, tokens      |
| [gitea-tea](./gitea-tea/SKILL.md)                               | tea CLI, Gitea PRs, issues, releases, repo operations               |
| [multi-stage-dockerfile](./multi-stage-dockerfile/SKILL.md)     | Dockerfile, multi-stage builds, image size, container hardening     |
| [ansible-automation](./ansible-automation/SKILL.md)             | Ansible playbooks, inventories, roles, vault, idempotent automation |
| [manage-infrastructure-as-code](./manage-infrastructure-as-code/SKILL.md) | IaC, GitOps/GitOps-near, plans, state, policy checks, drift |
| [secure-linux-web-hosting](./secure-linux-web-hosting/SKILL.md) | VPS hardening, reverse proxy, SSH, firewall, TLS, self-hosting      |

## Install as a plugin

In Claude Code:

```text
/plugin marketplace add ldaume/agentic-engineering-harness
/plugin install aeh-infrastructure@agentic-engineering-harness
```

In Codex:

```bash
codex plugin marketplace add ldaume/agentic-engineering-harness
codex plugin add aeh-infrastructure@agentic-engineering-harness
```

pi installs every family at once; see [Install](../../README.md#install).

