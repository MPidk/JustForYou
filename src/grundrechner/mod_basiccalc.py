import ast
import operator

from grundrechner.mod_calcbase import (
    CalculatorModule,
    CalculationResult,
    ValidationError,
    CalculationError,
)

from branchenmodule.mod_mathfunctions import MathFunctions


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
            self._prepare_expression(expression)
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

        prepared = self._prepare_expression(expression)

        try:
            tree = ast.parse(
                prepared,
                mode="eval"
            )
        except SyntaxError as error:
            raise ValidationError(
                "Ungültige mathematische Eingabe."
            ) from error

        result = self._evaluate(tree.body)

        return CalculationResult(
            value=round(result, 6),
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

    def _prepare_expression(self, expression: str) -> str:

        expression = expression.strip()

        # Dezimalkomma erlauben
        expression = expression.replace(",", ".")

        # Potenzoperator für den Benutzer:
        # ^ -> **
        expression = expression.replace("^", "**")

        # Unicode-Multiplikationszeichen erlauben
        expression = expression.replace("×", "*")

        # sqrt kann direkt eingegeben werden.
        # √25 wird zu sqrt(25).
        expression = self._replace_square_root(expression)

        # Fakultät:
        # 5! -> factorial(5)
        expression = self._replace_factorials(expression)

        if not expression:
            raise ValidationError(
                "Keine Eingabe vorhanden."
            )

        return expression

    @staticmethod
    def _replace_square_root(expression: str) -> str:

        while "√" in expression:

            position = expression.index("√")

            if position + 1 >= len(expression):
                raise ValidationError(
                    "Nach √ muss ein Wert folgen."
                )

            # √(...) 
            if expression[position + 1] == "(":

                depth = 0
                end = None

                for i in range(
                    position + 1,
                    len(expression)
                ):
                    if expression[i] == "(":
                        depth += 1

                    elif expression[i] == ")":
                        depth -= 1

                        if depth == 0:
                            end = i
                            break

                if end is None:
                    raise ValidationError(
                        "Nicht geschlossene Klammer."
                    )

                content = expression[
                    position + 2:end
                ]

                replacement = f"sqrt({content})"

                expression = (
                    expression[:position]
                    + replacement
                    + expression[end + 1:]
                )

            else:
                # √25
                i = position + 1

                while (
                    i < len(expression)
                    and (
                        expression[i].isdigit()
                        or expression[i] == "."
                    )
                ):
                    i += 1

                if i == position + 1:
                    raise ValidationError(
                        "Ungültiger Ausdruck nach √."
                    )

                number = expression[
                    position + 1:i
                ]

                replacement = f"sqrt({number})"

                expression = (
                    expression[:position]
                    + replacement
                    + expression[i:]
                )

        return expression

    @staticmethod
    def _replace_factorials(expression: str) -> str:

        while "!" in expression:

            position = expression.index("!")

            if position == 0:
                raise ValidationError(
                    "Vor ! muss eine Zahl stehen."
                )

            end = position
            start = end - 1

            # Zahl
            if expression[start].isdigit():

                while (
                    start > 0
                    and (
                        expression[start - 1].isdigit()
                        or expression[start - 1] == "."
                    )
                ):
                    start -= 1

                number = expression[start:end]

                expression = (
                    expression[:start]
                    + f"factorial({number})"
                    + expression[end + 1:]
                )

            # Klammerausdruck
            elif expression[start] == ")":

                depth = 0

                while start >= 0:

                    if expression[start] == ")":
                        depth += 1

                    elif expression[start] == "(":
                        depth -= 1

                        if depth == 0:
                            break

                    start -= 1

                if start < 0:
                    raise ValidationError(
                        "Ungültiger Fakultätsausdruck."
                    )

                content = expression[start:end]

                expression = (
                    expression[:start]
                    + f"factorial{content}"
                    + expression[end + 1:]
                )

            else:
                raise ValidationError(
                    "Ungültiger Ausdruck vor !."
                )

        return expression

    def _evaluate(self, node):

        if isinstance(node, ast.Constant):

            if isinstance(node.value, bool):
                raise ValidationError(
                    "Boolesche Werte sind nicht erlaubt."
                )

            if isinstance(node.value, (int, float)):
                return float(node.value)

            raise ValidationError(
                "Ungültiger Zahlenwert."
            )

        if isinstance(node, ast.BinOp):

            left = self._evaluate(node.left)
            right = self._evaluate(node.right)

            if isinstance(node.op, ast.Add):
                return left + right

            if isinstance(node.op, ast.Sub):
                return left - right

            if isinstance(node.op, ast.Mult):
                return left * right

            if isinstance(node.op, ast.Div):

                if right == 0:
                    raise CalculationError(
                        "Division durch 0 ist nicht möglich."
                    )

                return left / right

            if isinstance(node.op, ast.Pow):

                if left == 0 and right < 0:
                    raise CalculationError(
                        "0 kann nicht negativ potenziert werden."
                    )

                return left ** right

            raise ValidationError(
                "Dieser Operator ist nicht erlaubt."
            )

        if isinstance(node, ast.UnaryOp):

            value = self._evaluate(node.operand)

            if isinstance(node.op, ast.USub):
                return -value

            if isinstance(node.op, ast.UAdd):
                return value

            raise ValidationError(
                "Dieses Vorzeichen ist nicht erlaubt."
            )

        if isinstance(node, ast.Call):

            if not isinstance(node.func, ast.Name):
                raise ValidationError(
                    "Ungültiger Funktionsaufruf."
                )

            function_name = node.func.id

            if len(node.args) != 1:
                raise ValidationError(
                    "Die Funktion erwartet genau einen Parameter."
                )

            value = self._evaluate(node.args[0])

            if function_name == "sqrt":
                return self.math_functions.sqrt(value).value

            if function_name == "factorial":
                return self.math_functions.factorial(value).value

            raise ValidationError(
                f"Unbekannte Funktion: {function_name}"
            )

        raise ValidationError(
            "Ungültiger mathematischer Ausdruck."
        )

