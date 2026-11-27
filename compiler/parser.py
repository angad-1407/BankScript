"""Phase 2: Syntax Analysis using a hand-written Recursive Descent Parser.

Grammar (UPPERCASE names in quotes are keywords):

    program        -> statement* EOF
    statement      -> create | deposit | withdraw | transfer | check_balance
                    | history | close | if_statement
    create         -> "CREATE_ACCOUNT" ACCOUNT_ID ";"
    deposit        -> "DEPOSIT" ACCOUNT_ID NUMBER ";"
    withdraw       -> "WITHDRAW" ACCOUNT_ID NUMBER ";"
    transfer       -> "TRANSFER" ACCOUNT_ID ACCOUNT_ID NUMBER ";"
    check_balance  -> "CHECK_BALANCE" ACCOUNT_ID ";"
    history        -> "TRANSACTION_HISTORY" ACCOUNT_ID ";"
    close          -> "CLOSE_ACCOUNT" ACCOUNT_ID ";"
    if_statement   -> "IF" condition "THEN" statement* "END" ";"
    condition      -> "BALANCE" ACCOUNT_ID OPERATOR NUMBER

Each non-terminal has its own method. The grammar is LL(1): looking at ONE
token is enough to choose the rule, so no backtracking is needed.

On an error the parser uses "panic mode" recovery: it skips to a safe point
and continues, so that several syntax errors are reported in one pass.
"""

from . import ast_nodes as ast
from .error_handler import ErrorType
from .tokens import STATEMENT_STARTERS, TokenType

OPERAND_TYPES = (TokenType.ACCOUNT_ID, TokenType.NUMBER)
COUNT_WORDS = {1: "one numerical argument", 2: "two numerical arguments",
               3: "three numerical arguments"}


class ParseError(Exception):
    """Raised to leave the current rule after an error has been recorded."""


