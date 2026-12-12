"""Importa/atualiza o catálogo de artigos no SQLite.

Uso:
    python scripts/importar_catalogo.py
    python scripts/importar_catalogo.py --csv data/artigos.csv --db data/loja_rui.db
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from backend import config  # noqa: E402
from backend.database import importar_csv  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Importa o catálogo CSV para o SQLite do Rui.")
    parser.add_argument("--csv", default=str(config.CSV_PATH), help="Caminho do ficheiro CSV.")
    parser.add_argument("--db", default=str(config.DB_PATH), help="Caminho da base de dados SQLite.")
    args = parser.parse_args()

    csv_path = Path(args.csv)
    db_path = Path(args.db)
    if not csv_path.exists():
        print(f"ERRO: CSV não encontrado: {csv_path}")
        return 1

    print(f"A importar {csv_path} ...")
    info = importar_csv(db_path, csv_path)
    print(f"OK: {info['importados']} linhas importadas/atualizadas.")
    print(f"Total de artigos na base de dados: {info['total']}.")
    print(f"Base de dados: {db_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
