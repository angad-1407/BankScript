"""Run with:  python -m unittest -v"""

import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from compiler.error_handler import ErrorType
from compiler.pipeline import FAILED, PASSED, SKIPPED, BankState, compile_and_run, compile_source
from database.storage import load_bank, save_bank
from utils.visualizer import to_dot, to_text

ROOT = Path(__file__).resolve().parent.parent


def run(source, bank=None):
    return compile_and_run(source, bank or BankState())


def messages(result):
    return " | ".join(e.message for e in result.errors.errors)


def balance(bank, account_id):
    return bank.table.lookup(account_id).balance


def statuses(result):
    return list(result.phases.values())


class SpecificationCases(unittest.TestCase):
    def test_1_valid_program(self):
        result, bank = run("CREATE_ACCOUNT 101; DEPOSIT 101 5000; "
                           "WITHDRAW 101 1000; CHECK_BALANCE 101;")
        self.assertTrue(result.success and result.executed)
        self.assertEqual(balance(bank, "101"), Decimal("4000"))

    def test_2_lexical_error(self):
        result, bank = run("DEPOSIT @101 5000;")
        self.assertEqual(statuses(result), [FAILED, SKIPPED, SKIPPED])
        self.assertIn("Invalid character '@'", messages(result))
        self.assertEqual(bank.table.accounts, {})

    def test_3_syntax_error(self):
        result, _ = run("DEPOSIT 101;")
        self.assertEqual(statuses(result), [PASSED, FAILED, SKIPPED])
        self.assertEqual(messages(result), "Missing amount in DEPOSIT command.")

    def test_4_insufficient_balance(self):
        result, bank = run("CREATE_ACCOUNT 101;\nWITHDRAW 101 5000;")
        self.assertEqual(statuses(result), [PASSED, PASSED, FAILED])
        self.assertIn("Insufficient balance", messages(result))
        self.assertEqual(bank.table.accounts, {})       # all-or-nothing
        self.assertEqual([t.status for t in bank.log.entries], ["REJECTED"])

    def test_5_duplicate_account(self):
        result, bank = run("CREATE_ACCOUNT 101;\nCREATE_ACCOUNT 101;")
        self.assertEqual(len(result.errors.errors), 1)
        self.assertEqual(result.errors.errors[0].line, 2)
        self.assertIn("Duplicate account", messages(result))
        self.assertEqual(bank.table.accounts, {})

    def test_6_invalid_transfer_changes_no_balance(self):
        _, bank = run("CREATE_ACCOUNT 101; CREATE_ACCOUNT 102;")
        result, after = run("TRANSFER 101 102 5000;", bank)
        self.assertFalse(result.executed)
        self.assertEqual(balance(after, "101"), 0)
        self.assertEqual(balance(after, "102"), 0)


class LexerTests(unittest.TestCase):
    def tokens(self, source):
        return [(t.lexeme, t.type.value) for t in compile_source(source, BankState()).tokens][:-1]

    def test_token_types(self):
        self.assertEqual(self.tokens("DEPOSIT 101 5000;"), [
            ("DEPOSIT", "KEYWORD"), ("101", "ACCOUNT_ID"),
            ("5000", "NUMBER"), (";", "SEMICOLON")])

    def test_transfer_has_two_account_ids(self):
        self.assertEqual([kind for _, kind in self.tokens("TRANSFER 101 102 50;")],
                         ["KEYWORD", "ACCOUNT_ID", "ACCOUNT_ID", "NUMBER", "SEMICOLON"])

    def test_comments_and_positions(self):
        result = compile_source("# a\n/* b\nc */ CREATE_ACCOUNT 101; // d", BankState())
        self.assertTrue(result.success)
        self.assertEqual((result.tokens[0].line, result.tokens[0].column), (3, 6))

    def test_bad_numbers(self):
        for bad in ["100abc", "1.2.3", "5.", ".5", "10.123", "1234567890123"]:
            result = compile_source(f"DEPOSIT 101 {bad};", BankState())
            self.assertIn("Invalid numerical format", messages(result), bad)

    def test_unknown_command_has_suggestion(self):
        result = compile_source("DEPOSTI 101 5;", BankState())
        self.assertEqual(result.errors.errors[0].suggestion, "Did you mean DEPOSIT?")

    def test_lowercase_and_open_comment(self):
        self.assertIn("Unknown command", messages(compile_source("deposit 101 5;", BankState())))
        self.assertIn("Unterminated", messages(compile_source("/* oops", BankState())))


class ParserTests(unittest.TestCase):
    def check(self, source, expected):
        result = compile_source(source, BankState())
        self.assertEqual(statuses(result), [PASSED, FAILED, SKIPPED], source)
        self.assertIn(expected, messages(result), source)

    def test_errors(self):
        self.check("TRANSFER 101 102;", "Expected three numerical arguments in TRANSFER")
        self.check("DEPOSIT;", "Missing account ID and amount")
        self.check("CHECK_BALANCE 101", "Missing semicolon")
        self.check("DEPOSIT 101 5 6;", "Unexpected token '6'")
        self.check("101;", "expected a command")
        self.check("END;", "expected a command")
        self.check(";", "expected a command")
        self.check("IF BALANCE 101 5 THEN END;", "Missing comparison operator")
        self.check("IF BALANCE 101 > 5 THEN", "missing 'END;'")

    def test_missing_semicolon_line_and_recovery(self):
        result = compile_source("DEPOSIT 101 5\nDEPOSIT 101;\n", BankState())
        self.assertEqual([e.line for e in result.errors.errors], [1, 2])

    def test_bad_if_header_gives_one_error(self):
        result = compile_source("IF BALANCE 101 5 THEN DEPOSIT 101 1; END;", BankState())
        self.assertEqual(len(result.errors.errors), 1)

    def test_empty_program(self):
        result = compile_source("  # nothing\n", BankState())
        self.assertTrue(result.success)
        self.assertTrue(result.warnings)


