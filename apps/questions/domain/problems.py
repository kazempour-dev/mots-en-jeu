"""What is wrong in one row of a CSV file, and what the teacher should do about it."""

from dataclasses import dataclass


@dataclass(frozen=True)
class RowProblem:
    # Empty when the problem concerns the whole row.
    column: str
    problem: str
    fix: str

    @property
    def description(self) -> str:
        return f"{self.column} : {self.problem}" if self.column else self.problem

    def __str__(self) -> str:
        return f"{self.description} {self.fix}"
