# Shared `.agents/skills` adapter

This DUB bundle is intentionally shared by every host that discovers
`.agents/skills/do-it-up-bro`. Select only the adapter for the actual host running
this conversation:

- OpenAI Codex: read [codex-host-adapter.md](codex-host-adapter.md).
- Google Antigravity CLI (`agy`): read [agy-host-adapter.md](agy-host-adapter.md).
- Meta Muse Code (`muse`): read [muse-host-adapter.md](muse-host-adapter.md).
- Mistral Vibe (`vibe`): read [vibe-host-adapter.md](vibe-host-adapter.md).

Do not combine their tool names, effort levels, permissions, or limits. If a
different host discovers this shared directory, use its native DUB installation
or inspect its actual tools; no linked adapter governs another host.
