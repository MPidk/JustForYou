import re

from grundrechner.mod_calcbase import (
    CalculationError,
    CalculationResult,
    CalculatorModule,
    ValidationError,
    round_significant,
)

NUMBER_PATTERN = re.compile(r"[0-9]+/[0-9]+(?![.0-9])|[0-9]+(?:\.[0-9]+)?|\.[0-9]+")
OPERATOR_PRECEDENCE = {"+": 1, "-": 1, "*": 2, "/": 2}
UNARY_PRECEDENCE = 3
INFINITY = float("inf")
SCIENTIFIC_CHARACTERS = {"√": "Wurzel", "!": "Fakultät", "^": "Potenz"}
VALUE_EXPECTED_AFTER = (None, "operator", "unary", "open")


class BasicCalculator(CalculatorModule):
    """
    Grundrechner (/F170/–/F195/): Ziffern, Dezimalkomma, Vorzeichen,
    + − × ÷, Klammern über beliebig viele Ebenen und Brüche ``a/b``.

    Wissenschaftliche Funktionen (√, !, ^) gehören nach /A20/ in das
    Branchenmodul „Mathematische Funktionen“ und werden hier abgelehnt.
    """

    name = "Grundrechner"

    def validate(self, expression: str) -> bool:
        """
        Prüft eine Benutzereingabe auf syntaktische und
        mathematische Gültigkeit.

        Gibt True zurück, wenn die Eingabe gültig ist.
        """

        try:
            self._solve(expression)
            return True

        except (ValidationError, CalculationError):
            return False

    def calculate(self, expression: str) -> CalculationResult:
        """
        Führt eine komplette Berechnung durch.
        """

        if not isinstance(expression, str):
            raise ValidationError(
                "Die Eingabe muss als String übergeben werden."
            )

        expression = expression.strip()

        if not expression:
            raise ValidationError(
                "Die Eingabe darf nicht leer sein."
            )

        result = self._solve(expression)

        if abs(result) == INFINITY or result != result:
            raise CalculationError(
                "Das Ergebnis ist zu groß und kann nicht dargestellt werden."
            )

        return CalculationResult(
            value=float(round_significant(result)),
            expression=expression,
            description="Grundrechenart"
        )

    def calculate_value(self, expression: str) -> float:
        """
        Komfortfunktion, wenn nur der Zahlenwert benötigt wird.
        """

        return self.calculate(expression).value

    def use_module_result(
        self,
        result: CalculationResult
    ) -> float:
        """
        Übernimmt das Ergebnis eines anderen Moduls als
        Zahlenwert für eine Nebenrechnung.
        """

        return result.as_parameter()

    def _solve(self, expression: str) -> float:
        prepared = self._prepare_expression(expression)
        tokens = self._check_structure(self._tokenize(prepared))
        return self._evaluate(self._to_postfix(tokens))

    @staticmethod
    def _prepare_expression(expression: str) -> str:
        return (
            expression.strip()
            .replace(",", ".")
            .replace("×", "*")
            .replace("−", "-")
        )

    @staticmethod
    def _tokenize(expression: str) -> list[tuple[str, str]]:
        tokens = []
        position = 0

        while position < len(expression):
            character = expression[position]

            if character.isspace():
                position += 1
                continue

            if character in SCIENTIFIC_CHARACTERS:
                function = SCIENTIFIC_CHARACTERS[character]
                raise ValidationError(
                    f"„{character}“ ({function}) ist im Grundrechner nicht erlaubt. "
                    "Erlaubt sind Ziffern, Dezimalkomma, Vorzeichen, + − × ÷ und "
                    f"Klammern. Die {function} gibt es im Modul „Mathematische Funktionen“."
                )

            if character in OPERATOR_PRECEDENCE:
                tokens.append(("operator", character))
            elif character == "÷":
                tokens.append(("operator", "/"))
            elif character == "(":
                tokens.append(("open", character))
            elif character == ")":
                tokens.append(("close", character))
            else:
                match = NUMBER_PATTERN.match(expression, position)

                if match is None:
                    raise ValidationError(
                        f"Das Zeichen „{character}“ ist hier nicht erlaubt."
                    )

                position = match.end()

                if expression[position:position + 1] == ".":
                    raise ValidationError(
                        "Eine Zahl ist ungültig geschrieben."
                    )

                tokens.append(("number", match.group()))
                continue

            position += 1

        return tokens

    def _check_structure(
        self,
        tokens: list[tuple[str, str]]
    ) -> list[tuple[str, str]]:

        if not tokens:
            raise ValidationError(
                "Keine Eingabe vorhanden."
            )

        checked: list[tuple[str, str]] = []
        depth = 0
        previous = None

        for kind, text in tokens:
            if previous in VALUE_EXPECTED_AFTER:
                kind = self._check_value_position(kind, text, previous)
            elif kind in ("number", "open"):
                raise ValidationError(
                    "Zwischen zwei Werten fehlt ein Operator."
                )

            if kind == "open":
                depth += 1
            elif kind == "close":
                depth -= 1

                if depth < 0:
                    raise ValidationError(
                        "Klammer fehlt: Zu einer schließenden "
                        "Klammer gibt es keine öffnende."
                    )

            checked.append((kind, text))
            previous = kind

        if previous in ("operator", "unary", "open"):
            raise ValidationError(
                "Der Ausdruck ist unvollständig."
            )

        if depth > 0:
            raise ValidationError(
                "Klammer fehlt: Eine geöffnete Klammer wird nicht geschlossen."
            )

        return checked

    @staticmethod
    def _check_value_position(kind: str, text: str, previous: str | None) -> str:
        if kind in ("number", "open"):
            return kind

        if kind == "close":
            raise ValidationError(
                "Vor einer schließenden Klammer fehlt ein Wert."
            )

        sign_allowed = (
            previous in (None, "open") and text in ("+", "-")
        ) or (
            previous == "operator" and text == "-"
        )

        if not sign_allowed:
            raise ValidationError(
                "Diese Operatorfolge ist nicht erlaubt."
            )

        return "unary"

    @staticmethod
    def _precedence(token: tuple[str, str]) -> int:
        kind, text = token

        if kind == "unary":
            return UNARY_PRECEDENCE

        return OPERATOR_PRECEDENCE[text]

    def _to_postfix(
        self,
        tokens: list[tuple[str, str]]
    ) -> list[tuple[str, str]]:
        """Shunting-Yard nach Dijkstra: Infix in umgekehrte polnische Notation."""

        output: list[tuple[str, str]] = []
        stack: list[tuple[str, str]] = []

        for token in tokens:
            kind = token[0]

            if kind == "number":
                output.append(token)
            elif kind in ("open", "unary"):
                stack.append(token)
            elif kind == "close":
                while stack[-1][0] != "open":
                    output.append(stack.pop())

                stack.pop()
            else:
                while (
                    stack
                    and stack[-1][0] != "open"
                    and self._precedence(stack[-1]) >= self._precedence(token)
                ):
                    output.append(stack.pop())

                stack.append(token)

        output.extend(reversed(stack))
        return output

    @staticmethod
    def _number_value(text: str) -> float:
        if "/" not in text:
            return float(text)

        numerator, denominator = text.split("/")
        if float(denominator) == 0:
            raise CalculationError(
                "Division durch 0 ist nicht möglich."
            )

        return float(numerator) / float(denominator)

    def _evaluate(self, postfix: list[tuple[str, str]]) -> float:
        stack: list[float] = []

        for kind, text in postfix:
            if kind == "number":
                stack.append(self._number_value(text))
            elif kind == "unary":
                stack[-1] = -stack[-1] if text == "-" else stack[-1]
            else:
                right = stack.pop()
                left = stack.pop()
                stack.append(self._apply(text, left, right))

        return stack[0]

    @staticmethod
    def _apply(operator: str, left: float, right: float) -> float:
        if operator == "+":
            return left + right

        if operator == "-":
            return left - right

        if operator == "*":
            return left * right

        if right == 0:
            raise CalculationError(
                "Division durch 0 ist nicht möglich."
            )

        return left / right
