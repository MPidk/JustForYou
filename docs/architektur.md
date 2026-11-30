# Architektur und Entscheidungen

Dieses Dokument hält fest, wie JustForYou aufgebaut ist und wo und warum wir bewusst
vom Pflichtenheft (v0.2, Kap. 9) abweichen. Es ergänzt das Pflichtenheft v0.3.

## Schichten

```
mainwindow/        Startfenster (Qt)            ─┐
eingabemodul/      Eingabefeld, Nebenrechnung (Qt) │  Oberfläche
db_encryption/     Schloss vor der Ergebnisliste (Qt)─┘
auslieferung/      Farbschemata, Lieferkonfig.    ─┐
modulregister/     welche Module geladen werden    │
database/          Ablage, Ergebnisliste (SQL)     │  ohne Qt
branchenmodule/    die sechs Fachmodule            │
grundrechner/      Modulvertrag, Grundrechner      ─┘
```

Regel: Die unteren fünf Pakete importieren kein PyQt6. Rechnen, Prüfen und Speichern
lassen sich so ohne Oberfläche testen; die Oberfläche zeigt nur an und reicht Eingaben weiter.

## Entscheidungen

### 1. Module als Dateien neben der .exe statt Entry-Points
*Abweichung von Kap. 9 (Entry-Points `jfy.branchenmodule`).*

`justforyou.spec` baut eine Basis-.exe **ohne** Branchenmodule und legt alle Module als
`.pyc` in einen Modulpool (`dist/branchenmodule`). Ein Kunde erhält nur die gewählten
Moduldateien (höchstens drei, /A10/) im Ordner `branchenmodule` neben der .exe; die
Auswahl steht in `lieferung.json` (Entscheidung 12). In der .exe gilt als vorhanden, was
in diesem Ordner liegt, und nur die gewählten davon werden geladen. **Grund:** Entry-Points
brauchen Paket-Metadaten, die in einer PyInstaller-.exe nicht zuverlässig vorhanden sind.
Mit einer Basis für alle Kunden muss nicht je Kunde gebaut werden (beim Kunden gibt es
keinen Compiler), und nicht gekaufte Module sind gar nicht ausgeliefert statt nur
gesperrt. Die Abhängigkeiten der Module aus der Standardbibliothek nimmt die Spezifikation
trotzdem in die .exe auf (`hiddenimports` aus den Importen der Moduldateien).

### 2. `BranchFunction` als Datenklasse
*Abweichung von Kap. 9.2 (Unterklassen von „Funktion“).*

Eine Funktion eines Moduls ist eine `BranchFunction` (Datenklasse in
`grundrechner/mod_calcbase.py`): Titel, Beschreibung, Hilfetext, Parameter, eine
`compute`-Funktion und ein Rechenbeispiel. **Grund:** Funktionen unterscheiden sich nur
in diesen Daten. Jedes Modul braucht so weniger Code, und das Eingabemodul kann jede
Funktion gleich behandeln.

### 3. Decimal im Modulvertrag (/M110/)
Alle Werte im Vertrag sind `Decimal`: Eingaben, `ParameterDef.minimum/maximum`,
`FunctionResult.value`, `ResultItem.value`. Auch der Grundrechner rechnet mit `Decimal`.
`float` gibt es nur noch für Anzeige und Diagramm. **Grund:** Mit `float` rundete z. B.
19 % von 526,55 auf 100,044 statt 100,045. Die Ergebnisliste speichert Einzelwerte
deshalb als Text (`"1054.99"`).

### 4. Ein neues Modul ist eine Datei
Das Modulregister findet jede Datei `branchenmodule/mod_*.py` selbst; in der .exe gelten
genau die eingebauten Module. Jedes Modul bringt Titel, Namen für die Ergebnisliste
(`history_name`) und Reihenfolge (`order`) mit. Geprüft wird es generisch:
- Der Schlüssel muss dem Dateinamen entsprechen.
- Jedes `example` seiner Funktionen muss stimmen, und mindestens eines muss es geben.

