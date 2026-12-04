# Testideen (Erinnerung, noch nicht umgesetzt)

Sammlung für später. Die Abnahmefälle /T10/–/T90/ aus dem Pflichtenheft sind
größtenteils schon automatisiert; hier stehen die Ideen, die darüber hinausgehen
oder die nach der Überarbeitung (Eingabe im Rechner, Darstellung, Ergebnisliste)
neu dazukommen. Jede Zeile: Was wird gemacht → was wird erwartet.

## Grundrechner
- Punkt vor Strich mit Klammern über 10 Ebenen → richtiges Ergebnis, keine Rekursionsfehler.
- Vorzeichen direkt nach Operator (`3×−2`) und nach öffnender Klammer → erlaubt; doppelte Operatoren (`3×+×2`) → Meldung.
- Bruch `a/b` gemischt mit Division (`3÷1/8`) → 24; Nenner 0 → Meldung, kein Eintrag.
- Ans nach sehr kleinem/großem Ergebnis (1E-10, 1E+20) → Weiterrechnen ohne Fehler.
- Bruch/Dezimal-Umschalter mehrfach drücken → genau ein Eintrag in der Ergebnisliste.
- √, !, ^ eintippen → verständliche Meldung mit Hinweis auf das Mathe-Modul.

## Eingabemodul (im Rechner eingebettet)
- Modulfunktion starten → Eingabe erscheint im Rechner-Widget, kein eigenes Fenster.
- Parameter mit Definitionsbereich: Wert außerhalb → Meldung mit Bereich, Feld bleibt zur Neueingabe.
- Gesperrte Tasten: Komma bei ganzzahligen Parametern, ± bei nicht-negativen, Ziffern 2–9 bei Binärzahl → Bildschirm- und physische Tastatur gesperrt.
- Abbrechen mitten in der Eingabe → zurück zum Grundrechner, kein Eintrag (/T80/).
- Hilfe → Berechnungsweg der Funktion plus aktueller Wertebereich.
- Lange Auswahllisten (Währungen, Einheiten) → Dropdown zum Tippen; kurze (Zahlensystem) → Schaltflächen.
- Aktie: Tippen sucht nach kurzer Pause im Hintergrund; Netz aus → Meldung unter der Liste, kein Absturz; schnelles Weitertippen zeigt nur Treffer zum aktuellen Text.
- Große Schrift (24 pt, 32 pt) → keine abgeschnittenen Schaltflächentexte.

## Übernahme aus der Ergebnisliste
- Während einer Parametereingabe auf einen Eintrag mit einem Wert klicken → Wert steht im Feld, geprüft wird erst mit „Weiter“.
- Eintrag mit mehreren Werten (z. B. Kredit: Rate, Schlussrate, Zinsen) → Auswahl, welcher Wert übernommen wird.
- Wert passt nicht zum Parameter (Kommazahl bei Laufzeit) → Meldung, keine Übernahme.
- Klick auf einen Eintrag ohne laufende Eingabe → Grundrechner-Ausdruck wird geladen bzw. Wert ins Rechenfeld übernommen.
- Alte Einträge ohne gespeicherte Einzelwerte → reiner Zahlenwert wird trotzdem erkannt.
- Klick auf eine Modulrechnung → Menü mit „Rechnung bearbeiten“ und den einzelnen Werten.
- „Rechnung bearbeiten“ → Modul (im Modus der Rechnung) wird gezeigt, die früheren Eingaben stehen in den Feldern bzw. sind vorgewählt; mit „Weiter“ entsteht ein neuer Eintrag, der alte bleibt.
- „Rechnung bearbeiten“ während einer anderen Eingabe → die laufende Eingabe wird verworfen.
- Modul fehlt in der Ausgabe oder Eintrag ist älter → kein „Rechnung bearbeiten“, nur Wert übernehmen.

## Nebenrechnung
- Nebenrechnung öffnen → eigenes Fenster; jede gültige Rechnung erscheint mit „NR:“ in der Ergebnisliste.
- Übernehmen → Wert im Parameterfeld; Verwerfen → Feld unverändert, NR-Eintrag bleibt.
- Ungültiger Ausdruck in der Nebenrechnung → kein Eintrag.

