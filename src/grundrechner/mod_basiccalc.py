"""Grundrechner: Ausdrücke mit + − × ÷, Klammern und Brüchen auswerten (Decimal)."""

import re
from decimal import Decimal

from grundrechner.mod_calcbase import (
    CalculationError,
    ValidationError,
    is_representable,
    round_significant,
)

NUMBER_PATTERN = re.compile(r"[0-9]+/[0-9]+(?![.0-9])|[0-9]+(?:\.[0-9]+)?|\.[0-9]+")
OPERATOR_PRECEDENCE = {"+": 1, "-": 1, "*": 2, "/": 2}
UNARY_PRECEDENCE = 3
SCIENTIFIC_CHARACTERS = {"√": "Wurzel", "!": "Fakultät", "^": "Potenz"}
TOO_LARGE = "Das Ergebnis ist zu groß und kann nicht dargestellt werden."
DIVISION_BY_ZERO = "Division durch 0 ist nicht möglich."

NUMBER = "number"
OPERATOR = "operator"
UNARY = "unary"
OPEN = "open"
CLOSE = "close"

VALUE_EXPECTED_AFTER = (None, OPERATOR, UNARY, OPEN)
INCOMPLETE_AFTER = (OPERATOR, UNARY, OPEN)
SIGNS = ("+", "-")

type Token = tuple[str, str]


