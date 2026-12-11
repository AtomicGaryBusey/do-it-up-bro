# Installation

Use Python 3.11+ and install with `python -m pip install .` in a virtual environment,
or `pipx install .`. The wheel includes the canonical skill and all runtime assets;
it works without the source checkout. For development use `pip install -e '.[dev]'`.

```sh
dub doctor
dub install --dry-run
dub install --provider claude --dry-run
dub install --provider claude
dub install --provider google --project /absolute/path/to/project --dry-run
```

Default `--provider all` selects detected executables. Explicit selection allows
installation even when the CLI is not installed. DUB does not install vendor CLIs,
authenticate accounts, enable host experiments, or modify host configuration.
If nothing is detected, the default install prints `[]` and exits 0 without
installing anything. Choose an explicit key, such as `--provider codex`, to stage
its skill before installing the host CLI.

| Provider | Personal skill base | Project skill base |
| --- | --- | --- |
| Codex | `~/.agents/skills` | `.agents/skills` |
| Claude | `~/.claude/skills` or `$CLAUDE_CONFIG_DIR/skills` | `.claude/skills` |
| Gemini | `~/.gemini/skills` | `.gemini/skills` |
| Antigravity (`agy`) | `~/.gemini/antigravity-cli/skills` | `.agents/skills` |
| Grok | `~/.grok/skills` or `$GROK_HOME/skills` | `.grok/skills` |
| Kimi | `~/.kimi-code/skills` or `$KIMI_CODE_HOME/skills` | `.kimi-code/skills` |
| Meta Muse | `~/.agents/skills` | `.agents/skills` |
| Mistral Vibe | `~/.agents/skills` or `$VIBE_HOME/skills` | `.agents/skills` |

Muse and Vibe scan the shared `.agents/skills` directory, so a Codex install is already
visible to them. `--provider muse|vibe` installs the neutral shared bundle (a selector plus
every host adapter) when nothing is there, and reports `already-installed` when the
location holds the packaged skill with exactly the expected file set. Any extra file, edit,
or symlink is a `conflict`. The shared project bundle now also carries the Muse and Vibe
adapter notes, so a project bundle written by an earlier DUB needs `--force` (with backup)
to refresh.

Each destination is `BASE/do-it-up-bro`. `--dry-run` makes no directories or
provider calls. Each result lists its destination and files. Existing entries
produce `action=conflict` and exit 1. Explicit `--force` first moves the old entry
under the host's `dub-backups/` directory **outside** the scanned `skills/` tree,
then publishes the staged replacement. The returned `backup` is the exact recovery
path; restore it to the original destination after moving the replacement aside.
Symlink ancestors are refused; a symlink destination itself can be backed up as
an entry without following it. Copies are supported; symlink installation is not
implemented in v0.1. Keep install operations sequential for a given destination.
Conflicts also exit 1 in `--dry-run`; setup scripts using `set -e` must handle this.

For Antigravity CLI use `dub install --provider agy`, not `--provider google`.
The latter installs for Gemini. Antigravity and Codex share the project skill
directory. New project installs include both host adapters behind a shared
selection entrypoint. A byte-identical second install returns `already-installed`;
modified or older bundles remain conflicts. Personal installs remain host-specific.
Doctor probes `agy --version`; `dub doctor --project .` checks project skills too.

Relocated home variables also reach only their corresponding federation worker.
Relative locations resolve before the worker changes directory. Explicit project
destinations take precedence over personal-home overrides. API-key variables are
not forwarded; saved subscription login must exist in the selected root.

Grok users can run `grok inspect --json` to inspect the discovered skill's
`source.path`. If a foreign Codex/Claude adapter is selected through compatibility
discovery, preview then deliberately reinstall with
`dub install --provider grok --force`. Claude watches skill changes; a restart is
not normally needed there. See [plugin exports](plugins.md) for optional portable
Claude/Grok bundles without changing personal host configuration.

Configuration defaults to `./DUB.toml`; use `dub --config /path/DUB.toml ...` to
select another. Relative run and executable paths resolve beside that config.
`command` is one executable or path, not a shell command. `AUTO_DETECT` chooses the
verified executable name. Unknown keys and invalid limits fail clearly.

Natural-language trigger discovery varies by host. Explicitly select the installed
skill if needed. Install DUB for the underlying CLI when using Herdr; there is no
separate Herdr skill installation or automatic change to Herdr's configuration.
Launch the host in the intended project and see the [README invocation table](../README.md#quick-start)
for prompt-box syntax. Save ongoing work before restarting a session to refresh
skill discovery.