## Branchenmodule
- Prozent: alle sechs Funktionen inkl. Grenzfälle (Prozentsatz 0 %, % weg = 100 %, Grundwert 0 bei % Satz → Meldung).
- Kredit /F310/: Zinssatz 0 % → Rate = Kreditbetrag / Laufzeit; Rundungsausgleich über die Schlussrate.
- Kredit /F320/: Rate kleiner oder gleich Monatszins → Meldung „wird nie getilgt“; Rückrechnung aus /F310/-Rate ergibt dieselbe Laufzeit.
- Mathe: 170! darstellbar, 171! → Meldung; Primzahlen bis 10⁶ in < 2 s (/L30/); Potenz mit negativer Basis und gebrochenem Exponenten → Meldung.
- Noten: Liste „1, 2, 2, 3“ → wie Einzeleingabe; Liste mit ungültigem Eintrag („1, 7“) → Meldung nennt „7“; Rundung bei x,5 (Noten und Punkte).
- Noten-Modus umschalten, Programm neu starten → Modus bleibt erhalten.
- IT Zahlensysteme: 0, größte erlaubte Zahl, Binär-/Ternär-/Oktaleingabe → alle vier Darstellungen richtig beschriftet.
- IT Datenmengen: Bit-Eingabe, TiB-Eingabe → jede Einheit eindeutig beschriftet, Tausenderpunkte.
- Finanzen: Netz aus / Zeitüberschreitung 5 s → Meldung, kein Eintrag (/L100/); gleiche Quell- und Zielwährung ohne Netzzugriff.

## Ergebnisdarstellung
- Ergebnis mit mehreren Werten (Zahlensysteme, Datenmengen, Kredit) → übersichtliche Tabelle „Bezeichnung | Wert“ statt gequetschter Anzeige.
- Ergebnis mit einem Wert → wie bisher groß in der Anzeige.

## Darstellung
- Schriftart/Größe/Farbschema im Dialog ändern → nur die Vorschau ändert sich, die App erst nach „Übernehmen“.
- Abbrechen → App unverändert; Zurücksetzen → Standardwerte in der Vorschau.
- 24 pt übernehmen → alle offenen Fenster sofort in 24 pt (/T90/), nach Neustart erhalten.
- Jedes Farbschema in Hell und Dunkel → Text, Akzentschrift und Tastenbeschriftung lesbar (Kontrast).
- Nur freigegebene Farbschemata (höchstens 4) in der Auswahl; Hell/Dunkel behält das gewählte Schema.

## Fenster und Layout
- Spaltenbreiten (Module, Rechner, Ergebnisliste) mit der Maus ändern → bleibt nach Neustart erhalten.
- Minimale Fenstergröße 1366 × 768 → nichts abgeschnitten.

## Ergebnisliste und Datenbank
- Tageswechsel → neue Datumsüberschrift (/T70/).
- Rechnen, Neustart, Passwort → identische Liste inkl. Einzelwerten (/T71/).
- Falsches Passwort → Meldung, Liste unverändert (/T72/); Verhalten nach mehreren Fehlversuchen (auch über Neustarts hinweg).
- Bestehende Datenbank ohne Spalte für Einzelwerte → wird beim Öffnen ergänzt, alte Einträge bleiben lesbar.
- Ergebnisliste löschen → Sicherheitsabfrage, danach leer.
- ≥ 10.000 Einträge → Liste bleibt flüssig (/L60/).

## Modulauswahl und Auslieferung
- Start aus dem Quellcode → alle sechs Module sichtbar.
- `JFY_MODULES` mit 4 Modulen → klare Fehlermeldung (Grenze 3).
- .exe aus `justforyou.spec` → enthält keine Branchenmodule, `dist\branchenmodule` alle sechs als `.pyc`.
- Zwei `.pyc` aus dem Pool in `JustForYou\branchenmodule` plus `lieferung.json` → `JustForYou.exe --register-modules` → Exit 0, `modules.db` mit zwei aktiven Modulen; ein in `lieferung.json` gewähltes, aber nicht ausgeliefertes Modul → Status „fehlt“, Exit 1.
- `modules.db` löschen oder ändern → schaltet keine zusätzlichen Module frei.
- Konfigurator: 3 Module angehakt → übrige gesperrt; 4 Schemata → übrige gesperrt; Passwörter verschieden → Meldung, kein Installer.
- Konfigurator-.exe auf einem Rechner ohne Python/NSIS → Installer entsteht; Speicherort auf einer Netzwerkfreigabe mit `$` (z. B. umgeleiteter Desktop) → Installer liegt dort; Fortschrittsbalken läuft bis 100 %.
- Installer aus dem Konfigurator mit `/S /D=<Ziel>` → nur die gewählten Module im Ziel, `modules.db` alle aktiv, Eintrag unter „Apps“; Deinstallieren → Ziel leer, Eintrag weg, Ergebnisliste bleibt.
- Programmstart der .exe < 5 s (/L50/).
