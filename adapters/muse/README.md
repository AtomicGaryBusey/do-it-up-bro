# Meta Muse Code adapter

Checked 2026-12-10 against local `muse` 1.4.28 (`Muse Code 1.4.28 (1.4.28-R10562.1)`).
Executable: `muse`. On Windows it is a `muse.cmd` launcher that downloads and starts a
versioned `muse-bin-*.exe`; `muse --version` therefore may touch the update channel.
Re-run `dub doctor` on your machine; versions and flags are installation-specific.

## Discovery and invocation

Muse scans `~/.agents/skills` and `~/.claude/skills` (personal) and `.agents/skills`
(project; only after the workspace is trusted). A Codex install of DUB is therefore
already visible to Muse: `muse skills list --source all` shows `do-it-up-bro` as
`activation on`. `dub install --provider muse` installs to `~/.agents/skills/do-it-up-bro`
and installs the neutral shared bundle (selector plus every host adapter) when absent, and reports `already-installed` when the packaged skill is there with exactly the expected files. It never edits
Muse settings. Muse's own `muse skills install <path>` and `muse skills import --from
claude|codex` are alternative routes that DUB does not use, because a second copy is
reported as `skill-shadowed`. Ask Muse to use `do-it-up-bro`, or select it from its skill
catalog; no `/skill:` prefix was verified. Start a fresh session after installing.

## Native mapping

Muse has agent delegation (it reports `Agent delegation: auto unavailable: workspace is
untrusted` in untrusted workspaces), session worktrees (`--worktree create|existing`), and
`--subagent-worktree-isolation`, which only an affirmative per-child request uses. Map DUB
scouts, candidates, and reviewers to delegated agents when the session offers them; use
explicit worktrees for simultaneous writers. Trust the workspace (`--trust-workspace`)
deliberately: that loads project skills, rules, and MCP servers.

## Headless federation

`muse exec --json --no-session-log --permission-profile :read-only --disable-shell
--disable-write --disable-web-tools --disable-request-user-input
--no-foreign-personal-context [--model ID]
[--reasoning-effort EFFORT] --prompt-file PATH` (the work order is passed by file; the
test-only argv form ends with `-- PROMPT`). The OS sandbox, approval, and workspace-trust
defaults are left on; DUB never passes `--yolo`, `--disable-approval`, `--disable-sandbox`,
or `--trust-workspace`. `--no-foreign-personal-context` keeps other agents' personal rules
and skills out of the worker. Effort levels: `none` through `ultra`; model support varies.

`:read-only` is one of Muse's built-in permission profiles (`:read-only`, `:ask-me`,
`:auto-review`). Verified live on muse 1.4.28 (2026-12-11): asked to create a file, the worker
reported that no write tool was available, nothing was written, and the run ended
`completed`; the explicit `--disable-*` flags stay as a second layer. On Windows the worker
needs `TEMP`/`TMP` in its environment (DUB now forwards them) or Muse cannot create its
memory store under `C:\Windows`. `--approval-mode` is left at
its default: headless semantics of `never`/`untrusted` are not documented, so DUB does not
guess. Muse has no `--tools` allowlist on `exec`; `--agents JSON` exists on the top-level
command only and its schema is unverified, so DUB does not use it.

Telemetry (verified against muse 1.4.28 JSONL; echo provider): DUB reads only `run.usage`
(`payload.models[]`: model, calls, input/output/cached/reasoning tokens) and
`run.terminal.*` (`payload.terminal`; anything but `completed` marks the worker failed).
All-zero usage and a null model, as the echo provider reports, stay unknown. A live run returned model `muse-wonder-full-1.0` and real token counts; failure-path
terminal values are still unverified.

## Plugin export

`dub plugin --provider muse --output DIR` writes a skill-only native bundle
(`.muse-plugin/plugin.json`, schema 1, `compat.source=native`, one skills capability) that
passes `muse plugins validate`. Agents are not a Muse plugin capability, so no reader agent
is bundled. Install with `muse plugins install DIR`, then approve with `muse plugins approve`.
Do not install it next to the shared `.agents/skills` copy: both would register
`do-it-up-bro`.

Limits: the flags remove shell, file writes, web, and user questions; they do not remove
every read path, and configured MCP servers or enterprise policy are outside DUB's control.
Compatibility is checked with `muse exec --help` for the flags above. Authentication
is the saved Meta login (`muse login`); DUB does not forward API keys.
