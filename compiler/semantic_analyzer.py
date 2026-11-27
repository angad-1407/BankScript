"""Phase 3: Semantic Analysis.

The parser guarantees that every statement has the right SHAPE. This phase
checks that it also makes SENSE, using the symbol table.

All checks run on a TEMPORARY COPY of the table. A valid statement updates
the copy, so later statements see its effect. An invalid statement changes
nothing. The real table is never touched here.

Because BankScript has no run-time input, the temporary state at each point
is exactly the state the program will have when it runs. That is why IF
conditions can be evaluated here.
"""

import re
from dataclasses import dataclass
from decimal import Decimal

from . import ast_nodes as ast
from .error_handler import ErrorType
from .symbol_table import CLOSED, COMPARATORS, money

# Account ID format: 3 to 6 digits, not starting with 0.
ACCOUNT_ID_FORMAT = re.compile(r"[1-9][0-9]{2,5}")


@dataclass(frozen=True)
class RejectedOperation:
    """Details of a failed command, used for the audit log."""
    transaction_type: str
    account_id: str
    amount: Decimal
    reason: str


class SemanticAnalyzer:
    def __init__(self, symbol_table, error_handler):
        self.table = symbol_table.clone()     # temporary state
        self.errors = error_handler
        self.rejected = []
        self.warnings = []

    def analyze(self, program):
        if not program.statements:
            self.warnings.append("The program has no statements.")
        for statement in program.statements:
            self.visit(statement, reachable=True)
        return not self.errors.of_type(ErrorType.SEMANTIC)

    def visit(self, node, reachable):
        """reachable is False inside an IF block whose condition is false."""
        if isinstance(node, ast.IfStatement):
            self.check_if(node, reachable)
            return
        checks = {
            ast.CreateAccount: self.check_create,
            ast.Deposit: self.check_deposit,
            ast.Withdraw: self.check_withdraw,
            ast.Transfer: self.check_transfer,
            ast.CheckBalance: self.check_query,
            ast.TransactionHistory: self.check_query,
            ast.CloseAccount: self.check_close,
        }
        errors_before = len(self.errors.errors)
        checks[type(node)](node, reachable)
        if reachable and len(self.errors.errors) > errors_before:
            self._remember_rejection(node)

    def _remember_rejection(self, node):
        is_transfer = isinstance(node, ast.Transfer)
        account_id = node.source if is_transfer else node.account_id
        amount = Decimal(getattr(node, "amount", "0"))
        self.rejected.append(RejectedOperation(
            node.label(), account_id, amount, self.errors.errors[-1].message))

    # ---------- reusable rules ----------
    def error(self, node, message, suggestion=""):
        self.errors.add(ErrorType.SEMANTIC, node.line, node.column, message, suggestion)
        return False

    def valid_id(self, node, account_id):
        if ACCOUNT_ID_FORMAT.fullmatch(account_id):
            return True
        return self.error(node, f"Invalid account ID '{account_id}'.",
                          "Use 3 to 6 digits that do not start with 0, e.g. 101.")

    def positive_amount(self, node, amount):
        if Decimal(amount) > 0:
            return True
        return self.error(node, f"{node.label()} amount must be positive, got {amount}.",
                          "Use an amount greater than 0.")

    def usable_account(self, node, account_id, role="Account"):
        """The account must exist and must not be closed."""
        account = self.table.lookup(account_id)
        if account is None:
            return self.error(node, f"{role} {account_id} does not exist.",
                              f"Create it first: CREATE_ACCOUNT {account_id};")
        if account.status == CLOSED:
            return self.error(node, f"{role} {account_id} is already closed.",
                              "Use an active account.")
        return True

    def enough_balance(self, node, account_id, amount, action):
        balance = self.table.lookup(account_id).balance
        if balance >= amount:
            return True
        return self.error(
            node,
            f"Insufficient balance in account {account_id}.\n"
            f"Available balance: {money(balance)}\n"
            f"Requested {action}: {money(amount)}",
            "Deposit more money first or use a smaller amount.")

    # ---------- one check per command ----------
    # When reachable is False only the rules that do not depend on account
    # state are checked (ID format, positive amount, different accounts).
    def check_create(self, node, reachable):
        if not self.valid_id(node, node.account_id) or not reachable:
            return
        account = self.table.lookup(node.account_id)
        if account is not None:
            note = " (it is closed, and IDs cannot be reused)" if account.status == CLOSED else ""
            self.error(node, f"Duplicate account: {node.account_id} already exists{note}.",
                       "Choose a different account ID.")
            return
        self.table.create(node.account_id, node.line)

    def check_deposit(self, node, reachable):
        if not (self.valid_id(node, node.account_id)
                and self.positive_amount(node, node.amount)) or not reachable:
            return
        if self.usable_account(node, node.account_id):
            self.table.credit(node.account_id, Decimal(node.amount))

    def check_withdraw(self, node, reachable):
        if not (self.valid_id(node, node.account_id)
                and self.positive_amount(node, node.amount)) or not reachable:
            return
        amount = Decimal(node.amount)
        if (self.usable_account(node, node.account_id)
                and self.enough_balance(node, node.account_id, amount, "withdrawal")):
            self.table.debit(node.account_id, amount)

    def check_transfer(self, node, reachable):
        if not (self.valid_id(node, node.source)
                and self.valid_id(node, node.destination)
                and self.positive_amount(node, node.amount)):
            return
        if node.source == node.destination:
            self.error(node, "Invalid transfer: source and destination accounts are the same.",
                       "Use two different accounts.")
            return
        if not reachable:
            return
        amount = Decimal(node.amount)
        # Every check passes BEFORE either balance changes (no partial transfer).
        if (self.usable_account(node, node.source, "Source account")
                and self.usable_account(node, node.destination, "Destination account")
                and self.enough_balance(node, node.source, amount, "transfer")):
            self.table.debit(node.source, amount)
            self.table.credit(node.destination, amount)

    def check_query(self, node, reachable):
        """CHECK_BALANCE and TRANSACTION_HISTORY only read data."""
        if self.valid_id(node, node.account_id) and reachable:
            self.usable_account(node, node.account_id)

    def check_close(self, node, reachable):
        if not self.valid_id(node, node.account_id) or not reachable:
            return
        if not self.usable_account(node, node.account_id):
            return
        balance = self.table.lookup(node.account_id).balance
        if balance != 0:
            self.error(node, f"Cannot close account {node.account_id}: balance is "
                             f"{money(balance)}, not zero.",
                       "Withdraw or transfer the remaining balance first.")
            return
        self.table.close(node.account_id)

    def check_if(self, node, reachable):
        condition = node.condition
        taken = False
        if (self.valid_id(condition, condition.account_id) and reachable
                and self.usable_account(condition, condition.account_id)):
            balance = self.table.lookup(condition.account_id).balance
            taken = COMPARATORS[condition.operator](balance, Decimal(condition.value))
            if not taken:
                self.warnings.append(
                    f"Line {node.line}: IF condition is false (balance of "
                    f"{condition.account_id} is {money(balance)}), so the block will be skipped.")
        for statement in node.body:
            self.visit(statement, reachable=taken)
