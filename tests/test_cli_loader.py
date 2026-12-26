"""Tests for recursive async Cyclopts CLI discovery and execution."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from types import ModuleType

import pytest
from cyclopts import App

from rack_design_library.cli import app as root_app
from rack_design_library.cli import create_app, main, run_async
from rack_design_library.commands import register_commands


def _write_pkg(tmp_path: Path, pkg_name: str, files: dict[str, str]) -> ModuleType:
    """Create an importable temporary package tree and return its root module."""
    pkg_dir = tmp_path / pkg_name
    pkg_dir.mkdir(parents=True, exist_ok=True)
    (pkg_dir / "__init__.py").write_text('"""Test commands package."""\n', encoding="utf-8")

    for rel_path, content in files.items():
        target = pkg_dir / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    sys.path.insert(0, str(tmp_path))
    importlib.invalidate_caches()
    return importlib.import_module(pkg_name)


def _cleanup_pkg(tmp_path: Path, pkg_name: str) -> None:
    for mod_name in [k for k in sys.modules if k == pkg_name or k.startswith(f"{pkg_name}.")]:
        del sys.modules[mod_name]
    if str(tmp_path) in sys.path:
        sys.path.remove(str(tmp_path))


def test_register_commands_discovers_nested_async_commands_and_skips_private(
    tmp_path: Path,
) -> None:
    pkg_name = "tmp_cli_nested_pkg"
    try:
        pkg = _write_pkg(
            tmp_path,
            pkg_name,
            {
                "_private.py": "def default() -> None:\n    raise AssertionError('must skip')\n",
                "_helpers/__init__.py": '"""Private helper pkg."""\n',
                "_helpers/bad.py": "def default() -> None:\n    pass\n",
                "ping.py": (
                    "async def default(name: str = 'world') -> str:\n    return f'pong:{name}'\n"
                ),
                "library/__init__.py": '"""Library commands."""\n',
                "library/list_items.py": (
                    "async def default(limit: int = 5) -> str:\n    return f'listed:{limit}'\n"
                ),
                "library/nested/__init__.py": '"""Deep group."""\n',
                "library/nested/check_all.py": (
                    "async def default() -> str:\n    return 'checked'\n"
                ),
            },
        )
        cli = create_app(pkg)
        assert "ping" in cli
        assert "library" in cli
        assert "_private" not in cli
        assert "_helpers" not in cli

        # Verify underscore -> hyphen conversion on nested commands
        library_group = cli["library"]
        assert "list-items" in library_group
        assert "nested" in library_group
        assert "check-all" in library_group["nested"]
    finally:
        _cleanup_pkg(tmp_path, pkg_name)


def test_register_commands_rejects_sync_default_handler(tmp_path: Path) -> None:
    pkg_name = "tmp_cli_sync_pkg"
    try:
        pkg = _write_pkg(
            tmp_path,
            pkg_name,
            {
                "sync_cmd.py": "def default() -> str:\n    return 'sync'\n",
            },
        )
        with pytest.raises(TypeError, match="async"):
            register_commands(App(name="test"), pkg)
    finally:
        _cleanup_pkg(tmp_path, pkg_name)


def test_register_commands_rejects_missing_default_handler(tmp_path: Path) -> None:
    pkg_name = "tmp_cli_missing_pkg"
    try:
        pkg = _write_pkg(
            tmp_path,
            pkg_name,
            {
                "empty_cmd.py": "VALUE = 42\n",
            },
        )
        with pytest.raises(ValueError, match="default"):
            register_commands(App(name="test"), pkg)
    finally:
        _cleanup_pkg(tmp_path, pkg_name)


def test_register_commands_rejects_non_package_module(tmp_path: Path) -> None:
    mod_file = tmp_path / "tmp_non_pkg_mod.py"
    mod_file.write_text("X = 1\n", encoding="utf-8")
    sys.path.insert(0, str(tmp_path))
    importlib.invalidate_caches()
    try:
        mod = importlib.import_module("tmp_non_pkg_mod")
        with pytest.raises(TypeError, match="package"):
            register_commands(App(name="test"), mod)
    finally:
        sys.modules.pop("tmp_non_pkg_mod", None)
        if str(tmp_path) in sys.path:
            sys.path.remove(str(tmp_path))


def test_run_async_and_main_execute_async_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pkg_name = "tmp_cli_exec_pkg"
    try:
        pkg = _write_pkg(
            tmp_path,
            pkg_name,
            {
                "greet.py": (
                    "async def default(target: str = 'rack') -> str:\n"
                    "    print(f'hello {target}')\n"
                    "    return f'hello {target}'\n"
                ),
            },
        )
        cli = create_app(pkg)
        import anyio

        result = anyio.run(
            lambda: run_async(
                ["greet", "--target", "r740xd"], app=cli, result_action="return_value"
            )
        )
        assert result == "hello r740xd"
        assert "hello r740xd" in capsys.readouterr().out
    finally:
        _cleanup_pkg(tmp_path, pkg_name)


def test_cli_exposes_root_app_and_main() -> None:
    assert isinstance(root_app, App)
    assert callable(main)
