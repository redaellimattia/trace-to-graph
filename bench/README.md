# Running Trials

A Trial is one headless `claude -p` run of one question against one System. Only R1 (Relate through MCP) exists so far; further Systems are added as entries in `bench/systems.py`.

```
uv run python -m bench.run --questions bug1-document --systems R1 --trials 3 \
  --model claude-sonnet-5-5 --budget-usd 0.5
```

Defaults: all questions, `R1`, 3 Trials, model `haiku`, `--out bench/results/` (gitignored). Each run writes `trials-<time>.jsonl` with one record per Trial (outcome, parsed answer, tool calls, input, output and cache tokens, cost, duration, turns) and prints a summary. Raw transcripts are never written, because they contain local paths. Uses your existing Claude Code login; `relate` must be on `PATH`.

Questions whose `systems` exclude the System (Similarity for R1) are recorded as `n/a` and not run.

## Isolation

Each Trial runs in a new empty temporary folder outside the repo, deleted afterwards, with:

- `--strict-mcp-config` and an inline `--mcp-config`: only the System's MCP server (`relate serve --mcp stdio --read-only` on the absolute store path, absolute `relate` binary)
- `--tools ""`: no built-in tools; `--allowedTools` lists only the System's tools; `--permission-mode dontAsk` denies anything else
- `--setting-sources ""`: no user, project or local settings, hooks or plugins; `--disable-slash-commands`: no skills
- `--no-session-persistence`, `--max-budget-usd` per Trial and a wall-clock timeout

The stream's init event is checked: if its tools, MCP servers, plugins or skills differ from the System's, the Trial is an `isolation-failure` and is not scored. Managed (organization) settings cannot be switched off and still apply. Claude Code has no turn cap flag; the budget and timeout bound a Trial.

The prompt is a System-neutral preamble plus the question's `text`. No skill, Cookbook or `AGENTS.md` is given.
