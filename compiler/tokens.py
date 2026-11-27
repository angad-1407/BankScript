"""Token definitions shared by the lexer and the parser."""

from dataclasses import dataclass
from enum import Enum


class TokenType(Enum):
    KEYWORD = "KEYWORD"
    ACCOUNT_ID = "ACCOUNT_ID"
    NUMBER = "NUMBER"
    OPERATOR = "OPERATOR"      # used only in IF conditions
    SEMICOLON = "SEMICOLON"
    EOF = "EOF"                # marks the end of input for the parser


# Keywords that can begin a statement.
COMMANDS = (
    "CREATE_ACCOUNT",
    "DEPOSIT",
    "WITHDRAW",
    "TRANSFER",
    "CHECK_BALANCE",
    "TRANSACTION_HISTORY",
    "CLOSE_ACCOUNT",
)
STATEMENT_STARTERS = COMMANDS + ("IF",)

# All reserved words of the language.
KEYWORDS = STATEMENT_STARTERS + ("BALANCE", "THEN", "END")

# How many of the numbers that follow a keyword are account IDs.
# "101" and "5000" look identical, so only their POSITION tells them apart.
ACCOUNT_ID_SLOTS = {
    "CREATE_ACCOUNT": 1,
    "DEPOSIT": 1,
    "WITHDRAW": 1,
    "TRANSFER": 2,
    "CHECK_BALANCE": 1,
    "TRANSACTION_HISTORY": 1,
    "CLOSE_ACCOUNT": 1,
    "BALANCE": 1,
}


@dataclass(frozen=True)
class Token:
    type: TokenType
    lexeme: str    # the exact text found in the source
    line: int      # starts at 1
    column: int    # starts at 1
