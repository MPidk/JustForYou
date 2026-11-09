from grundrechner.mod_calcbase import (
    CalculationResult,
    CalculatorModule,
    ValidationError,
)

BINARY_UNITS = ("B", "KiB", "MiB", "GiB", "TiB", "PiB", "EiB")
DECIMAL_UNITS = ("B", "kB", "MB", "GB", "TB", "PB", "EB")


class ITCalculator(CalculatorModule):

    name = "IT-Rechner"

    def calculate(
        self,
        farbtiefe: float | None = None,
        breite: float | None = None,
        hoehe: float | None = None,
        fps: float | None = None,
        zeit: float | None = None,
        speicherbedarf: float | None = None,
        dateigroesse: float | None = None
    ) -> CalculationResult:

        if (
            speicherbedarf is not None
            and dateigroesse is not None
        ):
            raise ValidationError(
                "Speicherbedarf und Dateigröße dürfen "
                "nicht gleichzeitig als Zielparameter "
                "verwendet werden."
            )

        target_name = self._find_missing(
            farbtiefe,
            breite,
            hoehe,
            fps,
            zeit,
            speicherbedarf,
            dateigroesse
        )

        if target_name == "speicherbedarf":
            result = self._calculate_memory(
                farbtiefe,
                breite,
                hoehe,
                fps,
                zeit
            )

            return CalculationResult(
                value=round(result, 6),
                expression="Speicherbedarf",
                unit="Byte",
                description="Benötigter Grafikspeicher"
            )

        if target_name == "dateigroesse":
            result = self._calculate_memory(
                farbtiefe,
                breite,
                hoehe,
                fps,
                zeit
            )

            return CalculationResult(
                value=round(result, 6),
                expression="Dateigröße",
                unit="Byte",
                description="Berechnete Dateigröße"
            )

        target_value = (
            speicherbedarf
            if speicherbedarf is not None
            else dateigroesse
        )

        result = self._calculate_parameter(
            target_name,
            target_value,
            farbtiefe,
            breite,
            hoehe,
            fps,
            zeit
        )

        unit = {
            "farbtiefe": "Bit/Pixel",
            "breite": "Pixel",
            "hoehe": "Pixel",
            "fps": "1/s",
            "zeit": "s",
        }[target_name]

        return CalculationResult(
            value=round(result, 6),
            expression=target_name,
            unit=unit,
            description=f"Berechneter Parameter: {target_name}"
        )

    @staticmethod
    def _find_missing(
        farbtiefe,
        breite,
        hoehe,
        fps,
        zeit,
        speicherbedarf,
        dateigroesse
    ):

        values = {
            "farbtiefe": farbtiefe,
            "breite": breite,
            "hoehe": hoehe,
            "fps": fps,
            "zeit": zeit,
            "speicherbedarf": speicherbedarf,
            "dateigroesse": dateigroesse,
        }

        missing = [
            name
            for name, value in values.items()
            if value is None
        ]

        if (
            speicherbedarf is None
            and dateigroesse is None
        ):
            missing.remove("speicherbedarf")
            missing.remove("dateigroesse")

        if len(missing) != 1:
            raise ValidationError(
                "Es muss genau ein berechenbarer Parameter fehlen."
            )

        return missing[0]

    @staticmethod
    def _calculate_memory(
        farbtiefe,
        breite,
        hoehe,
        fps,
        zeit
    ):

        if farbtiefe <= 0:
            raise ValidationError(
                "Farbtiefe muss größer als 0 sein."
            )

        if breite <= 0 or hoehe <= 0:
            raise ValidationError(
                "Breite und Höhe müssen größer als 0 sein."
            )

        if fps <= 0:
            raise ValidationError(
                "FPS muss größer als 0 sein."
            )

        if zeit <= 0:
            raise ValidationError(
                "Zeit muss größer als 0 sein."
            )

        return (
            farbtiefe
            * breite
            * hoehe
            * fps
            * zeit
            / 8
        )

    def _calculate_parameter(
        self,
        target,
        memory,
        farbtiefe,
        breite,
        hoehe,
        fps,
        zeit
    ):

        divisor = {
            "farbtiefe": (
                breite * hoehe * fps * zeit
            ),

            "breite": (
                farbtiefe * hoehe * fps * zeit
            ),

            "hoehe": (
                farbtiefe * breite * fps * zeit
            ),

            "fps": (
                farbtiefe * breite * hoehe * zeit
            ),

            "zeit": (
                farbtiefe * breite * hoehe * fps
            ),
        }

        if target not in divisor:
            raise ValidationError(
                "Dieser Parameter kann nicht berechnet werden."
            )

        denominator = divisor[target]

        if denominator <= 0:
            raise ValidationError(
                "Die gegebenen Parameter sind ungültig."
            )

        return (
            memory * 8
            / denominator
        )

    def calculate_memory(
        self,
        farbtiefe,
        breite,
        hoehe,
        fps,
        zeit
    ) -> float:

        return self._calculate_memory(
            farbtiefe,
            breite,
            hoehe,
            fps,
            zeit
        )

    @staticmethod
    def _scaled(value, factor, units):
        index = 0
        while value >= factor and index < len(units) - 1:
            value /= factor
            index += 1
        return value, units[index]

    def binary_size(self, value):
        return self._scaled(value, 1024, BINARY_UNITS)

    def decimal_size(self, value):
        return self._scaled(value, 1000, DECIMAL_UNITS)

    @staticmethod
    def bytes_to_kib(value):
        return value / 1024

    @staticmethod
    def bytes_to_mib(value):
        return value / (1024 ** 2)

    @staticmethod
    def bytes_to_gib(value):
        return value / (1024 ** 3)

    @staticmethod
    def bytes_to_kb(value):
        return value / 1000

    @staticmethod
    def bytes_to_mb(value):
        return value / (1000 ** 2)

    @staticmethod
    def bytes_to_gb(value):
        return value / (1000 ** 3)
