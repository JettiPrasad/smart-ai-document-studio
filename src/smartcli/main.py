"""Entry point for Smart Assistant CLI."""

from __future__ import annotations

from smartcli.cli import app


def main() -> None:
    """Invoke the Typer CLI application."""
    app()


if __name__ == "__main__":
    main()
