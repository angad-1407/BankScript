"""One common error format for all three compiler phases."""

from dataclasses import dataclass
from enum import Enum


class ErrorType(Enum):
    LEXICAL = "LEXICAL ERROR"
    SYNTAX = "SYNTAX ERROR"
    SEMANTIC = "SEMANTIC ERROR"


@dataclass(frozen=True)
class CompilerError:
    error_type: ErrorType
    line: int
    column: int
    message: str
    suggestion: str = ""

    def __str__(self):
        text = (f"{self.error_type.value} (line {self.line}, column {self.column}):\n"
                f"{self.message}")
        if self.suggestion:
            text += f"\nSuggestion: {self.suggestion}"
        return text


class ErrorHandler:
    """Collects errors so that a phase can report several problems at once."""

    def __init__(self):
        self.errors = []

    def add(self, error_type, line, column, message, suggestion=""):
        self.errors.append(CompilerError(error_type, line, column, message, suggestion))

    def has_errors(self):
        return bool(self.errors)

    def of_type(self, error_type):
        return [e for e in self.errors if e.error_type == error_type]
