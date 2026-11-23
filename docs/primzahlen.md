# Primzahlberechnung am Code erklärt

Die Funktion „Primzahlen“ im Modul Mathematische Funktionen findet alle
Primzahlen zwischen einer Unter- und einer Obergrenze (höchstens 1.000.000).
Der Code steht in `src/branchenmodule/mod_mathfunctions.py`.

## Der Code

```python
def primes_between(lower: int, upper: int) -> list[int]:
    if upper < 2:                                            # (1)
        return []
    sieve = bytearray([1]) * (upper + 1)                     # (2)
    sieve[0] = sieve[1] = 0
    candidate = 2
    while candidate * candidate <= upper:                    # (3)
        if sieve[candidate]:                                 # (4)
            multiples = range(candidate * candidate, upper + 1, candidate)
            sieve[multiples.start:multiples.stop:multiples.step] = bytes(len(multiples))  # (5)
        candidate += 1
    return [number for number in range(max(lower, 2), upper + 1) if sieve[number]]  # (6)
```

Die Nummern sind nur für diese Erklärung ergänzt; im Programm stehen sie nicht.

## Schritt für Schritt

1. **Keine Primzahl unter 2.** Liegt die Obergrenze unter 2, gibt es nichts
   zu suchen.
2. **Das Sieb anlegen.** `sieve` ist eine Reihe aus Bytes, eins für jede Zahl
   von 0 bis zur Obergrenze. `1` heißt „ist noch Kandidat“, `0` heißt
   „gestrichen“. Am Anfang ist alles `1`; nur 0 und 1 werden sofort gestrichen,
   weil sie keine Primzahlen sind.
3. **Nur bis zur Wurzel suchen.** Jede zusammengesetzte Zahl n hat einen
   Teiler, der höchstens √n ist (z. B. 91 = 7 · 13, und 7 ≤ √91 ≈ 9,5). Wenn
   `candidate · candidate` größer als die Obergrenze ist, sind deshalb alle
   zusammengesetzten Zahlen schon gestrichen, und die Schleife hört auf.
4. **Ist die Zahl noch nicht gestrichen, ist sie eine Primzahl.** Kein
   kleinerer Faktor hat sie gestrichen, also hat sie keinen Teiler außer 1 und
   sich selbst.
5. **Ihre Vielfachen streichen.** `range(start, stop, schritt)` beschreibt die
   Vielfachen, z. B. für 3 die Zahlen 9, 12, 15 … Diese Stellen im Sieb werden in
   einem Schritt mit Nullbytes überschrieben. Begonnen wird beim Quadrat
   (`candidate · candidate`), weil kleinere Vielfache wie 2 · 3 = 6 schon beim
   kleineren Faktor 2 gestrichen wurden.
6. **Übrig bleiben die Primzahlen.** Zurückgegeben werden alle Zahlen ab der
   Untergrenze (mindestens 2), deren Byte noch `1` ist.

## Beispiel: Sieb bis 30

| Kandidat | Quadrat | gestrichen werden |
|---|---|---|
| 2 | 4 | 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30 |
| 3 | 9 | 9, 15, 21, 27 (12, 18, 24, 30 sind schon weg) |
| 4 | 16 | nichts, 4 ist schon gestrichen |
| 5 | 25 | 25 |
| 6 | 36 | Schluss, denn 36 > 30 |

Übrig bleiben 2, 3, 5, 7, 11, 13, 17, 19, 23 und 29.

## Grenzen mit Komma

Die Grenzen dürfen Kommazahlen sein. `whole_limits` rundet die Untergrenze auf
und die Obergrenze ab (2,5 bis 10,7 wird 3 bis 10), weil Primzahlen ganze
Zahlen sind. So liegt jede gefundene Primzahl wirklich zwischen den
eingegebenen Grenzen.

## Warum das schnell genug ist

Bis 1.000.000 muss die Schleife nur bis 1000 laufen (1000 · 1000 = 1.000.000).
Das Streichen per Ausschnitt erledigt Python intern ohne eigene Schleife je
Zahl. Die Rechnung dauert deshalb deutlich unter einer Sekunde (/L30/). Die
78.498 Primzahlen bis 1.000.000 zeigt die Ergebnistabelle seitenweise zu je
500 Zahlen an.
