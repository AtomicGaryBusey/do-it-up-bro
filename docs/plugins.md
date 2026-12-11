# Optional native plugin bundles

`dub install` remains the direct skill installer. For an isolated Claude Code,
Grok, Muse, or Vibe plugin, export a host-specific bundle from this checkout or installed wheel:

```sh
dub plugin --provider claude --output /private/tmp/dub-claude --dry-run
dub plugin --provider claude --output /private/tmp/dub-claude
claude plugin validate --strict /private/tmp/dub-claude
claude --plugin-dir /private/tmp/dub-claude
```

For Grok:

```sh
dub plugin --provider grok --output /private/tmp/dub-grok
grok plugin validate /private/tmp/dub-grok
grok plugin install /private/tmp/dub-grok
```

The Grok installation command changes host plugin state; run it intentionally.
The exporter only writes the destination you specify and does not register,
install, or invoke a host model. Grok's exported plugin contains a reader agent,
a skill, and a copy of `workflows/dub-campaign.rhai`. Grok plugin discovery does
not load `workflows/` from a plugin; copy that file into `.grok/workflows/` or
`~/.grok/workflows/` (this repo already has `.grok/workflows/dub-campaign.rhai`).
Claude's export contains a skill. Both copy the canonical DUB source and embed
that host's adapter. The campaign workflow passed native `validate_only` on two
canned-host paths; it is not a live-tool proof and does not merge changes.

Existing output is a conflict (exit 1). `--force` archives the exact old output
beside it as a `.tar.gz` backup before replacement; the returned `backup` is the
recovery path. The output must be a dedicated directory, with no symlink ancestor.
Versioned sources should be exported afresh when updating the plugin.

The Grok marketplace is a separate distribution mechanism that requires a
repository index at `.grok-plugin/marketplace.json`. This export produces a local
plugin, not a marketplace index. Native validators passed for both local bundles
with the installed Claude 2.1.277 and Grok 1.0.34 CLIs, without model calls.
Loading and runtime behavior still depend on the actual host and its policies.

## Muse and Vibe

```sh
dub plugin --provider muse --output /tmp/dub-muse
muse plugins validate /tmp/dub-muse
dub plugin --provider vibe --output /tmp/dub-vibe
```

Muse's bundle is skill-only (agents are not a Muse plugin capability); install it with
`muse plugins install` and approve it with `muse plugins approve`, which change host state.
Vibe's bundle carries the skill plus a subagent-only read-only profile
(`ai.mistral.vibe/agents/dub-reader.toml`); place it under `$VIBE_HOME/plugins` and enable it
through `enabled_plugins`. Neither export installs or registers anything. Do not combine
either with the shared `.agents/skills` copy: both would register `do-it-up-bro`.
