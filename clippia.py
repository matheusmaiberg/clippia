"""Clippia — Open Source CLI clipping tool.

Entry point instalado no PATH (`clippia`). Delega para `app.cli.main`,
mantendo um único registro de comandos (factories descobertas automaticamente); `app/run.py` é wrapper interno.
"""
from pathlib import Path
import sys


def main() -> None:
    root = Path(__file__).resolve().parent
    sys.path.insert(0, str(root / "app"))
    from cli.main import main as cli_main

    cli_main()


if __name__ == "__main__":
    main()