In der Ergebnisliste wird der Bereich über seinen Namen in `REF_BRANCHES` gefunden oder
neu angelegt. Bestehende Datenbanken behalten ihre IDs. Liefert eine Funktion eine
Zeitreihe (`FunctionResult.series`), zeigt die Modulseite automatisch ein
Verlaufsdiagramm. Anleitung: README, Abschnitt „Neues Branchenmodul hinzufügen“.

### 5. Ergebnisliste als Klasse
`database/result_list.py` (`ResultList`) ist die Soll-Klasse „Ergebnisliste“. Sie
speichert mit Zeitstempel (/M20/), liest die neuesten Einträge zuerst und merkt sich
Einträge vor, solange die Liste gesperrt ist. Nur sie enthält SQL zur Ergebnisliste.
Das Schloss davor (`db_encryption/history_lock.py`) setzt nach drei falschen
Passwörtern eine Wartezeit (30 s, 1 min, danach je 5 min), die auch einen Neustart
überdauert; gelöscht wird nichts.

### 6. Hauptfenster in Teilen
`mainwindow/mainwindow.py` setzt das Fenster aus drei Teilen zusammen, die sich einen
typisierten Zustand teilen (`base.py`):

| Teil | Datei | Aufgabe |
|---|---|---|
| `CalculatorMixin` | `calculator.py` | Grundrechner, Anzeige, Tastengröße |
| `HistoryMixin` | `history_column.py` | Ergebnisliste in der rechten Spalte |
| `ModuleAreaMixin` | `module_area.py` | Modulseiten, Eingabemodul, Ergebnistabelle |

Ruft ein Teil eine Methode eines anderen auf (z. B. die Ergebnisliste `_set_input` des
Grundrechners), steht sie mit Typ in `MainwindowBase` (`raise NotImplementedError`); so ist der
Vertrag zwischen den Teilen sichtbar, mypy prüft ihn, und `tests/test_mixin_vertrag.py` prüft, dass
jede deklarierte Methode umgesetzt ist. Das Eingabefeld macht es mit `PanelBase` genauso.
Mittelfristig können die Teile eigene Widgets mit Signalen werden (Komposition).
Die Tasten-Slots (`on_btn_calc_*_clicked`) stehen in `Mainwindow` selbst, weil
`uic.loadUi` sie über `connectSlotsByName` verbindet. Ziel: keine Datei über etwa
1000 Zeilen.

### 7. Oberfläche aus .ui-Dateien
Fenster und Dialoge mit festem Aufbau stehen als Qt-Designer-Datei im Ordner `ui/` ihres
Pakets und werden mit `uic.loadUi` geladen: Hauptfenster, Schloss vor der Ergebnisliste,
Darstellungsdialog und Nebenrechnung. Im Code bleibt nur, was aus Daten entsteht (Tasten aus
`KEYPAD`, Schaltflächen-Raster `ButtonGrid`), dazu die Verbindungen und die Logik. Das
Eingabefeld baut sich aus der jeweiligen Funktion auf und bleibt deshalb Code; es ist wie das
Hauptfenster in Teile gegliedert (`input_panel.py` Ablauf, `input_layout.py` Aufbau,
`input_keys.py` Tastatur, `input_values.py` Zahlen ohne Qt).
Widgets aus einer .ui-Datei, die der Code anspricht, stehen mit Typ in der Klasse, die sie lädt
(beim Hauptfenster in `MainwindowBase`). `tests/test_ui_widgets.py` prüft, dass jedes benutzte
Widget annotiert ist, in der .ui-Datei mit genau dieser Klasse vorkommt und nach `loadUi` diesen
Typ hat. Wer ein Widget im Designer umbenennt oder austauscht, merkt es so sofort im Test.

