"""Auditable CLI contracts. Flags are sourced in the corresponding adapters."""

import json
import re
import shutil
import subprocess
from dataclasses import dataclass

from dub.assets import asset_root
from dub.config import Config
from dub.security import child_environment, redact


@dataclass(frozen=True)
class Provider:
    key: str
    executable: str
    skill_directory: str
    headless: bool = True
    capabilities: tuple[str, ...] = ("analysis", "model-selection")
    reason: str = ""
    project_skill_directory: str | None = None
    version_args: tuple[str, ...] | None = ("--version",)
    federation_capabilities: tuple[str, ...] = ("analysis", "model-selection")


PROVIDERS = {
    "codex": Provider(
        "codex",
        "codex",
        ".agents/skills",
        capabilities=("analysis", "model-selection", "subagents", "effort", "sandbox"),
        federation_capabilities=("analysis", "model-selection", "effort", "sandbox"),
    ),
    "claude": Provider(
        "claude",
        "claude",
        ".claude/skills",
        capabilities=("analysis", "model-selection", "subagents", "effort", "workflows"),
        federation_capabilities=("analysis", "model-selection", "effort"),
    ),
    "google": Provider(
        "google",
        "gemini",
        ".gemini/skills",
        headless=False,
        capabilities=("analysis", "model-selection", "subagents"),
        reason="Native supported; federation gated: headless plan mode auto-approves execution, and admin-policy overrides require local verification",
    ),
    "agy": Provider(
        "agy",
        "agy",
        ".gemini/antigravity-cli/skills",
        headless=False,
        capabilities=("analysis", "model-selection", "subagents", "effort"),
        reason="Antigravity native supported; federation not enabled: read-only execution contract unverified",
        project_skill_directory=".agents/skills",
    ),
    "grok": Provider(
        "grok",
        "grok",
        ".grok/skills",
        capabilities=("analysis", "model-selection", "subagents", "effort", "sandbox", "workflows"),
        version_args=("version",),
        federation_capabilities=("analysis", "model-selection", "effort"),
    ),
    "kimi": Provider(
        "kimi",
        "kimi",
        ".kimi-code/skills",
        capabilities=("analysis", "model-selection", "subagents"),
    ),
    "muse": Provider(
        "muse",
        "muse",
        ".agents/skills",
        capabilities=("analysis", "model-selection", "subagents", "effort", "sandbox"),
        federation_capabilities=("analysis", "model-selection", "effort", "sandbox"),
    ),
    "vibe": Provider(
        "vibe",
        "vibe",
        ".agents/skills",
        capabilities=("analysis", "model-selection", "subagents", "effort"),
        federation_capabilities=("analysis", "model-selection", "effort"),
    ),
}

PROMPT_FILE_PROVIDERS = frozenset({"grok", "vibe", "muse"})


