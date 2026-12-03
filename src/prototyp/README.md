# GUI-Prototyp (Kundengespräch)

Klickbarer Entwurf von JustForYou nach Pflichtenheft Kap. 7.2, im Retro-Stil vom
13.11.2026. Er zeigt Oberfläche und Ablauf, nicht das fertige Programm.

## Starten

Aus dem Projektordner, mit dem `.venv` des Projekts:

    python src/prototyp/gui_prototyp.py

Der Prototyp braucht nur PyQt6. Datenbank, Passwort und die echten Module werden
nicht geladen.

## Was zu sehen ist

- **Startfenster**: alle sechs Branchenmodule als Gerät mit Wahlschalter (Prozent, Kredit,
  Mathe, Schule, IT, Finanzen; je Kunde werden später höchstens drei eingebunden),
  Grundrechner, Ergebnisliste mit Datumsüberschriften und Beispieleinträgen aus den Testfällen
- **Eingabemodul**: Parametername mit Einheit, „Parameter 2 von 3“, erlaubter Bereich,
  Bildschirmtastatur mit gesperrten Tasten (z. B. kein Komma bei der Fakultät, nur 0 und 1
  bei Binärzahlen), Fehlermeldung bei Werten außerhalb des Bereichs, Nebenrechnung, Hilfe,
  Abbrechen
- **Auswahl und Listen**: Quellsystem und Einheit als Schaltflächen, Währungen und Aktien
  als Dropdown (mehr als 6 Einträge), Notenauswertung als Liste mit „Fertig“; der Betrag
  der Währungsumrechnung übernimmt die gewählte Quellwährung als Einheit
- **Darstellung**: Schriftart, Schriftgröße (10 bis 32 pt) und Hintergrundfarbe,
  Hell/Dunkel über den Schalter im Rechnergehäuse oder das Menü „Ansicht“

## Bewusst noch offen

| Bereich | Stand im Prototyp |
|---|---|
| Berechnungen | nur „Ratenkredit · Laufzeit vorgegeben“ (/T30/), sonst „Ergebnis folgt“ |
| Finanzrechner | keine Kursabfrage, Hinweis „Kurs folgt per Live-Abfrage“ |
| Grundrechner | Eingabe des Ausdrucks, `=` / `Übern.` / `Ans` / `a/b` zeigen nur einen Hinweis |
| Nebenrechnung | Hinweis, wie sie im fertigen Programm abläuft |
| Ergebnisliste | Beispieldaten im Speicher, keine verschlüsselte Datenbank |
| Passwort | keine Abfrage beim Start, „Passwort ändern“ zeigt nur einen Hinweis |

## Dateien

- `gui_prototyp.py`: Fenster, Eingabemodul, Darstellungsdialog
- `retro_prototyp.qss`: Stylesheet, Stand 13.11.2026 (`retro.qss` aus `b027590`)
  plus Ergänzungen für den Prototyp
- `fonts/`: Siebensegment-Schrift DSEG7 für das Display (SIL Open Font License,
  siehe `DSEG-LICENSE.txt`)
