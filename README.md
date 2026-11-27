# BankScript: A Banking Transaction Command Language Compiler

> Educational simulation only. It never connects to real banks or payment services.

## Setup

Needs Python 3.10 or newer (the compiler was tested on 3.13).

```bash
cd BankScript
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Streamlit opens the app in your browser (usually http://localhost:8501).
Run the tests (they do not need Streamlit):

```bash
python -m unittest -v
```

## Architecture

```text
source ─► Lexer ─► tokens ─► Parser ─► AST ─► Semantic Analyzer ─► Interpreter
          lexer.py           parser.py        semantic_analyzer.py  interpreter.py
             │                  │                  │ (temporary copy)  │ (copy, then commit)
             └──────────── error_handler.py ───────┘            symbol_table.py
```

A phase runs only if the one before it passed. Each phase reports as many of
its own errors as it can.

| File | Responsibility |
|---|---|
| `compiler/tokens.py` | Token types, keywords, account-ID positions |
| `compiler/lexer.py` | Phase 1: regular-expression scanner |
| `compiler/ast_nodes.py` | AST node classes |
| `compiler/parser.py` | Phase 2: recursive descent parser |
| `compiler/semantic_analyzer.py` | Phase 3: rule checking |
| `compiler/symbol_table.py` | Accounts and transaction log |
| `compiler/interpreter.py` | Executes a validated AST |
| `compiler/pipeline.py` | Runs the phases in order (added so `app.py` holds only UI code) |
| `compiler/error_handler.py` | Common error format |
| `database/storage.py` | Optional SQLite snapshot |
| `utils/visualizer.py` | AST to Graphviz DOT and text |
| `app.py` | Streamlit interface |
| `tests/test_compiler.py` | Automated tests |

## Tokens

| Token type | Meaning | Example |
|---|---|---|
| KEYWORD | Reserved word (case-sensitive) | `DEPOSIT`, `IF` |
| ACCOUNT_ID | Number in an account position | `101` |
| NUMBER | Any other number | `5000`, `-5`, `250.75` |
| OPERATOR | `>` `<` `>=` `<=` `==` `!=` | `>` |
| SEMICOLON | Statement terminator | `;` |
| EOF | End of input (hidden in the UI) | |

Whitespace and comments (`#`, `//`, `/* */`) produce no tokens.

## Grammar

```text
program        → statement* EOF
statement      → create | deposit | withdraw | transfer
               | check_balance | history | close | if_statement
create         → CREATE_ACCOUNT ACCOUNT_ID ;
deposit        → DEPOSIT ACCOUNT_ID NUMBER ;
withdraw       → WITHDRAW ACCOUNT_ID NUMBER ;
transfer       → TRANSFER ACCOUNT_ID ACCOUNT_ID NUMBER ;
check_balance  → CHECK_BALANCE ACCOUNT_ID ;
history        → TRANSACTION_HISTORY ACCOUNT_ID ;
close          → CLOSE_ACCOUNT ACCOUNT_ID ;
if_statement   → IF condition THEN statement* END ;
condition      → BALANCE ACCOUNT_ID OPERATOR NUMBER
```

The parser also accepts a NUMBER token where it expects an ACCOUNT_ID (and the
reverse), because both are numeric. The lexer has already labelled each one by
position.

## Design decisions

1. **ACCOUNT_ID vs NUMBER.** They look the same, so the lexer remembers the last
   keyword to know how many of the next numbers are account IDs.
2. **Account ID format:** 3 to 6 digits, not starting with 0 (semantic rule).
3. **Negative numbers** are valid tokens, so the semantic phase can reject them.
4. **Money uses `Decimal`**, so `0.1 + 0.2` is exactly `0.3`. Maximum 12 digits
   and 2 decimal places.
5. **All or nothing.** If any statement is invalid, none of the program runs.
   In "duplicate account", the first statement is *valid* but is not executed.
6. **Rejected commands** found by the semantic phase are logged as `REJECTED`
   during Run. Compile Only logs nothing. Lexical and syntax errors are not
   transactions, so they are not logged.
7. **Closed accounts** reject every operation, including balance and history
   queries. Past records stay visible in the UI log. IDs are never reused.
8. **Transfers** create two log entries: `TRANSFER_OUT` and `TRANSFER_IN`.
9. **IF blocks.** BankScript has no run-time input, so semantic analysis knows
   the exact balance and can evaluate each condition. A skipped block is still
   checked for syntax, ID format, positive amounts and same-account transfers,
   but not for rules that depend on account state.
10. **Errors per statement:** the semantic phase reports the first broken rule
    in each statement.

## Using the app

- **Compile** runs all three phases against the current bank without changing it.
  The Symbol Table tab also shows a preview.
- **Run** compiles, then executes only if everything passed.
- The bank keeps its data between runs. Running the sample twice therefore gives
  "duplicate account" errors. Use **Reset bank** in the sidebar to start again.
- **Clear** empties the editor and results. It does not reset the bank.
- SQLite is off by default. When on, each Run overwrites `database/bankscript.db`.
  It is meant for one local user.

## Test cases from the specification

Start each with an empty bank.

| # | Program | Result |
|---|---|---|
| 1 | create, deposit 5000, withdraw 1000, check | All pass; balance ₹4000 |
| 2 | `DEPOSIT @101 5000;` | Lexical error; later phases skipped |
| 3 | `DEPOSIT 101;` | Syntax error: missing amount |
| 4 | create, withdraw 5000 | Semantic error: insufficient balance |
| 5 | create 101 twice | Semantic error on line 2 |
| 6 | create 101 and 102, transfer 5000 | Rejected; no balance changes |

To show test 6 with visible accounts, Run the two `CREATE_ACCOUNT` lines first,
then Run the `TRANSFER` line separately. Both balances stay ₹0.

## Viva questions

**Why regular expressions for the lexer?** Tokens form a regular language. Named
groups tell us which pattern matched. The order matters: `>=` before `>`.

**Why does `100abc` give one error?** The number pattern takes the whole chunk
(longest match) and validates it afterwards.

**Why recursive descent?** Each non-terminal maps to one function, so the code
mirrors the grammar.

**Is the grammar LL(1)?** Yes. The next token always picks the alternative: the
command keyword picks the statement, and `END` or end of input stops a
`statement*` loop.

**Is there left recursion?** No. Left recursion would make a recursive descent
parser call itself forever. Repetition is written as `statement*` and coded as a
loop.

**Where is recursion actually used?** `parse_statement → parse_if →
parse_statement`, which allows nested IF blocks.

**What is panic-mode recovery?** After an error the parser skips to after the
next `;` or to the next command, then continues.

**AST vs parse tree?** A parse tree has every grammar symbol. Our AST drops
punctuation and helper rules. This project builds the AST only.

**Why is "insufficient balance" not a syntax error?** The statement's structure
is correct. Whether it is allowed depends on stored state, which a context-free
grammar cannot express.

**Why a temporary symbol table?** Later statements must see the effects of
earlier ones, but nothing real may change until the whole program is valid.

**Is this really a compiler?** It has a compiler's front end (three analysis
phases). It then *interprets* the AST. It does not generate machine or
intermediate code.
