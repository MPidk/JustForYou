# JustForYou
WINDOWS - Rechnermodul

• Mergen nur in den development-Branch: Feature-Branches dürfen ausschließlich in den development-Branch zusammengeführt werden.

• Bei Merge-Konflikten Max fragen: Er managt alle Merge-Konflikte.

• Mergen auf den main-Branch: Das Mergen auf den main-Branch wird ebenfalls komplett von Max übernommen.

• Statische Codeanalyse Einrichtung:

    python -m venv .venv
    .venv\Scripts\Activate.ps1
    python -m pip install -e ".[dev]"
starten via: python -m ruff check;
typprüfung via: python -m mypy (mypy ist in den dev-Extras enthalten)

## Starten aus dem Quellcode

    python main.py

## Datenablage

Ergebnisliste und Einstellungen liegen im Benutzerprofil unter
`%APPDATA%\JustForYou` (Pflichtenheft Kap. 8):

| Datei | Inhalt |
|---|---|
| `ergebnisliste.db` | Ergebnisliste, mit SQLCipher (AES) verschlüsselt |
| `einstellungen.ini` | Einstellungen der Oberfläche (QSettings im INI-Format) |

Mit der Umgebungsvariable `JFY_DATA_DIR` lässt sich ein anderer Ordner wählen,
z. B. zum Testen:

    $env:JFY_DATA_DIR = "$env:TEMP\jfy-test"
    python main.py

Zu jeder Berechnung speichert die Ergebnisliste neben Aufgabe und Ergebnistext
die beschrifteten Einzelwerte (Spalte `ITEMS`, z. B. Rate, Schlussrate und
Zinsen gesamt) und bei Rechnungen eines Branchenmoduls die Eingaben (Spalte
`INPUTS`: Modul, Funktion, Modus, Eingabewerte). Ältere Ergebnislisten ohne
diese Spalten werden beim Öffnen automatisch ergänzt; ihre bisherigen Einträge
bleiben erhalten.

Ein Klick auf eine Modulrechnung in der Ergebnisliste öffnet ein Menü:
„Rechnung bearbeiten“ springt in das Modul (im Modus der Rechnung), die
früheren Eingaben stehen in den Feldern und werden mit „Weiter“ bestätigt oder
überschrieben. Darunter lässt sich wie bisher ein einzelner Wert in das gerade
gewählte Eingabefeld (oder ins Rechenfeld) übernehmen. Fehlt das Modul in der
Ausgabe, verhält sich der Eintrag wie vorher (nur Wert übernehmen).

Die frühere Datei `src/database/database_encr.db` wurde nicht mehr verwendet und ist
aus dem Repository entfernt; `*.db` steht in `.gitignore`. Wer sie lokal noch hat,
kann sie löschen.

## Erster Start

JustForYou startet ohne Passwortabfrage. Die Ergebnisliste (rechte Spalte)
zeigt ein Schloss mit Passwortfeld darunter. Gibt es noch keine Ergebnisliste,
wird dort ein neues Passwort festgelegt (mindestens 4 Zeichen, mit
Wiederholung) und die verschlüsselte Ergebnisliste angelegt; danach wird sie an
derselben Stelle mit diesem Passwort entsperrt. Berechnungen vor dem
Entsperren werden vorgemerkt und beim Entsperren gespeichert. Ab der dritten
falschen Eingabe folgt vor jedem weiteren Versuch eine Wartezeit (30 Sekunden,
1 Minute, danach je 5 Minuten, `DECRYPT_WAIT_SECONDS` in `config.py`); sie gilt
auch nach einem Neustart weiter. Gelöscht wird nichts. Ändern lässt sich das
Passwort nicht.

Bei einer Auslieferung legt der Endkunde kein Passwort fest: Unser Kunde hat es
im Konfigurator gesetzt, es steht nur als Hash in `lieferung.json` (siehe
unten). Beim ersten Start wird an derselben Stelle dieses Passwort eingegeben;
passt es, wird die Ergebnisliste damit angelegt.

## Modulauswahl (höchstens 3 Branchenmodule je Kunde)

