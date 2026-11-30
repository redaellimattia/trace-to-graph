# Benchmark: running Trials

The Benchmark asks a coding agent the same questions about the Sample through each System and scores the answers against the Oracle; results are in [docs/benchmark.md](../docs/benchmark.md). A Trial is one headless `claude -p` run of one question against one System. Systems are entries in `bench/systems.py`.

| System | Store and tools |
|---|---|
| `R1` | Relate through MCP (`relate serve --mcp stdio --read-only`) |
| `R1-sh` | Headline CLI System: Bash in Claude Code's sandbox, with a copy of `relate` and of the store outside `$HOME`; pipes, `jq` and `python3` work; no network |
| `R1-cli` | Single-command variant of `R1-sh`: Bash limited to `relate query --database <store> --read-only` (plus `--help` forms) |
| `L1` | Langfuse's native MCP server at `/api/public/mcp`; only tools annotated read-only (discovered from the server's tool list, minus the project-skill tools) are allowed, the rest are disallowed |
| `L2-sh` | Headline CLI System: Bash in the sandbox, with the pinned `@langfuse/cli` and a copy of `node` outside `$HOME`; network only to the local Langfuse |
| `L2` | Single-command variant of `L2-sh`: Bash limited to commands starting with the pinned `@langfuse/cli` `api` (installed once into `bench/.cache/`); every non-`GET` action and alias in its schema is denied by name |
| `L3` | Optional, self-hosted only: read-only SQL on Langfuse's ClickHouse through `bench/l3_server.py`. A coding agent does not have this access by default, so it is not in the default matrix. It was never run: no question lists it yet, so every L3 Trial is recorded as `n/a` |

`L1`, `L2`, `L2-sh` and `L3` need a Langfuse, so they run through one command that brings up a disposable pinned stack, round-trips the Sample, runs the Trials and always tears the stack down with its volumes:

```
PYTHONPATH=. uv run python dev/platforms/langfuse_trials.py --systems R1 R1-sh R1-cli L1 L2-sh L2 --trials 3 \
  --model claude-sonnet-5-5 --jobs 4 --max-total-usd 20 --out bench/results/my-run
```

Credentials come from the stack's in-memory throwaway keys and reach `claude` only in its environment: `LANGFUSE_MCP_BASIC_AUTH` (referenced as `${LANGFUSE_MCP_BASIC_AUTH}` in L1's header), `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL` (L2, L2-sh), `CLICKHOUSE_USER` and `CLICKHOUSE_PASSWORD` (L3). They never appear in argv, files or records. Each System also gets one line stating its store, after the System-neutral preamble.

`--jobs N` runs Trials concurrently (each in its own folder), `--max-total-usd` stops starting Trials once the recorded spend plus the per-Trial caps of those in flight could pass it, and `--first-trial N` numbers Trials from N.

```
uv run python -m bench.run --questions bug1-document --systems R1 --trials 3 \
  --model claude-sonnet-5-5 --budget-usd 0.5
```

Defaults: all questions, `R1`, 3 Trials, model `haiku`, `--out bench/results/` (gitignored). Each run writes `trials-<time>.jsonl` with one record per Trial (outcome, parsed answer, tool calls, input, output and cache tokens, cost, duration, turns, Claude Code version) and prints a summary. Raw transcripts are never written, because they contain local paths. Uses your existing Claude Code login; `relate` must be on `PATH`.

Questions whose `systems` exclude the System (Similarity for R1) are recorded as `n/a` and not run.

## Isolation

Each Trial runs in a new empty temporary folder outside the repo, deleted afterwards, with:

- `--strict-mcp-config` and an inline `--mcp-config`: only the System's MCP server (`relate serve --mcp stdio --read-only` on the absolute store path, absolute `relate` binary)
- `--tools ""`: no built-in tools; `--allowedTools` lists only the System's tools; `--permission-mode dontAsk` denies anything else
- `--setting-sources ""`: no user, project or local settings, hooks or plugins; `--disable-slash-commands`: no skills
- `--no-session-persistence`, `--max-budget-usd` per Trial and a wall-clock timeout

`R1-sh` and `L2-sh` add `--settings` with an inline `sandbox` block (macOS Seatbelt; `failIfUnavailable`, no unsandboxed retry):

- `denyRead`: `/Users`, `/Volumes`, `/private/tmp`, `/private/var/tmp`, `/private/var/folders`, the repo and `$HOME`. `allowRead` re-opens only the Trial folder and the kit (a `t2g-kit-*` folder under `/private/tmp` holding the copies the CLI needs); `allowWrite` is only the Trial folder, and `CLAUDE_CODE_TMPDIR` points inside it.
- `network.allowedDomains`: none for `R1-sh`, `127.0.0.1` for `L2-sh` (`NODE_USE_ENV_PROXY=1` in its `langfuse` wrapper makes node use the sandbox proxy).
- The Langfuse keys are admin keys, so the shell can still write to the disposable stack; `L2-sh` denies the CLI's write actions by name only.

The stream's init event is checked: if its tools, MCP servers, plugins or skills differ from the System's, the Trial is an `isolation-failure` and is not scored. Managed (organization) settings cannot be switched off and still apply. Claude Code has no turn cap flag; the budget and timeout bound a Trial.

The prompt is a System-neutral preamble plus the question's `text`. No skill, Cookbook or `AGENTS.md` is given.
