"""
Build-Konfiguration: Branchenmodule, die der Kunde erhält (/A10/).

Je Kunde höchstens ``MAX_BRANCH_MODULES`` Module. ``justforyou.spec`` bindet
nur diese Module in die .exe ein; alle anderen werden ausgeschlossen.
Gültige Schlüssel: die Dateinamen der Module in src/branchenmodule, z. B. mod_percent,
mod_credit, mod_mathfunctions, mod_grades, mod_it, mod_finance.

Entwicklungsbetrieb: Beim Start aus dem Quellcode (nicht als .exe) lädt das
Modulregister alle sechs Module ohne Grenze, damit beim Entwickeln jedes Modul
sichtbar ist; diese Datei muss dafür nicht geändert werden. Mit der
Umgebungsvariable ``JFY_MODULES`` lässt sich im Quellcode eine Kundenauswahl
nachstellen, dann gilt wieder die Grenze von ``MAX_BRANCH_MODULES``. In der
.exe zählt nur ``CUSTOMER_MODULES``.
"""

CUSTOMER_MODULES: tuple[str, ...] = ("mod_percent", "mod_credit", "mod_mathfunctions")
MAX_BRANCH_MODULES = 3