Welche Branchenmodule ein Kunde erhält, legt die Lieferung fest: Die .exe
enthält keine Branchenmodule, ausgeliefert werden nur die gewählten als
einzelne Dateien im Ordner `branchenmodule` neben der .exe (Auswahl in
`lieferung.json`, siehe unten). Nicht gewählte Module sind beim Endkunden gar
nicht vorhanden.

Mögliche Module: `mod_percent`, `mod_credit`, `mod_mathfunctions`, `mod_grades`,
`mod_it`, `mod_finance`. Je Kunde sind höchstens drei Module erlaubt; mehr
Module oder unbekannte Namen führen zu einer Fehlermeldung. Beim Start wird
jedes gewählte Modul mit einer Beispielrechnung geprüft und nur geladen, wenn
es vorhanden ist und richtig rechnet. Fremde Module werden nicht nachgeladen.
Fehlt ein gewähltes Modul oder ist es fehlerhaft, nennt ein Hinweisfenster beim
Start Modul und Grund; das Programm läuft mit den übrigen Modulen weiter.

| Start | Geladene Module | Grenze |
|---|---|---|
| `JustForYou.exe` mit `lieferung.json` | die Module der Lieferung (`JFY_MODULES` wird ignoriert) | 3 |
| `JustForYou.exe` ohne `lieferung.json` | die Moduldateien im Ordner `branchenmodule` daneben | 3 |
| `python main.py` | alle sechs Module in fester Reihenfolge (Entwicklungsbetrieb) | keine |
| `python main.py` mit `JFY_MODULES` | die Module aus `JFY_MODULES` (simulierte Kundenauswahl) | 3 |

Aus dem Quellcode sind immer alle Module sichtbar. Eine Kundenauswahl lässt sich so
ausprobieren:

    $env:JFY_MODULES = "mod_grades,mod_it,mod_finance"
    python main.py
    Remove-Item Env:JFY_MODULES

`python main.py --register-modules` prüft entsprechend alle sechs Module bzw.
die Auswahl aus `JFY_MODULES`.

## Lieferkonfiguration (`lieferung.json`)

Liegt neben der .exe eine `lieferung.json`, bestimmt sie, was der Endkunde
erhält: Branchenmodule (1 bis 3), Farbschemata (1 bis 4) und das Passwort der
Ergebnisliste (nur als PBKDF2-SHA256-Hash mit Salz). Ohne Datei verhält sich das Programm wie oben beschrieben.
Eine fehlerhafte Datei meldet der Start und beendet das Programm.

    {
      "format": 1,
      "modules": ["mod_percent", "mod_credit"],
      "color_schemes": ["orange", "blau"],
      "password": {"algorithm": "pbkdf2_sha256", "iterations": 600000,
                   "salt": "<hex>", "hash": "<hex>"}
    }

Eigene Farbschemata aus dem Konfigurator (Reiter „Benutzerdefiniert“, vier freie
RGB-Farben) stehen zusätzlich mit allen Farben unter `custom_schemes`; ihre Schlüssel
beginnen mit `eigen_` und zählen in `color_schemes` wie Vorlagen.

Aus dem Quellcode lässt sich eine Lieferung mit `JFY_LIEFERUNG` nachstellen
(Pfad zur Datei). Eine solche Datei erzeugt z. B.:

    python -c "import sys; sys.path.insert(0, 'src'); from pathlib import Path; from auslieferung.delivery import Delivery, hash_password, save_delivery; save_delivery(Delivery(('mod_percent',), ('blau', 'orange'), hash_password('Test-1234')), Path('lieferung.json'))"
    $env:JFY_LIEFERUNG = "lieferung.json"
    python main.py
    Remove-Item Env:JFY_LIEFERUNG

## Architektur

Aufbau, Schichten und bewusste Abweichungen vom Pflichtenheft stehen in
`docs/architektur.md`.

## Neues Branchenmodul hinzufügen

Ein neues Modul braucht genau eine Datei `src/branchenmodule/mod_<name>.py`:

1. Eine Klasse von `BranchModule` mit `key = "mod_<name>"` (gleich dem
   Dateinamen), `title` (Name im Startfenster), `history_name` (Name in der
   Ergebnisliste, ohne Angabe der Titel) und `order` (Position in der
   Modulleiste im Entwicklungsbetrieb).
2. `functions()` liefert die `BranchFunction`s. Jede Funktion ohne
   Netzwerkzugriff bekommt ein `example=((eingaben), erwartet)`, z. B.
   `example=((200, 19), 238)`; bei einer Auswahl ist die Eingabe der Index.
