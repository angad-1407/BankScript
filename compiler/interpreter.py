"""Execution stage: walks the AST and performs the banking operations.

It must only be given a program that has passed semantic analysis.
"""

from decimal import Decimal

from . import ast_nodes as ast
from .symbol_table import COMPARATORS, money


class Interpreter:
    def __init__(self, symbol_table, transaction_log):
        self.table = symbol_table
        self.log = transaction_log
        self.output = []       # messages shown to the user

    def execute(self, program):
        for statement in program.statements:
            self.run(statement)
        return self.output

    def run(self, node):
        handlers = {
            ast.CreateAccount: self.run_create,
            ast.Deposit: self.run_deposit,
            ast.Withdraw: self.run_withdraw,
            ast.Transfer: self.run_transfer,
            ast.CheckBalance: self.run_check_balance,
            ast.TransactionHistory: self.run_history,
            ast.CloseAccount: self.run_close,
            ast.IfStatement: self.run_if,
        }
        handlers[type(node)](node)

    def say(self, node, message):
        self.output.append(f"Line {node.line}: {message}")

    def balance(self, account_id):
        return money(self.table.lookup(account_id).balance)

    def run_create(self, node):
        self.table.create(node.account_id, node.line)
        self.log.record("CREATE_ACCOUNT", node.account_id, Decimal("0"), "Account created")
        self.say(node, f"Account {node.account_id} created.")

    def run_deposit(self, node):
        amount = Decimal(node.amount)
        self.table.credit(node.account_id, amount)
        self.log.record("DEPOSIT", node.account_id, amount, "Amount deposited")
        self.say(node, f"Deposited {money(amount)} into {node.account_id}. "
                       f"Balance: {self.balance(node.account_id)}")

    def run_withdraw(self, node):
        amount = Decimal(node.amount)
        self.table.debit(node.account_id, amount)
        self.log.record("WITHDRAW", node.account_id, amount, "Amount withdrawn")
        self.say(node, f"Withdrew {money(amount)} from {node.account_id}. "
                       f"Balance: {self.balance(node.account_id)}")

    def run_transfer(self, node):
        amount = Decimal(node.amount)
        self.table.debit(node.source, amount)
        self.table.credit(node.destination, amount)
        # One log entry for each side of the transfer.
        self.log.record("TRANSFER_OUT", node.source, amount, f"Sent to {node.destination}")
        self.log.record("TRANSFER_IN", node.destination, amount, f"Received from {node.source}")
        self.say(node, f"Transferred {money(amount)} from {node.source} to {node.destination}. "
                       f"Balances: {node.source} = {self.balance(node.source)}, "
                       f"{node.destination} = {self.balance(node.destination)}")

    def run_check_balance(self, node):
        self.say(node, f"Balance of account {node.account_id}: {self.balance(node.account_id)}")

    def run_history(self, node):
        self.say(node, f"Transaction history of account {node.account_id}:")
        for t in self.log.for_account(node.account_id):
            self.output.append(f"    {t.timestamp} | {t.transaction_type} | {money(t.amount)} "
                               f"| {t.status} | {t.description}")

    def run_close(self, node):
        self.table.close(node.account_id)
        self.log.record("CLOSE_ACCOUNT", node.account_id, Decimal("0"), "Account closed")
        self.say(node, f"Account {node.account_id} closed.")

    def run_if(self, node):
        condition = node.condition
        balance = self.table.lookup(condition.account_id).balance
        if COMPARATORS[condition.operator](balance, Decimal(condition.value)):
            self.say(node, "IF condition is true; running the block.")
            for statement in node.body:
                self.run(statement)
        else:
            self.say(node, "IF condition is false; block skipped.")
