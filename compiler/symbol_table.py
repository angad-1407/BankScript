"""The symbol table (account table) and the transaction log."""

import copy
import operator
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

ACTIVE = "Active"
CLOSED = "Closed"

COMPARATORS = {">": operator.gt, "<": operator.lt, ">=": operator.ge,
               "<=": operator.le, "==": operator.eq, "!=": operator.ne}


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def money(amount):
    """Format a Decimal as rupees: ₹4000 or ₹250.75"""
    if amount == amount.to_integral_value():
        return f"₹{int(amount)}"
    return f"₹{amount:.2f}"


@dataclass
class Account:
    account_id: str
    balance: Decimal      # Decimal avoids floating-point errors with money
    status: str
    created_at: str
    created_line: int


class SymbolTable:
    """Maps account ID -> Account.

    The methods below only change data. All rule checking is done earlier by
    the semantic analyzer.
    """

    def __init__(self):
        self.accounts = {}

    def lookup(self, account_id):
        return self.accounts.get(account_id)

    def create(self, account_id, line):
        self.accounts[account_id] = Account(account_id, Decimal("0"), ACTIVE, now(), line)

    def credit(self, account_id, amount):
        self.accounts[account_id].balance += amount

    def debit(self, account_id, amount):
        self.accounts[account_id].balance -= amount

    def close(self, account_id):
        self.accounts[account_id].status = CLOSED

    def clone(self):
        """An independent copy, used as the temporary state."""
        return copy.deepcopy(self)

    def rows(self):
        return [{"Account ID": a.account_id, "Balance": money(a.balance), "Status": a.status,
                 "Created At": a.created_at, "Created On Line": a.created_line}
                for a in self.accounts.values()]


@dataclass(frozen=True)
class Transaction:
    transaction_type: str
    account_id: str
    amount: Decimal
    status: str           # SUCCESS or REJECTED
    timestamp: str
    description: str

    def row(self):
        return {"Type": self.transaction_type, "Account ID": self.account_id,
                "Amount": money(self.amount), "Status": self.status,
                "Timestamp": self.timestamp, "Description": self.description}


class TransactionLog:
    def __init__(self, entries=None):
        self.entries = list(entries or [])

    def record(self, transaction_type, account_id, amount, description, status="SUCCESS"):
        self.entries.append(Transaction(transaction_type, account_id, amount,
                                        status, now(), description))

    def for_account(self, account_id):
        return [t for t in self.entries if t.account_id == account_id]

    def clone(self):
        return TransactionLog(self.entries)   # entries are immutable
