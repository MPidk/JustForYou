# JustForYou
WINDOWS - Rechnermodul

• Mergen nur in eigene Featur-Branches: Feature-Branches dürfen ausschließlich in den development-Branch zusammengeführt werden.

• Bei Merge-Konflikten Max fragen: Er managt alle Merge-Konflikte.

• Mergen auf den main-Branch: Das Mergen auf den main-Branch wird ebenfalls komplett von Max übernommen.

• Statische Codeanalyse Einrichtung:

    python -m venv .venv
    .venv\Scripts\Activate.ps1
    python -m pip install -e ".[dev]"
starten via: python -m ruff check;
typprüfung via: python -m mypy, vorher sollte: pip install mypy ausgeführt werden

