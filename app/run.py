"""Ponto de entrada interno (no dia a dia use `clippia <comando>`, já no PATH): app/run.py <comando> [...]

O flag -I remove o diretório do script do sys.path, então o pacote é adicionado aqui. Toda a lógica está em `cli/main.py`.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cli.main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
