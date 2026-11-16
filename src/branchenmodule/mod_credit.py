from grundrechner.mod_calcbase import (
    CalculationError,
    CalculationResult,
    CalculatorModule,
    ValidationError,
    format_euro,
    round_cents,
)


class CreditCalculator(CalculatorModule):

    name = "Kreditrechner"

    def calculate_single_repayment(
        self,
        kreditbetrag: float,
        zinssatz: float,
        laufzeit: int,
    ) -> CalculationResult:

        self._validate_values(kreditbetrag, zinssatz, laufzeit, None, False, None, None)
        zinsen = kreditbetrag * zinssatz / 100 * laufzeit / 12

        return CalculationResult(
            value=round_cents(kreditbetrag + zinsen),
            expression="Einmalige Rückzahlung",
            unit="€",
            description="Rückzahlungsbetrag",
            detail=f"Zinsen gesamt {format_euro(zinsen)}"
        )

    def calculate_final_installment(
        self,
        kreditbetrag: float,
        zinssatz: float,
        ratenhoehe: float,
        laufzeit: int,
    ) -> float:

        monthly = self._monthly_rate(zinssatz)
        balance = kreditbetrag

        for _ in range(laufzeit - 1):
            balance = balance * (1 + monthly) - ratenhoehe

        return round_cents(balance * (1 + monthly))

    @staticmethod
    def calculate_total_interest(
        kreditbetrag: float,
        ratenhoehe: float,
        anzahl_raten: int,
        schlussrate: float = 0,
    ) -> float:

        return round_cents(round_cents(ratenhoehe) * anzahl_raten + schlussrate - kreditbetrag)

    def calculate(self, *args, **kwargs) -> CalculationResult:
        try:
            return self._calculate_missing_value(*args, **kwargs)
        except OverflowError as error:
            raise CalculationError(
                "Mit diesen Werten wird das Ergebnis zu groß."
            ) from error

    def _calculate_missing_value(
        self,
        kreditbetrag: float | None = None,
        zinssatz: float | None = None,
        laufzeit: int | None = None,
        ratenhoehe: float | None = None,
        is_zielrate: bool = False,
        zielrate: float | None = None,
        zinsen: float | None = None,
    ) -> CalculationResult:

        self._validate_values(
            kreditbetrag,
            zinssatz,
            laufzeit,
            ratenhoehe,
            is_zielrate,
            zielrate,
            zinsen
        )

        missing = self._find_missing_parameter(
            kreditbetrag,
            zinssatz,
            laufzeit,
            ratenhoehe,
            is_zielrate,
            zielrate
        )

        if missing is None:
            raise ValidationError(
                "Mindestens ein Parameter muss fehlen."
            )

        if missing == "kreditbetrag":
            value = self._calculate_principal(
                zinssatz,
                laufzeit,
                ratenhoehe,
                zielrate if is_zielrate else 0
            )

            return CalculationResult(
                value=round(value, 6),
                expression="Kreditbetrag",
                unit="€",
                description="Berechneter Kreditbetrag"
            )

        if missing == "ratenhoehe":
            value = self._calculate_rate(
                kreditbetrag,
                zinssatz,
                laufzeit,
                zielrate if is_zielrate else 0
            )

            return CalculationResult(
                value=round(value, 6),
                expression="Ratenkredit",
                unit="€",
                description="Monatliche Rate"
            )

        if missing == "zinsen":
            rate = self._calculate_rate(
                kreditbetrag,
                zinssatz,
                laufzeit,
                zielrate if is_zielrate else 0
            )

            total_interest = (
                rate * laufzeit
                + (zielrate if is_zielrate else 0)
                - kreditbetrag
            )

            return CalculationResult(
                value=round(total_interest, 6),
                expression="Zinsen",
                unit="€",
                description="Gesamtzinsen"
            )

        if missing == "zinssatz":
            value = self._solve_interest_rate(
                kreditbetrag,
                laufzeit,
                ratenhoehe,
                zielrate if is_zielrate else 0
            )

            return CalculationResult(
                value=round(value, 6),
                expression="Zinssatz",
                unit="%",
                description="Effektiver mathematischer Zinssatz"
            )

        if missing == "laufzeit":
            value = self._calculate_term(
                kreditbetrag,
                zinssatz,
                ratenhoehe,
                zielrate if is_zielrate else 0
            )

            return CalculationResult(
                value=round(value, 6),
                expression="Laufzeit",
                unit="Monate",
                description="Berechnete Laufzeit"
            )

        if missing == "zielrate":

            if not is_zielrate:
                raise ValidationError(
                    "Eine Zielrate ist nur relevant, wenn "
                    "is_zielrate=True gesetzt wurde."
                )

            if kreditbetrag is None or zinssatz is None or laufzeit is None or ratenhoehe is None:
                raise ValidationError(
                    "Kreditbetrag, Zinssatz, Laufzeit und Ratenhöhe werden benötigt."
                )

            value = (
                kreditbetrag
                - self._present_value_of_rates(
                    ratenhoehe,
                    zinssatz,
                    laufzeit
                )
            ) * (
                1 + zinssatz / 100 / 12
            ) ** laufzeit

            return CalculationResult(
                value=round(value, 6),
                expression="Zielrate",
                unit="€",
                description="Berechnete Schlussrate"
            )

        raise CalculationError(
            "Der angeforderte Kreditparameter kann nicht berechnet werden."
        )

    @staticmethod
    def _find_missing_parameter(
            kreditbetrag,
            zinssatz,
            laufzeit,
            ratenhoehe,
            is_zielrate,
            zielrate,
    ):
        """
        Ermittelt den fehlenden Eingabeparameter.

        zinsen wird hier bewusst NICHT berücksichtigt,
        da die Gesamtzinsen ein berechnetes Ergebnis sind.
        """

        parameters = {
            "kreditbetrag": kreditbetrag,
            "zinssatz": zinssatz,
            "laufzeit": laufzeit,
            "ratenhoehe": ratenhoehe,
        }

        if is_zielrate:
            parameters["zielrate"] = zielrate

        missing = [
            name
            for name, value in parameters.items()
            if value is None
        ]

        if len(missing) != 1:
            raise ValidationError(
                "Es muss genau ein Eingabeparameter fehlen."
            )

        return missing[0]

    @staticmethod
    def _validate_values(
        kreditbetrag,
        zinssatz,
        laufzeit,
        ratenhoehe,
        is_zielrate,
        zielrate,
        zinsen
    ):

        if kreditbetrag is not None and kreditbetrag <= 0:
            raise ValidationError(
                "Der Kreditbetrag muss größer als 0 sein."
            )

        if zinssatz is not None and zinssatz < 0:
            raise ValidationError(
                "Der Zinssatz darf nicht negativ sein."
            )

        if laufzeit is not None and (
            laufzeit <= 0
            or int(laufzeit) != laufzeit
        ):
            raise ValidationError(
                "Die Laufzeit muss eine positive ganze Zahl sein."
            )

        if ratenhoehe is not None and ratenhoehe <= 0:
            raise ValidationError(
                "Die Rate muss größer als 0 sein."
            )

        if zielrate is not None and zielrate < 0:
            raise ValidationError(
                "Die Zielrate darf nicht negativ sein."
            )

        if zinsen is not None and zinsen < 0:
            raise ValidationError(
                "Die Zinsen dürfen nicht negativ sein."
            )

        if not isinstance(is_zielrate, bool):
            raise ValidationError(
                "is_zielrate muss True oder False sein."
            )

    @staticmethod
    def _monthly_rate(annual_rate):
        return annual_rate / 100 / 12

    def _calculate_rate(
        self,
        principal,
        annual_rate,
        months,
        final_payment=0
    ):

        r = self._monthly_rate(annual_rate)

        if r == 0:
            return (
                principal - final_payment
            ) / months

        present_value_final = (
            final_payment
            / (1 + r) ** months
        )

        return (
            principal - present_value_final
        ) * r / (
            1 - (1 + r) ** (-months)
        )

    def _calculate_principal(
        self,
        annual_rate,
        months,
        payment,
        final_payment=0
    ):

        r = self._monthly_rate(annual_rate)

        if r == 0:
            return (
                payment * months
                + final_payment
            )

        present_value_rates = (
            payment
            * (1 - (1 + r) ** (-months))
            / r
        )

        present_value_final = (
            final_payment
            / (1 + r) ** months
        )

        return (
            present_value_rates
            + present_value_final
        )

    def _calculate_term(
        self,
        principal,
        annual_rate,
        payment,
        final_payment=0
    ):

        r = self._monthly_rate(annual_rate)

        if r == 0:
            return -int(
                -(principal - final_payment) // payment
            )

        balance = principal
        months = 0

        while balance > final_payment:

            balance = (
                balance * (1 + r)
                - payment
            )

            months += 1

            if months > 1200:
                raise CalculationError(
                    "Keine sinnvolle Laufzeit gefunden."
                )

            if balance <= final_payment:
                break

        return months

    def _solve_interest_rate(
        self,
        principal,
        months,
        payment,
        final_payment=0
    ):

        low = -0.9999
        high = 1.0

        for _ in range(150):

            monthly_rate = (
                low + high
            ) / 2

            if monthly_rate == 0:
                calculated = (
                    payment * months
                    + final_payment
                )

            else:
                calculated = (
                    payment
                    * (
                        1
                        - (1 + monthly_rate) ** (-months)
                    )
                    / monthly_rate
                    +
                    final_payment
                    / (1 + monthly_rate) ** months
                )

            if calculated > principal:
                low = monthly_rate
            else:
                high = monthly_rate

        monthly_rate = (
            low + high
        ) / 2

        return monthly_rate * 12 * 100

    @staticmethod
    def _present_value_of_rates(
        payment,
        annual_rate,
        months
    ):

        r = annual_rate / 100 / 12

        if r == 0:
            return payment * months

        return (
            payment
            * (1 - (1 + r) ** (-months))
            / r
        )
