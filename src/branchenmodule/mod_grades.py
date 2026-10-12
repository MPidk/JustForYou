class GradeCalculator:
    def __init__(self):
        self.grades = []

    def read_grades_from_string(self, input_string):
        self.grades = [float(value.strip()) for value in input_string.split(",") if value.strip()]

    def get_count(self):
        return len(self.grades)

    def get_average(self):
        if not self.grades:
            return 0.0
        return sum(self.grades) / len(self.grades)