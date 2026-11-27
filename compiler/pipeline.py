"""Connects the phases. Each phase runs only if the previous one passed."""

from dataclasses import dataclass, field

from .error_handler import ErrorHandler
from .interpreter import Interpreter
from .lexer import Lexer
from .parser import Parser
from .semantic_analyzer import SemanticAnalyzer
from .symbol_table import SymbolTable, TransactionLog

PASSED, FAILED, SKIPPED = "passed", "failed", "skipped"
PHASES = ("Lexical Analysis", "Syntax Analysis", "Semantic Analysis")


class BankState:
    """Everything the simulated bank remembers."""

    def __init__(self, table=None, log=None):
        self.table = table or SymbolTable()
        self.log = log or TransactionLog()


@dataclass
class CompileResult:
    errors: ErrorHandler
    phases: dict = field(default_factory=lambda: {name: SKIPPED for name in PHASES})
    tokens: list = field(default_factory=list)
    ast: object = None
    preview_table: object = None      # table as it WOULD look after running
    rejected: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    output: list = field(default_factory=list)
    executed: bool = False

    @property
    def success(self):
        return all(status == PASSED for status in self.phases.values())


def compile_source(source, bank):
    """Compile Only: runs all three phases and never changes the bank."""
    errors = ErrorHandler()
    result = CompileResult(errors)
    lexical, syntax, semantic = PHASES

    result.tokens = Lexer(source, errors).tokenize()
    if errors.has_errors():
        result.phases[lexical] = FAILED
        return result
    result.phases[lexical] = PASSED

    program = Parser(result.tokens, errors).parse()
    if errors.has_errors():
        result.phases[syntax] = FAILED
        return result
    result.phases[syntax] = PASSED
    result.ast = program

    analyzer = SemanticAnalyzer(bank.table, errors)
    passed = analyzer.analyze(program)
    result.phases[semantic] = PASSED if passed else FAILED
    result.rejected = analyzer.rejected
    result.warnings = analyzer.warnings
    if passed:
        result.preview_table = analyzer.table
    return result


def compile_and_run(source, bank):
    """Transactional execution: all statements run, or none of them do.

    Returns (result, new_bank). The caller's bank object is never modified.
    """
    result = compile_source(source, bank)

    if not result.success:
        # Keep an audit record of rejected commands. Balances do not change.
        log = bank.log.clone()
        for r in result.rejected:
            log.record(r.transaction_type, r.account_id, r.amount,
                       r.reason.replace("\n", " "), status="REJECTED")
        return result, BankState(bank.table, log)

    # Execute on copies. If anything unexpected raises, the originals survive.
    working = BankState(bank.table.clone(), bank.log.clone())
    result.output = Interpreter(working.table, working.log).execute(result.ast)
    result.executed = True
    return result, working