### 8. Typprüfung
`mypy` läuft mit `strict = true` für alle Dateien. Für die Oberfläche gilt eine Lockerung: Die
Stubs von PyQt6 ab 6.12 enthalten einen Syntaxfehler, der mypy ganz stoppt; deshalb steht
`follow_imports = "skip"` für PyQt6 in `pyproject.toml`. Qt-Klassen sind für mypy daher `Any`,
und für `mainwindow`, `eingabemodul` und `db_encryption` sind nur die Prüfungen abgeschaltet, die
daraus zwangsläufig folgen (Unterklassen von `Any`, Rückgaben von Qt-Werten, `@pyqtSlot`). Alle
Funktionen sind typisiert. `ruff` prüft zusätzlich die Docstrings nach Google-Konvention (Tests
ausgenommen).

### 9. Eigene Rechenverfahren (/M140/)
Branchenmodule und Grundrechner nutzen keine Rechenbibliothek (`math`, `statistics` …).
Grundlage ist der Zahlentyp `Decimal` mit seinen vier Grundrechenarten und dem Runden. Die
Mathematischen Funktionen setzen alles selbst um: Fakultät, Quadratwurzel (Heron), Potenz mit
ganzzahligem Exponenten (Quadrieren und Multiplizieren) und mit gebrochenem Exponenten über eigene
Reihen für Logarithmus (atanh-Reihe) und Exponentialfunktion (Taylor-Reihe), Primzahlen (Sieb des
Eratosthenes). `tests/test_architektur.py` prüft automatisch, dass in diesen Paketen keine
Rechenbibliothek importiert wird und die unteren Schichten kein PyQt6 kennen.

### 10. Auswahl per Suche (Aktien)
Ein Parameter kann statt fester `choices` eine Suchfunktion haben (`ParameterDef.search`). Der
Finanzrechner sucht so Aktien bei Yahoo Finance; Kurse gibt es in Euro (über den EZB-Kurs) oder
in der Handelswährung. Der Wert bleibt ein `Decimal` (Entscheidung 3): `encode_code` verschlüsselt
das Kürzel (z. B. `AAPL`) verlustfrei als ganze Zahl, `decode_code` macht es wieder zum Text.
**Grund:** So bleiben Prüfen, „Zurück“, Nebenrechnung und Ergebnisliste unverändert, und der
Vertrag braucht keinen zweiten Werttyp.

Im Eingabefeld ist jede lange Auswahl eine Liste, in die man direkt tippt (`input_select.py`):
Bei festen Listen (30 Währungen) zeigt sie sofort die passenden Einträge, bei einer Suche fragt
sie nach einer kurzen Tipp-Pause im Thread-Pool an. Antworten auf veraltete Suchtexte werden
verworfen, Treffer zwischengespeichert, und die Liste hat höchstens 50 Einträge, damit das
Aufklappen schnell bleibt und die Oberfläche nie auf das Netz wartet.

### 11. Farbschemata statt freier Hintergrundfarbe
*Abweichung von Kap. 7.2 (Hintergrundfarbe frei wählbar).*
Für die Auslieferung legt unser Kunde fest, welche Farbschemata seine Endkunden wählen dürfen
(1 bis 4). Ein Farbschema (`auslieferung/schemes.py`, ohne Qt, damit es auch der Konfigurator
nutzt) bestimmt für Dunkel und Hell je Fensterhintergrund und Akzentfarbe. Alle Abstufungen des
Akzents (Verlauf und Hover der Tasten, Rand, lesbare Schrift auf Hell) leitet `key_colors` nach den
Anteilen des ursprünglichen Orange ab; `ui/retro.qss` enthält dafür nur Platzhalter (`@KEY@`,
`@LIGHT_KEY@` …), die `theme.stylesheet` füllt. Der Darstellungsdialog bietet eine Auswahlliste der
freigegebenen Schemata statt des Farbdialogs; Hell/Dunkel wechselt nur die Hälfte des Schemas. Das
Hauptfenster bekommt die freigegebenen Schlüssel über `Mainwindow(..., schemes=...)`; ohne Angabe
(Entwicklung) stehen alle zur Wahl. Im Konfigurator kann unser Kunde zusätzlich eigene Schemata aus vier freien RGB-Farben
anlegen (Reiter „Benutzerdefiniert“, `custom_scheme`: Akzent im Dunkel-Modus mit Kontrast
mindestens 3); sie stehen mit allen Farben in `lieferung.json` (`custom_schemes`).
Standard ist das erste freigegebene Schema, ohne Lieferung
„Orange“, das wie bisher aussieht.

