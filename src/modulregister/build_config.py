"""
Build-Konfiguration: Branchenmodule, die der Kunde erhält (/A10/).

Je Kunde höchstens ``MAX_BRANCH_MODULES`` Module. ``justforyou.spec`` bindet
nur diese Module in die .exe ein; alle anderen werden ausgeschlossen.
Gültige Schlüssel: mod_percent, mod_credit, mod_mathfunctions, mod_grades,
mod_it, mod_finance.
"""

CUSTOMER_MODULES: tuple[str, ...] = ("mod_percent", "mod_credit", "mod_mathfunctions")
MAX_BRANCH_MODULES = 3
