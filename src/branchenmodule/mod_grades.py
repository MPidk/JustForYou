import re
from decimal import ROUND_HALF_UP, Decimal

from grundrechner.mod_calcbase import ValidationError

MIN_POINTS = 0
MAX_POINTS = 15
GRADE_FOR_POINTS = (
    "6", "5-", "5", "5+", "4-", "4", "4+", "3-", "3", "3+", "2-", "2", "2+", "1-", "1", "1+",
)


class GradeCalculator:
    def __init__(self):
        self.grades = []

    def read_grades_from_string(self, input_string):
        values = [value for value in re.split(r"[,;\s]+", input_string.strip()) if value]

        if not values:
            raise ValidationError("Bitte mindestens einen Notenpunkt eingeben.")

        grades = []
        for value in values:
            if not value.isdecimal() or not MIN_POINTS <= int(value) <= MAX_POINTS:
                raise ValidationError(
                    f"„{value}“ ist ungültig. Erlaubt sind nur ganze Notenpunkte "
                    f"von {MIN_POINTS} bis {MAX_POINTS}."
                )
            grades.append(int(value))

        self.grades = grades

    def get_count(self):
        return len(self.grades)

    def get_average(self):
        if not self.grades:
            return 0.0
        return sum(self.grades) / len(self.grades)

    def get_recommended_points(self):
        average = Decimal(sum(self.grades)) / Decimal(len(self.grades))
        return int(average.quantize(Decimal(1), rounding=ROUND_HALF_UP))

    def get_recommended_grade(self):
        return GRADE_FOR_POINTS[self.get_recommended_points()]