class Parser:
    def __init__(self, tokens, error_handler):
        self.tokens = tokens          # the list always ends with an EOF token
        self.errors = error_handler
        self.position = 0

    # ---------- helper methods ----------
    @property
    def current(self):
        return self.tokens[self.position]

    @property
    def previous(self):
        return self.tokens[max(self.position - 1, 0)]

    def advance(self):
        token = self.current
        if token.type != TokenType.EOF:
            self.position += 1
        return token

    def is_keyword(self, *words):
        return self.current.type == TokenType.KEYWORD and self.current.lexeme in words

    def fail(self, token, message, suggestion=""):
        self.errors.add(ErrorType.SYNTAX, token.line, token.column, message, suggestion)
        raise ParseError()

    def expect_keyword(self, word):
        if not self.is_keyword(word):
            found = self.current.lexeme or "end of input"
            self.fail(self.current, f"Expected '{word}' but found '{found}'.", f"Add '{word}' here.")
        return self.advance()

    def expect_semicolon(self, command):
        if self.current.type == TokenType.SEMICOLON:
            self.advance()
            return
        last = self.previous
        at_boundary = (self.current.type == TokenType.EOF
                       or self.current.line > last.line
                       or self.is_keyword(*STATEMENT_STARTERS, "END"))
        if at_boundary:
            # Report the line where the ';' should have been written.
            self.errors.add(ErrorType.SYNTAX, last.line, last.column + len(last.lexeme),
                            f"Missing semicolon after {command} command.",
                            f"Add ';' after '{last.lexeme}'.")
            raise ParseError()
        self.fail(self.current,
                  f"Unexpected token '{self.current.lexeme}' in {command} command; expected ';'.",
                  "Remove the extra token(s) or check the number of arguments.")

    def synchronize(self):
        """Skip tokens until just after ';' or just before a new statement."""
        while self.current.type != TokenType.EOF:
            if self.is_keyword(*STATEMENT_STARTERS, "END"):
                return
            if self.advance().type == TokenType.SEMICOLON:
                return

    def skip_if_block(self):
        """After a bad IF header, skip the whole block to avoid follow-on errors."""
        depth = 1
        while self.current.type != TokenType.EOF and depth > 0:
            if self.is_keyword("IF"):
                depth += 1
            elif self.is_keyword("END"):
                depth -= 1
            self.advance()
        if self.current.type == TokenType.SEMICOLON:
            self.advance()

    def parse_operands(self, command, names, syntax):
        """Read exactly len(names) numeric operands."""
        values = []
        while len(values) < len(names) and self.current.type in OPERAND_TYPES:
            values.append(self.advance().lexeme)
        if len(values) < len(names):
            missing = " and ".join(names[len(values):])
            if len(names) == 3:
                message = (f"Expected {COUNT_WORDS[3]} in {command} command, "
                           f"but found {len(values)}. Missing {missing}.")
            else:
                message = f"Missing {missing} in {command} command."
            if self.current.type not in (TokenType.SEMICOLON, TokenType.EOF) \
                    and self.current.line == self.previous.line:
                message += f" Unexpected token '{self.current.lexeme}'."
            # self.previous is on the command's own line, even if ';' is missing.
            self.fail(self.previous, message, f"Correct syntax: {syntax}")
        return values

    # ---------- grammar rules ----------
    def parse(self):
        """program -> statement* EOF"""
        program = ast.Program(1, 1)
        while self.current.type != TokenType.EOF:
            statement = self.parse_statement()
            if statement is not None:
                program.statements.append(statement)
        return program

    def parse_statement(self):
        """statement -> one of the rules below, chosen by the first token."""
        rules = {
            "CREATE_ACCOUNT": self.parse_create,
            "DEPOSIT": self.parse_deposit,
            "WITHDRAW": self.parse_withdraw,
            "TRANSFER": self.parse_transfer,
            "CHECK_BALANCE": self.parse_check_balance,
            "TRANSACTION_HISTORY": self.parse_history,
            "CLOSE_ACCOUNT": self.parse_close,
            "IF": self.parse_if,
        }
        token = self.current
        if not self.is_keyword(*rules):
            self.errors.add(ErrorType.SYNTAX, token.line, token.column,
                            f"Unexpected token '{token.lexeme}'; expected a command.",
                            "Each statement must start with a command such as DEPOSIT.")
            self.advance()
            # A stray ';' is already a complete bad statement.
            if token.type != TokenType.SEMICOLON:
                self.synchronize()
            return None
        try:
            return rules[token.lexeme]()
        except ParseError:
            self.synchronize()
            return None

    def _single_account(self, node_class):
        keyword = self.advance()
        name = keyword.lexeme
        [account_id] = self.parse_operands(name, ["account ID"], f"{name} account_id;")
        self.expect_semicolon(name)
        return node_class(keyword.line, keyword.column, account_id)

    def _account_and_amount(self, node_class):
        keyword = self.advance()
        name = keyword.lexeme
        account_id, amount = self.parse_operands(
            name, ["account ID", "amount"], f"{name} account_id amount;")
        self.expect_semicolon(name)
        return node_class(keyword.line, keyword.column, account_id, amount)

    def parse_create(self):
        return self._single_account(ast.CreateAccount)

    def parse_deposit(self):
        return self._account_and_amount(ast.Deposit)

    def parse_withdraw(self):
        return self._account_and_amount(ast.Withdraw)

    def parse_transfer(self):
        keyword = self.advance()
        source, destination, amount = self.parse_operands(
            "TRANSFER", ["source account", "destination account", "amount"],
            "TRANSFER source_account destination_account amount;")
        self.expect_semicolon("TRANSFER")
        return ast.Transfer(keyword.line, keyword.column, source, destination, amount)

    def parse_check_balance(self):
        return self._single_account(ast.CheckBalance)

    def parse_history(self):
        return self._single_account(ast.TransactionHistory)

    def parse_close(self):
        return self._single_account(ast.CloseAccount)

    def parse_condition(self):
        """condition -> "BALANCE" ACCOUNT_ID OPERATOR NUMBER"""
        keyword = self.expect_keyword("BALANCE")
        syntax = "IF BALANCE account_id > amount THEN ... END;"
        [account_id] = self.parse_operands("IF", ["account ID"], syntax)
        if self.current.type != TokenType.OPERATOR:
            self.fail(self.current, "Missing comparison operator in IF condition.",
                      "Use one of  >  <  >=  <=  ==  !=")
        operator = self.advance().lexeme
        [value] = self.parse_operands("IF", ["comparison value"], syntax)
        return ast.Condition(keyword.line, keyword.column, account_id, operator, value)

    def parse_if(self):
        """if_statement -> "IF" condition "THEN" statement* "END" ";" """
        keyword = self.advance()
        try:
            condition = self.parse_condition()
            self.expect_keyword("THEN")
        except ParseError:
            self.skip_if_block()
            return None

        body = []
        while self.current.type != TokenType.EOF and not self.is_keyword("END"):
            statement = self.parse_statement()   # recursion allows nested IFs
            if statement is not None:
                body.append(statement)
        if not self.is_keyword("END"):
            self.fail(keyword, "IF block is not closed: missing 'END;'.",
                      "Add 'END;' after the last statement of the block.")
        self.advance()
        self.expect_semicolon("END")
        return ast.IfStatement(keyword.line, keyword.column, condition, body)