class BasicCalculator:
    """
    Grundrechner (/F170/–/F195/).

    Ziffern, Dezimalkomma, Vorzeichen, + − × ÷, Klammern über beliebig viele
    Ebenen und Brüche ``a/b``.

    Gerechnet wird mit ``Decimal`` (/M110/), das Ergebnis auf sechs
    signifikante Stellen gerundet. Wissenschaftliche Funktionen (√, !, ^)
    gehören nach /A20/ in das Branchenmodul „Mathematische Funktionen“ und
    werden hier abgelehnt.

    Ablauf einer Rechnung: Text vorbereiten → in Bausteine (Tokens) zerlegen →
    Reihenfolge prüfen → in Postfix-Schreibweise umstellen → mit einem Stapel
    ausrechnen. Ein Token ist ein Paar ``(Art, Text)``, z. B. ``("number", "12.5")``.
    """

    def validate(self, expression: str) -> bool:
        """True, wenn ``expression`` syntaktisch und mathematisch gültig ist."""
        try:
            self._solve(expression)
        except (ValidationError, CalculationError):
            return False
        return True

    def calculate(self, expression: str) -> Decimal:
        """Rechnet ``expression`` aus und rundet auf sechs signifikante Stellen."""
        if not isinstance(expression, str):
            raise ValidationError("Die Eingabe muss als String übergeben werden.")
        expression = expression.strip()
        if not expression:
            raise ValidationError("Die Eingabe darf nicht leer sein.")
        return round_significant(self._solve(expression))

    def _solve(self, expression: str) -> Decimal:
        """Ausdruck prüfen und berechnen; zu große Ergebnisse als Fehler melden."""
        prepared = self._prepare_expression(expression)
        tokens = self._tokenize(prepared)
        checked_tokens = self._check_structure(tokens)
        postfix = self._to_postfix(checked_tokens)
        try:
            result = self._evaluate(postfix)
        except ArithmeticError as error:
            raise CalculationError(TOO_LARGE) from error
        if not is_representable(result):
            raise CalculationError(TOO_LARGE)
        return result

    @staticmethod
    def _prepare_expression(expression: str) -> str:
        """Komma, Mal- und Minuszeichen in Rechenzeichen umwandeln."""
        prepared = expression.strip()
        prepared = prepared.replace(",", ".")
        prepared = prepared.replace("×", "*")
        prepared = prepared.replace("−", "-")
        return prepared

    @staticmethod
    def _tokenize(expression: str) -> list[Token]:
        """Text Zeichen für Zeichen in Tokens zerlegen; Zahlen liest ``_read_number`` ganz."""
        tokens: list[Token] = []
        position = 0
        while position < len(expression):
            character = expression[position]
            if character.isspace():
                position += 1
                continue
            BasicCalculator._reject_scientific(character)
            symbol = BasicCalculator._symbol_token(character)
            if symbol is not None:
                tokens.append(symbol)
                position += 1
            else:
                number, position = BasicCalculator._read_number(expression, position)
                tokens.append(number)
        return tokens

    @staticmethod
    def _reject_scientific(character: str) -> None:
        """Fehler mit Hinweis auf das Mathe-Modul, wenn ``character`` √, ! oder ^ ist."""
        if character not in SCIENTIFIC_CHARACTERS:
            return
        function = SCIENTIFIC_CHARACTERS[character]
        raise ValidationError(
            f"„{character}“ ({function}) ist im Grundrechner nicht erlaubt. "
            "Erlaubt sind Ziffern, Dezimalkomma, Vorzeichen, + − × ÷ und "
            f"Klammern. Die {function} gibt es im Modul „Mathematische Funktionen“."
        )

    @staticmethod
    def _symbol_token(character: str) -> Token | None:
        """Token für ein Rechenzeichen oder eine Klammer; None, wenn es keins davon ist."""
        if character in OPERATOR_PRECEDENCE:
            return (OPERATOR, character)
        if character == "÷":
            return (OPERATOR, "/")
        if character == "(":
            return (OPEN, character)
        if character == ")":
            return (CLOSE, character)
        return None

    @staticmethod
    def _read_number(expression: str, position: int) -> tuple[Token, int]:
        """Zahl oder Bruch ab ``position`` lesen; liefert das Token und die Position danach."""
        match = NUMBER_PATTERN.match(expression, position)
        if match is None:
            character = expression[position]
            raise ValidationError(f"Das Zeichen „{character}“ ist hier nicht erlaubt.")
        end = match.end()
        if expression[end : end + 1] == ".":
            raise ValidationError("Eine Zahl ist ungültig geschrieben.")
        return (NUMBER, match.group()), end

    def _check_structure(self, tokens: list[Token]) -> list[Token]:
        """
        Reihenfolge der Tokens und Klammern prüfen, Vorzeichen als ``unary`` markieren.

        Gemerkt werden die Art des vorigen Tokens und die Klammertiefe (offene
        Klammern minus geschlossene). Nach einem Operator, einer öffnenden Klammer
        oder am Anfang muss ein Wert kommen, sonst ein Operator.
        """
        if not tokens:
            raise ValidationError("Keine Eingabe vorhanden.")

        checked: list[Token] = []
        depth = 0
        previous: str | None = None
        for kind, text in tokens:
            if previous in VALUE_EXPECTED_AFTER:
                kind = self._check_value_position(kind, text, previous)
            elif kind in (NUMBER, OPEN):
                raise ValidationError("Zwischen zwei Werten fehlt ein Operator.")

            if kind == OPEN:
                depth += 1
            elif kind == CLOSE:
                depth -= 1
            if depth < 0:
                raise ValidationError(
                    "Klammer fehlt: Zu einer schließenden Klammer gibt es keine öffnende."
                )

            checked.append((kind, text))
            previous = kind

        self._check_end(previous, depth)
        return checked

    @staticmethod
    def _check_end(last_kind: str | None, depth: int) -> None:
        """Fehler, wenn der Ausdruck mit einem Operator endet oder Klammern offen bleiben."""
        if last_kind in INCOMPLETE_AFTER:
            raise ValidationError("Der Ausdruck ist unvollständig.")
        if depth > 0:
            raise ValidationError("Klammer fehlt: Eine geöffnete Klammer wird nicht geschlossen.")

    @staticmethod
    def _check_value_position(kind: str, text: str, previous: str | None) -> str:
        """Baustein an einer Stelle prüfen, an der ein Wert erwartet wird; Vorzeichen erkennen."""
        if kind in (NUMBER, OPEN):
            return kind

        if kind == CLOSE:
            raise ValidationError("Vor einer schließenden Klammer fehlt ein Wert.")

        at_start = previous in (None, OPEN)
        sign_at_start = at_start and text in SIGNS
        minus_after_operator = previous == OPERATOR and text == "-"
        if not (sign_at_start or minus_after_operator):
            raise ValidationError("Diese Operatorfolge ist nicht erlaubt.")

        return UNARY

    @staticmethod
    def _precedence(token: Token) -> int:
        """Rangfolge eines Operators bzw. Vorzeichens."""
        kind, text = token
        if kind == UNARY:
            return UNARY_PRECEDENCE
        return OPERATOR_PRECEDENCE[text]

    def _to_postfix(self, tokens: list[Token]) -> list[Token]:
        """
        Shunting-Yard-Verfahren nach Dijkstra: Infix in umgekehrte polnische Notation.

        Zahlen kommen sofort in die Ausgabe. Operatoren warten auf einem Stapel;
        bevor ein neuer Operator darauf kommt, wandern alle mit mindestens gleichem
        Vorrang in die Ausgabe. Eine schließende Klammer leert den Stapel bis zur
        passenden öffnenden. Beispiel: ``1 + 2 * 3`` wird ``1 2 3 * +``.
        """
        output: list[Token] = []
        stack: list[Token] = []

        for token in tokens:
            kind = token[0]
            if kind == NUMBER:
                output.append(token)
            elif kind in (OPEN, UNARY):
                stack.append(token)
            elif kind == CLOSE:
                self._pop_until_open(stack, output)
            else:
                self._pop_stronger_operators(token, stack, output)
                stack.append(token)

        while stack:
            output.append(stack.pop())
        return output

    @staticmethod
    def _pop_until_open(stack: list[Token], output: list[Token]) -> None:
        """Operatoren bis zur öffnenden Klammer ausgeben und die Klammer entfernen."""
        while stack[-1][0] != OPEN:
            output.append(stack.pop())
        stack.pop()

    def _pop_stronger_operators(
        self, token: Token, stack: list[Token], output: list[Token]
    ) -> None:
        """Operatoren mit mindestens gleichem Vorrang wie ``token`` vom Stapel ausgeben."""
        while stack:
            top = stack[-1]
            if top[0] == OPEN:
                return
            if self._precedence(top) < self._precedence(token):
                return
            output.append(stack.pop())

    @staticmethod
    def _number_value(text: str) -> Decimal:
        """Zahl oder Bruch „a/b“ in einen Dezimalwert umwandeln."""
        if "/" not in text:
            return Decimal(text)

        numerator, denominator = text.split("/")
        if Decimal(denominator) == 0:
            raise CalculationError(DIVISION_BY_ZERO)
        return Decimal(numerator) / Decimal(denominator)

    def _evaluate(self, postfix: list[Token]) -> Decimal:
        """
        Postfix-Ausdruck mit einem Stapel ausrechnen.

        Eine Zahl kommt auf den Stapel. Ein Vorzeichen ändert den obersten Wert.
        Ein Operator nimmt die beiden obersten Werte und legt das Ergebnis zurück.
        """
        stack: list[Decimal] = []

        for kind, text in postfix:
            if kind == NUMBER:
                stack.append(self._number_value(text))
            elif kind == UNARY:
                if text == "-":
                    stack[-1] = -stack[-1]
            else:
                right = stack.pop()
                left = stack.pop()
                stack.append(self._apply(text, left, right))

        return stack[0]

    @staticmethod
    def _apply(operator: str, left: Decimal, right: Decimal) -> Decimal:
        """Grundrechenart auf zwei Werte anwenden; Division durch 0 als Fehler."""
        if operator == "+":
            return left + right
        if operator == "-":
            return left - right
        if operator == "*":
            return left * right
        if right == 0:
            raise CalculationError(DIVISION_BY_ZERO)
        return left / right