def build_command(
    provider_key: str,
    command: str,
    prompt: str,
    model: str | None = None,
    effort: str | None = None,
    *,
    prompt_file: str | None = None,
    sandbox: bool = True,
    output_dir: str | None = None,
) -> list[str]:
    provider = PROVIDERS[provider_key]
    if not provider.headless:
        raise ValueError(provider.reason)
    if prompt_file is not None and provider_key not in PROMPT_FILE_PROVIDERS:
        raise ValueError("File prompt transport is supported only for Grok, Muse, and Vibe")
    if prompt_file is not None and (
        not prompt_file or prompt_file.startswith("-") or "\0" in prompt_file
    ):
        raise ValueError("Prompt file must be a nonempty path, not a flag")
    for value in (model, effort):
        if value is not None and (not value or value.startswith("-") or "\0" in value):
            raise ValueError("Model/effort must be nonempty values, not flags")
    if provider_key == "codex":
        args = [command, "exec", "--json", "--sandbox", "read-only", "--skip-git-repo-check"]
        if model:
            args += ["--model", model]
        if effort:
            if effort not in {"minimal", "low", "medium", "high", "xhigh", "max", "ultra"}:
                raise ValueError(
                    "Unsupported Codex effort; available levels depend on model and CLI"
                )
            args += ["-c", "model_reasoning_effort=" + json.dumps(effort)]
        return args + ["--", prompt]
    if provider_key == "claude":
        args = [
            command,
            "-p",
            "--restricted",
            "--strict-mcp-config",
            "--permission-prompts",
            "none",
            "--no-session-persistence",
            "--disable-slash-commands",
            "--output-format",
            "json",
            "--tools",
            "Read,Glob,Grep",
            "--disallowedTools",
            "mcp__*",
        ]
        if model:
            args += ["--model", model]
        if effort:
            if effort not in {"low", "medium", "high", "xhigh", "max"}:
                raise ValueError("Unsupported Claude effort")
            args += ["--effort", effort]
        return args + ["--", prompt]
    if provider_key == "grok":
        args = [command, "--no-auto-update", "--output-format", "json"]
        # Explicit profile: omitting the flag still honors [sandbox] profile in Grok config.
        args += ["--sandbox", "read-only" if sandbox else "off"]
        args += [
            "--tools",
            "read_file,grep,list_dir",
            "--no-subagents",
            "--disable-web-search",
            "--max-turns",
            "12",
            "--permission-mode",
            "dontAsk",
            "--agent",
            str(asset_root() / "adapters/grok/readonly-agent.md"),
        ]
        if model:
            args += ["--model", model]
        if effort:
            if effort not in {"none", "minimal", "low", "medium", "high", "xhigh", "max"}:
                raise ValueError("Unsupported Grok effort")
            args += ["--effort", effort]
        if prompt_file is not None:
            return args + ["--prompt-file", prompt_file]
        return args + ["-p", prompt]
    if provider_key == "muse":
        # Meta Muse Code: headless `exec`. Shell, non-shell writes, and web are
        # withheld by flags; the OS sandbox and workspace trust stay at defaults
        # (untrusted workspace: no project skills, rules, or MCP servers).
        args = [
            command,
            "exec",
            "--json",
            "--no-session-log",
            "--permission-profile",
            ":read-only",
            "--disable-shell",
            "--disable-write",
            "--disable-web-tools",
            "--disable-request-user-input",
            "--no-foreign-personal-context",
        ]
        if model:
            args += ["--model", model]
        if effort:
            if effort not in {"none", "minimal", "low", "medium", "high", "xhigh", "max", "ultra"}:
                raise ValueError("Unsupported Muse effort")
            args += ["--reasoning-effort", effort]
        if prompt_file is not None:
            return args + ["--prompt-file", prompt_file]
        return args + ["--", prompt]
    if provider_key == "vibe":
        # Mistral Vibe 3.2.3, verified live: --enabled-tools does NOT disable other tools
        # (write_file, bash, edit, run_typescript stay callable) and `grep`/`task` are not
        # tool names in this runtime. The enforcement that held was the approval policy:
        # under `ask`, a headless run cannot approve, so every write/shell call was denied.
        # DUB therefore pins `--approval-policy ask` so config cannot select auto-approve.
        args = [command, "--output", "json", "--max-turns", "12", "--approval-policy", "ask"]
        args += ["--enabled-tools", "read_file"]
        for tool in ("web_fetch", "web_search", "ask_user_question", "bash", "edit", "write_file"):
            args += ["--disabled-tools", tool]
        if output_dir is not None:
            if not output_dir or output_dir.startswith("-") or "\0" in output_dir:
                raise ValueError("Output directory must be a nonempty path, not a flag")
            # export.json carries outcome, usage, cost, and the resolved model alias.
            args += ["--output-dir", output_dir]
        if model:
            args += ["--model", model]
        if effort:
            if effort not in {"off", "low", "medium", "high", "xhigh", "max"}:
                raise ValueError("Unsupported Vibe thinking level")
            args += ["--thinking", effort]
        if prompt_file is not None:
            return args + ["--prompt-file", prompt_file]
        # `-p` takes an optional value, and Vibe has no `--` separator verified: a prompt
        # that looks like a flag could be parsed as one (e.g. --auto-approve).
        if prompt.startswith("-"):
            raise ValueError("Vibe prompts beginning with '-' require prompt-file transport")
        return args + ["-p", prompt]
    if effort:
        raise ValueError(
            "Kimi effort overrides are not exposed by DUB v0.1; use host configuration"
        )
    args = [
        command,
        "--agent-file",
        str(asset_root() / "adapters/kimi/readonly-agent.md"),
        "--output-format",
        "stream-json",
    ]
    if model:
        args += ["--model", model]
    return args + ["-p", prompt]


