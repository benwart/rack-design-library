"""Shared private helpers for CLI command modules (skipped by recursive loader)."""

from __future__ import annotations

from pathlib import Path

import yaml

from rack_design_library.logic.library import LibraryError, load_device
from rack_design_library.models import DeviceDefinition, DeviceRevision


def load_revision_file(revision_yaml: Path) -> DeviceRevision:
    """Load and validate a single revision.yaml file."""
    if not revision_yaml.is_file():
        msg = f"Revision YAML not found: {revision_yaml}"
        raise LibraryError(msg)
    raw = yaml.safe_load(revision_yaml.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        msg = f"Revision YAML root must be a mapping: {revision_yaml}"
        raise LibraryError(msg)
    return DeviceRevision.model_validate(raw)


def load_device_and_revision(revision_yaml: Path) -> tuple[DeviceDefinition, DeviceRevision]:
    """Load both DeviceDefinition and DeviceRevision from a revision.yaml path."""
    rev_path = revision_yaml.resolve()
    rev_dir = rev_path.parent
    # Standard layout: <device_dir>/revisions/<rev_id>/revision.yaml
    if rev_dir.parent.name == "revisions":
        device_dir = rev_dir.parent.parent
        if (device_dir / "device.yaml").is_file():
            loaded = load_device(device_dir)
            rev = loaded.revisions.get(rev_dir.name)
            if rev is not None:
                return loaded.device, rev

    revision = load_revision_file(rev_path)
    device_yaml = rev_dir.parent.parent / "device.yaml"
    if device_yaml.is_file():
        raw_dev = yaml.safe_load(device_yaml.read_text(encoding="utf-8"))
        if isinstance(raw_dev, dict):
            return DeviceDefinition.model_validate(raw_dev), revision

    fallback = DeviceDefinition(
        manufacturer="Generic",
        manufacturer_slug="generic",
        model=revision.label,
        slug=revision.rev_id,
        default_revision=revision.rev_id,
    )
    return fallback, revision
