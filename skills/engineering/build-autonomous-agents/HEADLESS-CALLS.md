# Native Subagent or Headless Call

Load this when a parent agent must choose how to run delegated work: a native
subagent or a batch of non-interactive model calls.

## Decision rule

Choose by the shape of the work.

- **Native subagent** when the child must act in a repository (read, edit, run
  tests, iterate), may need a resume with its context, or must hand back a
  structured report.
- **Headless calls** when the work is many independent text-in, text-out
  judgments: the same judgment over many items, ranking or naming, picking
  between options, a blind judge with shuffled options and a key file.

Never give a headless call write access to a repository. Never start one in a
directory that holds secrets or instructions you did not choose.

| | Native subagent | Headless call |
|---|---|---|
| Strengths | Tools, repository access, resume with context, a report back, routed by the host | Prompts and outputs are files, parallel fan-out with plain shell jobs, deterministic scripts around the model, reproducible reruns, explicit model per call, usage and duration in the output, works when the spawn path is blocked |
| Limits | One spawn per tool call, a hook or permission classifier can refuse a spawn, per-item overhead for batch work | No tools in the safe form, so no files or shell; no resume (rerun the item); the parent writes the parallelism, retries, and result parsing |
| Cost trap | Context the child loads is bounded by its brief | Started in a repository, each call loads that repository's instructions, skills, and hooks, which can dwarf the task, and the printed cost then describes that context, not the task |
| Usage limit | Stops mid-task; resume the same child | Stops mid-batch; rerun and skip outputs that exist |

## Invocation hygiene for a headless batch

The flags below are Claude Code's non-interactive mode (`claude -p`). Other
hosts may have a similar mode; verify its flags there before copying these.

- Run from an empty directory with tools off and no inherited configuration:
  `--tools "" --disable-slash-commands --strict-mcp-config --setting-sources ""`.
  A call that sent a large repository context then sends a few thousand tokens.
  A bare mode that needs an API key does not serve a subscription login.
- Put each prompt in a file and write each output to a file
  (`--output-format json`); pass the model explicitly (`--model`).
- Make the script skip an output that already exists, so a rerun after a limit
  or a crash resumes instead of repeating paid work.
- Record duration and per-model usage from the JSON. Treat the printed cost as
  unreliable whenever repository context was loaded; compare token counts.
- Prove the answer where it can be proven: shuffle options and keep the key in
  a separate file for a judge, and check a sample of outputs against a
  deterministic check.
