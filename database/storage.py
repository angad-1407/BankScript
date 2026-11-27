"""Optional SQLite persistence for the simulated bank.

Amounts are stored as TEXT so that Decimal values stay exact.
"""

import sqlite3
from contextlib import closing
from decimal import Decimal
from pathlib import Path

from compiler.pipeline import BankState
from compiler.symbol_table import Account, SymbolTable, Transaction, TransactionLog

DEFAULT_PATH = Path(__file__).with_name("bankscript.db")

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS accounts (
        account_id TEXT PRIMARY KEY, balance TEXT, status TEXT,
        created_at TEXT, created_line INTEGER)""",
    """CREATE TABLE IF NOT EXISTS transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT, transaction_type TEXT,
        account_id TEXT, amount TEXT, status TEXT, timestamp TEXT, description TEXT)""",
)


def _connect(path):
    connection = sqlite3.connect(path)
    for statement in SCHEMA:
        connection.execute(statement)
    return connection


def save_bank(bank, path=DEFAULT_PATH):
    """Replace the saved snapshot inside ONE database transaction."""
    with closing(_connect(path)) as connection, connection:
        connection.execute("DELETE FROM accounts")
        connection.execute("DELETE FROM transactions")
        connection.executemany(
            "INSERT INTO accounts VALUES (?, ?, ?, ?, ?)",
            [(a.account_id, str(a.balance), a.status, a.created_at, a.created_line)
             for a in bank.table.accounts.values()])
        connection.executemany(
            "INSERT INTO transactions (transaction_type, account_id, amount, status, "
            "timestamp, description) VALUES (?, ?, ?, ?, ?, ?)",
            [(t.transaction_type, t.account_id, str(t.amount), t.status, t.timestamp,
              t.description) for t in bank.log.entries])


def load_bank(path=DEFAULT_PATH):
    if not Path(path).exists():
        raise FileNotFoundError("Nothing has been saved yet.")
    table = SymbolTable()
    with closing(_connect(path)) as connection:
        for row in connection.execute("SELECT * FROM accounts ORDER BY rowid"):
            table.accounts[row[0]] = Account(row[0], Decimal(row[1]), row[2], row[3], row[4])
        entries = [Transaction(r[0], r[1], Decimal(r[2]), r[3], r[4], r[5])
                   for r in connection.execute(
                       "SELECT transaction_type, account_id, amount, status, timestamp, "
                       "description FROM transactions ORDER BY id")]
    return BankState(table, TransactionLog(entries))
