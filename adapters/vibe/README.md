# Mistral Vibe adapter

Checked 2026-12-10 against local `vibe 3.2.3` (`mistral-vibe` installed with uv; also
provides `vibe-acp` and `vibe-app-server`). Executable: `vibe`. Re-run `dub doctor`.

## Discovery and invocation

Vibe reads user skills from `$VIBE_HOME/skills` (default `~/.vibe/skills`) and the shared
`~/.agents/skills`, plus project `.vibe/skills` and `.agents/skills` in trusted folders; the
config keys `skill_paths`, `enabled_skills`, and `disabled_skills` adjust this. A Codex
install of DUB is therefore already visible. `dub install --provider vibe` targets
`~/.agents/skills/do-it-up-bro` (or `$VIBE_HOME/skills/do-it-up-bro` when `VIBE_HOME` is
set) installs the neutral shared bundle when absent and reports `already-installed` when the packaged skill is there with exactly the expected files. It does not edit
`config.toml`, trust, or approval settings. Vibe's `skill` tool must stay enabled. Start a
fresh session after installing; ask it to use `do-it-up-bro`.

## Native mapping

Vibe exposes a `task` tool and agent configurations (`~/.vibe/agents/NAME.toml`, `--agent`),
and `--worktree [NAME]` for isolated checkouts. Map DUB roles to those subagents when the
session offers them; use worktrees for simultaneous writers. Budget guards exist
(`--max-turns`, `--max-price`, `--max-tokens`, `--time-limit`); prefer them on long runs.

## Headless federation

`vibe --output json --max-turns 12 --approval-policy ask --enabled-tools read_file
--disabled-tools web_fetch --disabled-tools web_search --disabled-tools ask_user_question
--disabled-tools bash --disabled-tools edit --disabled-tools write_file --output-dir DIR
[--model ALIAS] [--thinking LEVEL] --prompt-file PATH` (test-only argv form ends with
`-p PROMPT`, and refuses a prompt that begins with `-`). DUB never passes `--auto-approve`,
`--yolo`, `--smart-approve`, or `--trust`.

**What actually enforces read-only (verified live on Vibe 3.2.3, 2026-12-11).** Not the tool
lists: `--enabled-tools` does not disable other tools despite its help text. A worker started
with the lists above still reported `write_file`, `edit`, `bash`, and `run_typescript`
(gateway to `tools.file_system.*`, `tools.process.*`, `tools.agents.*`) as callable, and
Vibe warns that `grep` and `task` are not tool names in this runtime. The control that held is
the approval policy: under `ask`, a headless run cannot approve, so asked to create a file it
tried `write_file`, `bash`, and both again through `run_typescript`, every one returned
`tool_denied`, no file appeared, and the run ended `finished`. DUB therefore pins
`--approval-policy ask` so `default_approval_policy` in your config cannot select
auto-approve. The tool lists remain as a second layer. Consequences: anything your
`config.toml` pre-approves still runs (this machine's config allowlists a few
`tools.bash` paths); `read_file` reads whatever the account can read, so keep secrets out of
the workspace; there is no tool-level search (`grep`), so the worker reads files directly.

Telemetry: stdout's JSON shape is compiled into Vibe's Rust binary and was not verified.
DUB therefore passes `--output-dir DIR` and reads `DIR/export.json` (schema_version 1,
`vibe/app_server/run_export.py`): `outcome` (anything but `finished` marks the worker
failed), `usage` (input, output, cached, total tokens), `cost_usd`, `steps`, `exit_code`,
and the resolved `config.active_model` alias. Exit codes: 0 finished, 1 usage/config error,
2 infrastructure failure, 3 limit/refusal/deadline, 4 aborted. Usage covers this run only.
Isolation: no flag skips `AGENTS.md`; the worker starts in an empty workspace, so only
`$VIBE_HOME/AGENTS.md` (your user document) can reach it. Set `include_project_context =
false` in a dedicated `VIBE_HOME` if that matters.

## Plugin export

`dub plugin --provider vibe --output DIR` writes a native bundle: strict `plugin.json`
(`$schema` agent-plugins 1.0.0, `ai.mistral.vibe` extension), `skills/do-it-up-bro/`, and
`ai.mistral.vibe/agents/dub-reader.toml`, a subagent profile limited to `read_file`.
Both files were validated against Vibe 3.2.3's own pydantic models. Place it under
`$VIBE_HOME/plugins` and enable it through `enabled_plugins`; do not also keep the shared
skill copy active. `--agent NAME` takes a name only (no path), so a standalone
profile needs `~/.vibe/agents/NAME.toml` or `agent_paths`; plugin agents are subagent-only.

Limits: the allowlist is advisory (see above). Compatibility
requires help to advertise `--prompt-file`, `--output`, `--max-turns`, `--enabled-tools`, and
`--thinking`. Authentication is the saved Mistral login or configured key in `VIBE_HOME`,
which DUB forwards; it forwards no API-key variables.
