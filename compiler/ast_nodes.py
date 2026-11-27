"""Abstract Syntax Tree (AST) node classes.

The AST keeps only what matters for meaning: the command and its operands.
Punctuation such as ';' is dropped. Operands stay as source text because the
parser checks STRUCTURE only; the semantic analyzer interprets the values.
"""

from dataclasses import dataclass, field


@dataclass
class Node:
    line: int
    column: int

    def label(self):
        raise NotImplementedError

    def children(self):
        """Return child nodes. A plain string is a leaf."""
        return []


@dataclass
class Program(Node):
    statements: list = field(default_factory=list)

    def label(self):
        return "PROGRAM"

    def children(self):
        return self.statements


@dataclass
class AccountCommand(Node):
    """Base class for commands whose first operand is one account ID."""
    account_id: str

    def children(self):
        return [self.account_id]


class CreateAccount(AccountCommand):
    def label(self):
        return "CREATE_ACCOUNT"


class CheckBalance(AccountCommand):
    def label(self):
        return "CHECK_BALANCE"


class TransactionHistory(AccountCommand):
    def label(self):
        return "TRANSACTION_HISTORY"


class CloseAccount(AccountCommand):
    def label(self):
        return "CLOSE_ACCOUNT"


@dataclass
class MoneyCommand(AccountCommand):
    amount: str

    def children(self):
        return [self.account_id, self.amount]


class Deposit(MoneyCommand):
    def label(self):
        return "DEPOSIT"


class Withdraw(MoneyCommand):
    def label(self):
        return "WITHDRAW"


@dataclass
class Transfer(Node):
    source: str
    destination: str
    amount: str

    def label(self):
        return "TRANSFER"

    def children(self):
        return [self.source, self.destination, self.amount]


@dataclass
class Condition(Node):
    account_id: str
    operator: str
    value: str

    def label(self):
        return self.operator

    def children(self):
        return [f"BALANCE {self.account_id}", self.value]


@dataclass
class IfStatement(Node):
    condition: Condition
    body: list

    def label(self):
        return "IF"

    def children(self):
        return [self.condition, Block(self.line, self.column, self.body)]


@dataclass
class Block(Node):
    statements: list

    def label(self):
        return "THEN"

    def children(self):
        return self.statements
