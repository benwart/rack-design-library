"""CLI entrypoint for rack-design-library."""

from __future__ import annotations

from collections.abc import Sequence
from types import ModuleType
from typing import Any

import anyio
from cyclopts import App

from rack_design_library.commands import register_commands


def create_app(commands_package: ModuleType | None = None) -> App:
    """Build the root Cyclopts application with all discovered async commands."""
    cli_app = App(
        name="rack-lib",
        help="19-inch rack hardware device library CLI",
    )
    return register_commands(cli_app, commands_package)


app: App = create_app()


async def run_async(
    tokens: Sequence[str] | None = None,
    *,
    app: App | None = None,
    **kwargs: Any,
) -> Any:
    """Run the CLI inside an active AnyIO event loop."""
    cli_app = app if app is not None else create_app()
    return await cli_app.run_async(tokens, backend="asyncio", **kwargs)


def main(tokens: Sequence[str] | None = None) -> None:
    """Synchronous console-script entrypoint backed by AnyIO."""
    anyio.run(run_async, tokens)