### 12. Lieferkonfiguration und vorgegebenes Passwort
*Abweichung von Kap. 7.2 (Passwort legt der Endnutzer beim ersten Start fest).*
Was ein Endkunde erhält, steht in `lieferung.json` neben der .exe (`auslieferung/delivery.py`,
ohne Qt): Branchenmodule (1 bis 3), Farbschemata (1 bis 4) und das Passwort der Ergebnisliste.
Das Passwort setzt unser Kunde im Konfigurator; in der Datei steht nur ein PBKDF2-SHA256-Hash
(600 000 Iterationen, 16 Byte Zufallssalz), verglichen wird in konstanter Zeit. Das Schloss
(`HistoryLock(password=...)`) prüft die Eingabe gegen den Hash und legt beim ersten passenden
Passwort die verschlüsselte Ergebnisliste damit an; eigene Passwörter sind nicht möglich, die
Wartezeiten nach Fehlversuchen gelten weiter. `main.py` liest die Datei und reicht Module,
Schemata und Hash weiter; ohne Datei (Quellcode, ältere .exe) bleibt alles wie bisher.
`JFY_LIEFERUNG` stellt eine Lieferung im Quellcode nach.

### 13. Konfigurator baut Installer mit NSIS
Unser Kunde bekommt ein Klickprogramm (`src/konfigurator`, Oberfläche aus `ui/configurator.ui`)
statt fertiger Installer je Endkunde. Es kopiert die Basis aus `dist/JustForYou`, nur die gewählten
`.pyc` aus dem Modulpool und `lieferung.json` in einen temporären Arbeitsordner und baut daraus
mit `makensis` und der Vorlage `ui/installer.nsi` den Installer (`konfigurator/build.py`, ohne Qt).
**Grund:** Beim Kunden gibt es keinen Compiler und kein Python; NSIS braucht nur `makensis.exe`
und baut einen Installer in etwa einer Minute. Der Installer arbeitet nur für den angemeldeten
Benutzer (`RequestExecutionLevel user`, `%LOCALAPPDATA%\Programs`), prüft nach dem Kopieren die
Module mit `--register-modules` und löscht beim Deinstallieren nur die eigenen Dateien, nicht den
ganzen Zielordner und nicht die Ergebnisliste. Ausgeliefert wird der Konfigurator als eine
Datei (`konfigurator.spec`, PyInstaller-onefile), die Basis, Modulpool und NSIS enthält; NSIS
erzeugt den Installer immer in einem lokalen Temp-Ordner, erst danach wird er an das Ziel
kopiert (Pfade mit `$`, z. B. Netzwerkfreigaben, gehen unverändert ins Skript).

### 14. Rechnung aus der Ergebnisliste bearbeiten
Zu jeder Rechnung eines Branchenmoduls speichert die Ergebnisliste in der Spalte `INPUTS`, womit
gerechnet wurde: Modulschlüssel, Funktionsschlüssel, Modus und die Eingabewerte als exakter Text
(`CalculationInputs` in `database/storage.py`). Ein Klick auf den Eintrag bietet „Rechnung
bearbeiten“ an: Das Modul startet die Funktion erneut, und die Werte werden dem Eingabemodul als
Vorschläge übergeben (`InputPanel.start(..., proposals)`), genau wie nach „Zurück“.
**Grund:** Geprüft wird weiter nur im Eingabemodul („Weiter“), und Auswahl, Suche und Listen
funktionieren ohne Sonderfall. Gespeichert werden Schlüssel statt Titel, damit der Eintrag ein
Umbenennen übersteht; fehlt das Modul in einer Ausgabe, bleibt nur das Übernehmen einzelner Werte.
