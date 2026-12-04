"""
Build-Konfiguration: Höchstzahl der Branchenmodule je Kunde (/A10/).

Welche Module ein Kunde erhält, steht nicht mehr im Build: Die .exe enthält
keine Branchenmodule, ausgeliefert werden nur die gewählten als einzelne
Dateien neben der .exe (Auswahl in ``lieferung.json``). Gültige Schlüssel: die
Dateinamen der Module in src/branchenmodule, z. B. mod_percent, mod_credit,
mod_mathfunctions, mod_grades, mod_it, mod_finance.

Entwicklungsbetrieb: Beim Start aus dem Quellcode (nicht als .exe) lädt das
Modulregister alle sechs Module ohne Grenze. Mit der Umgebungsvariable
``JFY_MODULES`` lässt sich im Quellcode eine Kundenauswahl nachstellen, dann gilt
wieder die Grenze von ``MAX_BRANCH_MODULES``.
"""

MAX_BRANCH_MODULES = 3
