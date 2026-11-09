import re

from branchenmodule.mod_mathfunctions import MathFunctions
from grundrechner.mod_calcbase import (
    CalculationError,
    CalculationResult,
    CalculatorModule,
    ValidationError,
    round_significant,
)

NUMBER_PATTERN = re.compile(r"[0-9]+/[0-9]+(?![.0-9])|[0-9]+(?:\.[0-9]+)?|\.[0-9]+")
OPERATOR_PRECEDENCE = {"+": 1, "-": 1, "*": 2, "/": 2, "^": 4}
UNARY_PRECEDENCE = 3
PREFIX_PRECEDENCE = 5
INFINITY = float("inf")


class BasicCalculator(CalculatorModule):

    name = "Grundrechner"

    def __init__(self):
        self.math_functions = MathFunctions()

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
            value=round_significant(result),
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

        Beispiel:
            kredit_result = ...
            basic.use_module_result(kredit_result)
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

            if character in OPERATOR_PRECEDENCE:
                tokens.append(("operator", character))
            elif character == "÷":
                tokens.append(("operator", "/"))
            elif character == "√":
                tokens.append(("prefix", character))
            elif character == "!":
                tokens.append(("postfix", character))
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
            value_expected = previous in (None, "operator", "unary", "prefix", "open")

            if value_expected:
                kind = self._check_value_position(kind, text, previous)
            elif kind in ("number", "open", "prefix"):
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

        if previous in ("operator", "unary", "prefix", "open"):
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
        if kind in ("number", "open", "prefix"):
            return kind

        if kind == "close":
            raise ValidationError(
                "Vor einer schließenden Klammer fehlt ein Wert."
            )

        if kind == "postfix":
            raise ValidationError(
                "Vor ! muss eine Zahl stehen."
            )

        sign_allowed = (
            previous in (None, "open", "prefix") and text in "+-"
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

        if kind == "prefix":
            return PREFIX_PRECEDENCE

        return OPERATOR_PRECEDENCE[text]

    def _to_postfix(
        self,
        tokens: list[tuple[str, str]]
    ) -> list[tuple[str, str]]:

        output: list[tuple[str, str]] = []
        stack: list[tuple[str, str]] = []

        for token in tokens:
            kind, text = token

            if kind in ("number", "postfix"):
                output.append(token)
            elif kind in ("open", "unary", "prefix"):
                stack.append(token)
            elif kind == "close":
                while stack[-1][0] != "open":
                    output.append(stack.pop())

                stack.pop()
            else:
                while stack and stack[-1][0] != "open":
                    top = self._precedence(stack[-1])
                    current = self._precedence(token)

                    if top > current or (top == current and text != "^"):
                        output.append(stack.pop())
                    else:
                        break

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
            elif kind == "prefix":
                stack[-1] = self.math_functions.square_root(stack[-1])
            elif kind == "postfix":
                stack[-1] = self.math_functions.factorial(stack[-1]).value
            else:
                right = stack.pop()
                left = stack.pop()
                stack.append(self._apply(text, left, right))

        return stack[0]

    def _apply(self, operator: str, left: float, right: float) -> float:
        if operator == "+":
            return left + right

        if operator == "-":
            return left - right

        if operator == "*":
            return left * right

        if operator == "^":
            return self.math_functions.power_value(left, right)

        if right == 0:
            raise CalculationError(
                "Division durch 0 ist nicht möglich."
            )

        return left / right