class SemanticTests(unittest.TestCase):
    SETUP = "CREATE_ACCOUNT 101; CREATE_ACCOUNT 102; DEPOSIT 101 100;"

    def reject(self, source, expected):
        _, bank = run(self.SETUP)
        before = bank.table.rows()
        result, after = run(source, bank)
        self.assertEqual(statuses(result), [PASSED, PASSED, FAILED], source)
        self.assertIn(expected, messages(result), source)
        self.assertEqual(after.table.rows(), before, source)

    def test_rules(self):
        self.reject("DEPOSIT 999 1;", "does not exist")
        self.reject("WITHDRAW 999 1;", "does not exist")
        self.reject("CREATE_ACCOUNT 101;", "Duplicate")
        self.reject("DEPOSIT 101 -5;", "must be positive")
        self.reject("WITHDRAW 101 0;", "must be positive")
        self.reject("WITHDRAW 101 101;", "Insufficient")
        self.reject("TRANSFER 101 999 1;", "Destination account 999 does not exist")
        self.reject("TRANSFER 999 101 1;", "Source account 999 does not exist")
        self.reject("TRANSFER 101 101 1;", "same")
        self.reject("CLOSE_ACCOUNT 101;", "not zero")
        for bad_id in ["12", "0101", "1234567", "-101", "10.5"]:
            self.reject(f"CREATE_ACCOUNT {bad_id};", "Invalid account ID")

    def test_closed_account(self):
        for command in ["DEPOSIT 102 1;", "WITHDRAW 102 1;", "TRANSFER 101 102 1;",
                        "CHECK_BALANCE 102;", "TRANSACTION_HISTORY 102;", "CLOSE_ACCOUNT 102;"]:
            self.reject("CLOSE_ACCOUNT 102; " + command, "already closed")
        self.reject("CLOSE_ACCOUNT 102; CREATE_ACCOUNT 102;", "cannot be reused")

    def test_exact_decimals(self):
        _, bank = run("CREATE_ACCOUNT 101; DEPOSIT 101 0.1; DEPOSIT 101 0.2; "
                      "WITHDRAW 101 0.3; CLOSE_ACCOUNT 101;")
        self.assertEqual(bank.table.lookup("101").status, "Closed")


class ExecutionTests(unittest.TestCase):
    def test_compile_only_changes_nothing(self):
        bank = BankState()
        result = compile_source("CREATE_ACCOUNT 101; DEPOSIT 101 5;", bank)
        self.assertEqual(bank.table.accounts, {})
        self.assertEqual(bank.log.entries, [])
        self.assertEqual(result.preview_table.lookup("101").balance, 5)

    def test_if_true_and_false(self):
        source = ("CREATE_ACCOUNT 101; DEPOSIT 101 6000;"
                  "IF BALANCE 101 > 5000 THEN WITHDRAW 101 1000; END;"
                  "IF BALANCE 101 > 5000 THEN WITHDRAW 101 1000; END;")
        result, bank = run(source)
        self.assertTrue(result.executed)
        self.assertEqual(balance(bank, "101"), 5000)
        self.assertEqual(len(result.warnings), 1)

    def test_nested_if_and_skipped_block_rules(self):
        result, _ = run("CREATE_ACCOUNT 101; IF BALANCE 101 == 0 THEN "
                        "IF BALANCE 101 > 1 THEN WITHDRAW 101 99; END; END;")
        self.assertTrue(result.executed)       # skipped code ignores balances
        result, _ = run("CREATE_ACCOUNT 101; IF BALANCE 101 > 1 THEN DEPOSIT 101 -1; END;")
        self.assertIn("must be positive", messages(result))   # static rules still apply

    def test_sqlite_round_trip(self):
        _, bank = run("CREATE_ACCOUNT 101; DEPOSIT 101 250.75;")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bank.db"
            save_bank(bank, path)
            save_bank(bank, path)
            loaded = load_bank(path)
        self.assertEqual(loaded.table.accounts, bank.table.accounts)
        self.assertEqual(loaded.log.entries, bank.log.entries)


class MissingSaveTests(unittest.TestCase):
    def test_loading_without_a_save_fails_clearly(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(FileNotFoundError):
                load_bank(Path(folder) / "none.db")


class ExampleAndVisualTests(unittest.TestCase):
    def test_examples(self):
        expected = {"valid_program": [PASSED, PASSED, PASSED],
                    "syntax_errors": [PASSED, FAILED, SKIPPED],
                    "semantic_errors": [PASSED, PASSED, FAILED]}
        for name, phases in expected.items():
            source = (ROOT / "examples" / f"{name}.txt").read_text(encoding="utf-8")
            self.assertEqual(statuses(compile_source(source, BankState())), phases, name)

    def test_tree_views(self):
        tree = compile_source("DEPOSIT 101 5000;", BankState()).ast.statements[0]
        self.assertEqual(to_text(tree), "DEPOSIT\n├── 101\n└── 5000")
        self.assertIn('label="DEPOSIT"', to_dot(tree))


if __name__ == "__main__":
    unittest.main()