REQUIRED_HELP = {
    "codex": ("--json", "--sandbox", "--skip-git-repo-check"),
    "claude": (
        "--restricted",
        "--strict-mcp-config",
        "--permission-prompts",
        "--no-session-persistence",
        "--disable-slash-commands",
        "--tools",
        "--disallowedTools",
        "--output-format",
    ),
    "grok": (
        "--sandbox",
        "--tools",
        "--no-subagents",
        "--disable-web-search",
        "--max-turns",
        "--permission-mode",
        "--agent",
        "--output-format",
        "--prompt-file",
    ),
    "kimi": ("--agent-file", "--output-format", "stream-json"),
    "muse": (
        "--json",
        "--permission-profile",
        "--prompt-file",
        "--disable-shell",
        "--disable-write",
        "--disable-web-tools",
        "--disable-request-user-input",
        "--no-foreign-personal-context",
        "--no-session-log",
        "--reasoning-effort",
    ),
    "vibe": (
        "--prompt-file",
        "--output",
        "--max-turns",
        "--approval-policy",
        "--enabled-tools",
        "--disabled-tools",
        "--output-dir",
        "--thinking",
    ),
}


def probe_compatibility(provider_key: str, command: str) -> dict:
    """Probe required help contracts without a model call; never weaken missing flags."""
    provider = PROVIDERS[provider_key]
    if not provider.headless:
        return {"compatible": False, "reason": provider.reason}
    args = [command, "exec", "--help"] if provider_key in {"codex", "muse"} else [command, "--help"]
    try:
        result = subprocess.run(
            args,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=5,
            env=child_environment(provider_key),
            check=False,
        )
        if result.returncode != 0:
            return {"compatible": False, "reason": "Required local help probe failed"}
        help_text = result.stdout + result.stderr
        missing = [
            token
            for token in REQUIRED_HELP[provider_key]
            if re.search(r"(?<![\w-])" + re.escape(token) + r"(?![\w-])", help_text) is None
        ]
        if missing:
            return {
                "compatible": False,
                "reason": "Missing required help contract: " + ", ".join(missing),
            }
        return {
            "compatible": True,
            "reason": "Required local help flags present; enforcement is vendor-defined",
        }
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return {"compatible": False, "reason": "Required local help probe unavailable"}


def detect(config: Config, *, versions: bool = True, compatibility: bool = False) -> list[dict]:
    """Local version/help commands only; auth remains unknown, no model calls."""
    rows = []
    for key, provider in PROVIDERS.items():
        settings = config.providers[key]
        command = settings.command or provider.executable
        executable = shutil.which(command)
        version = "unknown"
        if executable and versions and provider.version_args is not None:
            try:
                result = subprocess.run(
                    [executable, *provider.version_args],
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    timeout=5,
                    env=child_environment(key),
                    check=False,
                )
                if result.returncode == 0:
                    version = (
                        redact(result.stdout.strip().splitlines()[0])[:200]
                        if result.stdout.strip()
                        else "unknown"
                    )
            except (OSError, subprocess.SubprocessError, UnicodeError):
                pass
        contract = "unchecked" if provider.headless else "gated"
        contract_reason = (
            "Local help compatibility not checked" if provider.headless else provider.reason
        )
        if executable and compatibility and provider.headless:
            probe = probe_compatibility(key, executable)
            contract = "compatible" if probe["compatible"] else "incompatible"
            contract_reason = probe["reason"]
        rows.append(
            {
                "provider": key,
                "command": executable or command,
                "installed": executable is not None,
                "version": version,
                "auth": "unknown",
                "enabled": settings.enabled,
                "headless": provider.headless,
                "reason": provider.reason,
                "capabilities": list(provider.capabilities),
                "federation_capabilities": list(provider.federation_capabilities)
                if provider.headless
                else [],
                "compatibility": contract,
                "compatibility_reason": contract_reason,
            }
        )
    return rows
