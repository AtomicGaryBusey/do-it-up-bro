"""Install a self-contained skill bundle with recoverable explicit replacement."""

import os
import re
import shutil
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

from dub.assets import asset_root
from dub.providers.base import PROVIDERS
from dub.security import PROVIDER_HOME_VARIABLES

# Hosts that natively scan the shared `.agents/skills` directory. They install the
# neutral shared bundle (a selector plus every host adapter); the packaged skill tells
# the model to use only the adapter that matches its actual host.
SHARED_DISCOVERY_PROVIDERS = frozenset({"muse", "vibe"})
SHARED_HOSTS = ("codex", "agy", "muse", "vibe")


def _base_manifest(source: Path) -> dict[str, Path]:
    return {
        path.relative_to(source).as_posix(): path for path in source.rglob("*") if path.is_file()
    }


def _shared_manifest(root: Path, source: Path) -> dict[str, Path]:
    manifest = _base_manifest(source)
    manifest["references/host-adapter.md"] = root / "adapters/shared/README.md"
    for host in SHARED_HOSTS:
        manifest[f"references/{host}-host-adapter.md"] = root / "adapters" / host / "README.md"
    return manifest


def _bundle_files(destination: Path) -> set[str] | None:
    """Relative file names of a real directory tree; None if links or non-directories."""
    if not destination.is_dir() or destination.is_symlink():
        return None
    paths = list(destination.rglob("*"))
    if any(p.is_symlink() for p in paths):
        return None
    return {p.relative_to(destination).as_posix() for p in paths if p.is_file()}


def _matches(destination: Path, manifest: dict[str, Path]) -> bool:
    """Exact file set and bytes."""
    existing = _bundle_files(destination)
    return (
        existing is not None
        and existing == set(manifest)
        and all((destination / n).read_bytes() == s.read_bytes() for n, s in manifest.items())
    )


def _canonical_bundle_present(destination: Path, source: Path) -> bool:
    """Packaged skill files are byte-identical; only host adapter notes may differ.

    Any file outside the skill and the `references/*host-adapter.md` notes disqualifies it.
    """
    existing = _bundle_files(destination)
    if existing is None:
        return False
    canonical = _base_manifest(source)
    adapters = {n for n in existing if re.fullmatch(r"references/(?:[a-z]+-)?host-adapter\.md", n)}
    if existing != set(canonical) | adapters or "references/host-adapter.md" not in adapters:
        return False
    return all((destination / n).read_bytes() == s.read_bytes() for n, s in canonical.items())


def skill_destination(
    provider: str, *, project: Path | None = None, home: Path | None = None
) -> Path:
    base = project if project is not None else (home or Path.home())
    variable = PROVIDER_HOME_VARIABLES.get(provider)
    if project is None and home is None and variable and os.environ.get(variable):
        return Path(os.environ[variable]).expanduser().absolute() / "skills/do-it-up-bro"
    definition = PROVIDERS[provider]
    directory = (
        definition.project_skill_directory
        if project is not None and definition.project_skill_directory
        else definition.skill_directory
    )
    return base / directory / "do-it-up-bro"


def install(
    provider: str,
    *,
    project: Path | None = None,
    home: Path | None = None,
    dry_run: bool = False,
    force: bool = False,
) -> dict:
    root = asset_root()
    source = root / "skills/do-it-up-bro"
    shared = (project is not None and provider in {"codex", "agy"}) or (
        provider in SHARED_DISCOVERY_PROVIDERS
    )
    adapter = root / "adapters" / ("shared" if shared else provider) / "README.md"
    if not adapter.is_file():
        raise FileNotFoundError(f"Missing packaged adapter: {provider}")
    destination = skill_destination(provider, project=project, home=home)
    exists = destination.exists() or destination.is_symlink()
    if shared:
        manifest = _shared_manifest(root, source)
    else:
        manifest = _base_manifest(source)
        manifest["references/host-adapter.md"] = adapter
    result = {
        "provider": provider,
        "destination": str(destination),
        "action": "replace-with-backup" if exists and force else "copy",
        "dry_run": dry_run,
        "files": sorted(manifest),
    }
    # Do not follow redirected installation roots into unexpected trees.
    for parent in (destination.parent, *destination.parents):
        if parent.is_symlink():
            raise ValueError(f"Refusing symlink installation ancestor: {parent}")
    if exists and not force:
        # A byte-identical shared bundle serves every host that scans `.agents/skills`;
        # never absorb edits, extra files, or symlinks as an automatic provider upgrade.
        identical = shared and _matches(destination, manifest)
        # Muse/Vibe also accept an older or host-specific adapter note (Codex personal
        # install); a personal Codex install accepts the neutral shared bundle.
        lenient = provider in SHARED_DISCOVERY_PROVIDERS and _canonical_bundle_present(
            destination, source
        )
        neutral = (
            not shared
            and provider in {"codex", "agy"}
            and project is None
            and PROVIDERS[provider].skill_directory == ".agents/skills"
            and _matches(destination, _shared_manifest(root, source))
        )
        if identical or lenient or neutral:
            result["action"] = "already-installed"
            result["reason"] = "Shared .agents/skills bundle is already discoverable by this host"
            return result
        result["action"] = "conflict"
        result["reason"] = "Already exists; --force preserves the old entry outside skill discovery"
        return result
    backup_root = destination.parent.parent / "dub-backups"
    if exists and force:
        if backup_root.is_symlink():
            raise ValueError(f"Refusing symlink backup root: {backup_root}")
        result["backup_directory"] = str(backup_root)
    if dry_run:
        return result
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".dub-install-", dir=destination.parent))
    backup = None
    try:
        shutil.copytree(source, staging, dirs_exist_ok=True)
        (staging / "references").mkdir(exist_ok=True)
        shutil.copy2(adapter, staging / "references/host-adapter.md")
        for name, src in manifest.items():
            if name.endswith("-host-adapter.md"):
                shutil.copy2(src, staging / name)
        if exists:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            backup_root.mkdir(parents=True, exist_ok=True)
            backup = backup_root / f"do-it-up-bro-{stamp}-{uuid.uuid4().hex[:8]}"
            destination.rename(backup)
        # rename never follows a destination symlink; unexpected concurrent installs
        # are rejected by rechecking before publishing.
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(f"Destination appeared during installation: {destination}")
        staging.rename(destination)
        if backup:
            result["backup"] = str(backup)
        return result
    except BaseException:
        if backup and not destination.exists() and not destination.is_symlink():
            backup.rename(destination)
        raise
    finally:
        if staging.exists():
            shutil.rmtree(staging)
