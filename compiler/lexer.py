"""Phase 1: Lexical Analysis.

The lexer scans the source from left to right. At each position it tries one
master regular expression made of named groups. The group that matches tells
us what kind of text (lexeme) we have found.
"""

import difflib
import re

from .error_handler import ErrorType
from .tokens import ACCOUNT_ID_SLOTS, KEYWORDS, Token, TokenType

# ORDER MATTERS: the first alternative that matches wins.
TOKEN_PATTERNS = [
    ("BLOCK_COMMENT", r"/\*(?:.|\n)*?\*/"),
    ("OPEN_COMMENT", r"/\*(?:.|\n)*"),            # "/*" that is never closed
    ("LINE_COMMENT", r"(?:#|//)[^\n]*"),
    ("NEWLINE", r"\n"),
    ("WHITESPACE", r"[ \t\r\f\v]+"),
    # Grab the WHOLE number-like chunk (e.g. "100abc" or "1.2.3") so that it
    # is reported as one bad number instead of being split into two tokens.
    ("NUMBER_LIKE", r"-?\.?[0-9](?:[A-Za-z0-9_.])*"),
    ("WORD", r"[A-Za-z_][A-Za-z0-9_]*"),
    ("OPERATOR", r">=|<=|==|!=|>|<"),             # two-character ones first
    ("SEMICOLON", r";"),
    ("MISMATCH", r"."),                           # anything else is invalid
]
MASTER_PATTERN = re.compile("|".join(f"(?P<{name}>{regex})" for name, regex in TOKEN_PATTERNS))

# Optional minus sign, at most 12 digits, then at most 2 decimal places.
# A minus sign is accepted here so that the SEMANTIC phase can reject
# negative amounts with a meaningful message.
VALID_NUMBER = re.compile(r"-?[0-9]{1,12}(?:\.[0-9]{1,2})?")


class Lexer:
    def __init__(self, source, error_handler):
        self.source = source
        self.errors = error_handler

    def tokenize(self):
        tokens = []
        line = 1
        line_start = 0          # index where the current line begins
        position = 0
        id_slots_left = 0       # how many upcoming numbers are account IDs

        while position < len(self.source):
            match = MASTER_PATTERN.match(self.source, position)
            kind = match.lastgroup
            lexeme = match.group()
            column = position - line_start + 1

            if kind == "NUMBER_LIKE":
                if VALID_NUMBER.fullmatch(lexeme):
                    if id_slots_left > 0:
                        token_type = TokenType.ACCOUNT_ID
                        id_slots_left -= 1
                    else:
                        token_type = TokenType.NUMBER
                    tokens.append(Token(token_type, lexeme, line, column))
                else:
                    self.errors.add(
                        ErrorType.LEXICAL, line, column,
                        f"Invalid numerical format '{lexeme}'.",
                        "Use up to 12 digits with at most 2 decimal places, e.g. 5000 or 250.75.")
            elif kind == "WORD":
                if lexeme in KEYWORDS:
                    tokens.append(Token(TokenType.KEYWORD, lexeme, line, column))
                    id_slots_left = ACCOUNT_ID_SLOTS.get(lexeme, 0)
                else:
                    self._report_unknown_word(lexeme, line, column)
            elif kind == "OPERATOR":
                tokens.append(Token(TokenType.OPERATOR, lexeme, line, column))
            elif kind == "SEMICOLON":
                tokens.append(Token(TokenType.SEMICOLON, lexeme, line, column))
                id_slots_left = 0
            elif kind == "OPEN_COMMENT":
                self.errors.add(ErrorType.LEXICAL, line, column,
                                "Unterminated block comment.", "Close the comment with */")
            elif kind == "MISMATCH":
                suggestion = f"Remove the character '{lexeme}'."
                if lexeme == ",":
                    suggestion = "Do not use commas. Write 5000 (not 5,000) and separate arguments with spaces."
                self.errors.add(ErrorType.LEXICAL, line, column,
                                f"Invalid character '{lexeme}'.", suggestion)
            # Whitespace and comments produce no token.

            # Keep the line number correct, including inside block comments.
            newlines = lexeme.count("\n")
            if newlines:
                line += newlines
                line_start = position + lexeme.rindex("\n") + 1
            position = match.end()

        tokens.append(Token(TokenType.EOF, "", line, len(self.source) - line_start + 1))
        return tokens

    def _report_unknown_word(self, word, line, column):
        if word.upper() in KEYWORDS:
            suggestion = f"Keywords are case-sensitive. Write {word.upper()}."
        else:
            close = difflib.get_close_matches(word.upper(), KEYWORDS, n=1)
            suggestion = (f"Did you mean {close[0]}?" if close
                          else "Use one of the supported BankScript commands.")
        self.errors.add(ErrorType.LEXICAL, line, column,
                        f"Unknown command or word '{word}'.", suggestion)
