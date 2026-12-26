"""Recursive async command discovery and registration for rack-design-library."""

from __future__ import annotations

import importlib
import inspect
import pkgutil
from types import ModuleType

from cyclopts import App


def _normalize_command_name(module_name: str) -> str:
    return module_name.replace("_", "-")


def register_commands(app: App, package: ModuleType | None = None) -> App:
    """Recursively register async command modules and sub-package groups onto ``app``.

    Modules or packages whose names start with ``_`` are skipped.
    Non-package modules must expose an async ``default`` coroutine function and
    are registered using ``module_name.replace("_", "-")``. Sub-packages become
    nested ``cyclopts.App`` command groups.
    """
    target = package if package is not None else importlib.import_module(__name__)
    package_path = getattr(target, "__path__", None)
    if package_path is None:
        msg = f"Expected a package module, got '{target.__name__}'"
        raise TypeError(msg)

    modules = sorted(pkgutil.iter_modules(package_path), key=lambda info: info.name)
    for info in modules:
        if info.name.startswith("_"):
            continue

        full_name = f"{target.__name__}.{info.name}"
        loaded = importlib.import_module(full_name)
        cmd_name = _normalize_command_name(info.name)

        if info.ispkg:
            group_app = App(name=cmd_name, help=inspect.getdoc(loaded) or "")
            register_commands(group_app, loaded)
            app.command(group_app)
            continue

        handler = getattr(loaded, "default", None)
        if handler is None or not callable(handler):
            msg = f"Command module '{full_name}' must define a callable 'default' function"
            raise ValueError(msg)
        if not inspect.iscoroutinefunction(handler):
            msg = (
                f"Command module '{full_name}' 'default' handler must be an async "
                "coroutine function"
            )
            raise TypeError(msg)
        app.command(handler, name=cmd_name)

    return app