3. Eine Funktion `branch_module()`, die das Modul zurückgibt.

Das Modulregister findet die Datei selbst und prüft beim Start jedes Beispiel.
Ein Modul ohne Beispiel, mit falschem `key` oder falschem Ergebnis gilt als
fehlerhaft und wird nicht geladen. Hauptfenster und Ergebnisliste brauchen keine
Änderung. Liefert eine Funktion eine Zeitreihe (`FunctionResult.series`,
`shows_series=True`), zeigt die Modulseite automatisch ein Verlaufsdiagramm.

## .exe bauen

    python -m pip install -e ".[build]"
    pyinstaller justforyou.spec

Das Ergebnis in `dist`:

- `JustForYou` mit `JustForYou.exe` und den Bibliotheken, aber **ohne**
  Branchenmodule (die Basis für jeden Kunden),
- `branchenmodule` mit allen sechs Modulen als `.pyc` (Modulpool).

Für einen Kunden kommen nur die gewählten Moduldateien aus dem Pool in den
Ordner `JustForYou\branchenmodule`, dazu `lieferung.json`. Das übernimmt der
Konfigurator (siehe unten). Die `.pyc` passen nur zu der Python-Version, mit der gebaut
wurde, deshalb stammen Basis und Pool immer aus demselben Build.

Nach dem Kopieren auf den Zielrechner einmal die Module prüfen lassen:

    $p = Start-Process dist\JustForYou\JustForYou.exe -ArgumentList "--register-modules" -Wait -PassThru
    $p.ExitCode

Exit-Code 0 bedeutet: alle gewählten Module sind vorhanden und rechnen richtig.
Das Ergebnis steht zusätzlich in `modules.db` neben der .exe. Diese Datei ist nur
ein Protokoll, sie schaltet keine Module frei.

## Konfigurator (Installer für einen Endkunden)

Der Konfigurator ist das Programm für unseren Kunden. Er wählt darin 1 bis 3
Branchenmodule, 1 bis 4 Farbschemata (das zuerst angeklickte ist beim
Endkunden das Start-Schema) und das Passwort der Ergebnisliste (zweimal
eingeben). „Installer erstellen“ baut mit NSIS einen Installer, der nur diese
Module enthält, das Passwort nur als Hash. Installiert wird ohne
Administratorrechte nach `%LOCALAPPDATA%\Programs\JustForYou`, mit Verknüpfung
auf dem Desktop und im Startmenü und einem Eintrag unter „Apps“ zum
Deinstallieren. Die Ergebnisliste in `%APPDATA%\JustForYou` bleibt beim
Deinstallieren erhalten.

Ausgeliefert wird der Konfigurator als **eine** Datei
`JustForYou-Konfigurator.exe`. Sie bringt Basis, Modulpool und NSIS mit; unser
Kunde braucht weder Python noch NSIS. Beim Erstellen zeigt ein Balken den
Fortschritt (Zusammenstellen, Packen, Komprimieren, etwa eine Minute); beim
Endkunden zeigt die Installationsseite einen Balken und den aktuellen Schritt. Läuft
JustForYou noch, bitten Installer und Deinstaller zuerst, das Programm zu schließen.

    pyinstaller justforyou.spec
    $env:JFY_NSIS_DIR = "<Ordner mit makensis.exe>"
    pyinstaller konfigurator.spec

Ergebnis: `dist\JustForYou-Konfigurator.exe`. Zum Entwickeln geht auch
`python konfigurator_main.py`; dann nutzt er den Build-Ordner `dist` und NSIS
über `JFY_MAKENSIS`, den Suchpfad oder die Auswahl im Fenster.
Getestet wird der Installer ohne Bildschirm so:

    JustForYou-Setup.exe /S /D=C:\Pfad\zum\Ziel

## Tests und Coverage

    python -m pytest
    python -m pytest --cov

Unit-Tests gibt es nur für die Rechenlogik: Grundrechner, Branchenmodule und die
Eingabeprüfung `eingabemodul/input_values.py`. `--cov` misst genau diese Module (Liste in
`pyproject.toml`) und bricht unter 80 % Abdeckung ab (/Q30/).
