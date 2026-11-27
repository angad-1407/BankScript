"""BankScript: Streamlit front end.

This file contains only user-interface code. All compiler logic lives in the
compiler/ package.
"""

from pathlib import Path

import streamlit as st

from compiler.error_handler import ErrorType
from compiler.pipeline import (FAILED, PASSED, PHASES, BankState, compile_and_run,
                               compile_source)
from compiler.tokens import TokenType
from database.storage import load_bank, save_bank
from utils.visualizer import to_dot, to_text

EXAMPLES = Path(__file__).parent / "examples"
SAMPLES = {"Valid program": "valid_program.txt",
           "Syntax errors": "syntax_errors.txt",
           "Semantic errors": "semantic_errors.txt"}

st.set_page_config(page_title="BankScript", page_icon="🏦", layout="wide")

# st.session_state keeps data alive between Streamlit reruns.
st.session_state.setdefault("bank", BankState())
st.session_state.setdefault("code", "")
st.session_state.setdefault("result", None)
st.session_state.setdefault("mode", None)
st.session_state.setdefault("compiled_code", None)


# ---------- button callbacks (they run before the page is redrawn) ----------
def clear_results():
    st.session_state.result = None
    st.session_state.mode = None
    st.session_state.compiled_code = None


def clear_editor():
    st.session_state.code = ""
    clear_results()


def load_sample():
    file_name = SAMPLES[st.session_state.sample]
    st.session_state.code = (EXAMPLES / file_name).read_text(encoding="utf-8")
    clear_results()


def do_compile():
    st.session_state.result = compile_source(st.session_state.code, st.session_state.bank)
    st.session_state.mode = "compile"
    st.session_state.compiled_code = st.session_state.code


def do_run():
    result, new_bank = compile_and_run(st.session_state.code, st.session_state.bank)
    st.session_state.bank = new_bank
    st.session_state.result = result
    st.session_state.mode = "run"
    st.session_state.compiled_code = st.session_state.code
    if st.session_state.get("persist"):
        try:
            save_bank(new_bank)
        except Exception as problem:   # keep the app usable if the disk fails
            st.session_state.storage_message = ("error", f"Could not save: {problem}")


def reset_bank():
    st.session_state.bank = BankState()
    clear_results()


def load_saved_bank():
    try:
        st.session_state.bank = load_bank()
        st.session_state.storage_message = ("success", "Loaded the saved bank data.")
        clear_results()
    except Exception as problem:
        st.session_state.storage_message = ("error", f"Could not load: {problem}")


# ---------- header ----------
st.title("🏦 BankScript")
st.subheader("Banking Transaction Language Compiler")
st.write("Write banking commands, watch them pass through lexical, syntax and semantic "
         "analysis, then run them in a simulated bank.")
st.caption("Educational simulation only. It is not connected to any real bank or payment service.")

with st.sidebar:
    st.header("Simulated bank")
    st.button("Reset bank", on_click=reset_bank,
              help="Removes all accounts and history from this session.")
    st.checkbox("Save to SQLite after each Run", key="persist",
                help="Overwrites the saved snapshot with this session's bank.")
    st.button("Load saved bank", on_click=load_saved_bank)
    if "storage_message" in st.session_state:
        kind, text = st.session_state.pop("storage_message")
        getattr(st, kind)(text)
    st.header("Quick reference")
    st.code("""CREATE_ACCOUNT id;
DEPOSIT id amount;
WITHDRAW id amount;
TRANSFER from to amount;
CHECK_BALANCE id;
TRANSACTION_HISTORY id;
CLOSE_ACCOUNT id;

IF BALANCE id > amount THEN
  ...
END;

# comment   // comment
/* block comment */""", language="text")

# ---------- code editor ----------
st.markdown("#### Code editor")
st.text_area("BankScript source code", key="code", height=300,
             placeholder="CREATE_ACCOUNT 101;\nDEPOSIT 101 5000;")

buttons = st.columns(4)
buttons[0].button("🔍 Compile", on_click=do_compile)
buttons[1].button("▶️ Run", on_click=do_run, type="primary")
buttons[2].button("🧹 Clear", on_click=clear_editor)
buttons[3].button("📄 Load Sample Program", on_click=load_sample)
st.selectbox("Sample to load", list(SAMPLES), key="sample")

result = st.session_state.result
bank = st.session_state.bank

if result is not None and st.session_state.code != st.session_state.compiled_code:
    st.warning("The code has changed. The results below are for the previous version.")

# ---------- compiler pipeline ----------
st.markdown("#### Compiler pipeline")
for column, phase in zip(st.columns(3), PHASES):
    status = result.phases[phase] if result else None
    with column:
        if status == PASSED:
            st.success(f"✅ {phase}: PASSED")
        elif status == FAILED:
            st.error(f"❌ {phase}: FAILED")
        elif status:
            st.warning(f"⏭️ {phase}: SKIPPED")
        else:
            st.info(f"⏳ {phase}: waiting")

if result is not None:
    if not result.success:
        message = "Compilation failed. No command was executed."
        if st.session_state.mode == "run" and result.rejected:
            message += " Rejected commands were added to the transaction log."
        st.error(message)
    elif result.executed:
        st.success("Program executed successfully.")
    else:
        st.success("Compilation successful. Account balances were not changed.")
    for warning in result.warnings:
        st.warning(warning)

tab_tokens, tab_ast, tab_table, tab_errors, tab_output = st.tabs(
    ["Tokens", "AST", "Symbol Table", "Diagnostics", "Execution Output"])

with tab_tokens:
    if result is None:
        st.info("Compile a program to see its tokens.")
    else:
        if result.phases[PHASES[0]] == FAILED:
            st.warning("Only the valid tokens are listed. See Diagnostics for the rest.")
        visible = [t for t in result.tokens if t.type != TokenType.EOF]
        st.dataframe([{"No.": number, "Lexeme": t.lexeme, "Token Type": t.type.value,
                       "Line": t.line, "Column": t.column}
                      for number, t in enumerate(visible, start=1)], hide_index=True)

with tab_ast:
    if result is None or result.ast is None:
        st.info("The AST appears after syntax analysis passes.")
    else:
        statements = result.ast.statements
        if not statements:
            st.info("The program is empty.")
        else:
            # Showing one statement at a time keeps big programs readable.
            choices = ["Whole program"] + [
                f"{i}. {s.label()} (line {s.line})" for i, s in enumerate(statements, start=1)]
            choice = st.selectbox("Show", choices)
            root = (result.ast if choice == choices[0]
                    else statements[choices.index(choice) - 1])
            st.graphviz_chart(to_dot(root))
            with st.expander("Text view"):
                st.code(to_text(root), language="text")

with tab_table:
    st.markdown("**Current bank (committed data)**")
    if bank.table.accounts:
        st.dataframe(bank.table.rows(), hide_index=True)
    else:
        st.info("No accounts yet.")
    if st.session_state.mode == "compile" and result.preview_table is not None:
        st.markdown("**Preview: state if this program is run (not saved)**")
        if result.preview_table.accounts:
            st.dataframe(result.preview_table.rows(), hide_index=True)
        else:
            st.info("No accounts.")

with tab_errors:
    if result is None:
        st.info("No diagnostics yet.")
    else:
        for phase, error_type in zip(PHASES, ErrorType):
            st.markdown(f"**{error_type.value.title()}s**")
            found = result.errors.of_type(error_type)
            if found:
                for problem in found:
                    st.error(error_type.value)
                    st.code(str(problem), language="text")
            elif result.phases[phase] == PASSED:
                st.success("None")
            else:
                st.warning("Not checked because an earlier phase failed.")

with tab_output:
    st.markdown("**Program output**")
    if result is not None and result.executed and result.output:
        st.code("\n".join(result.output), language="text")
    else:
        st.info("Press Run with a valid program to see output.")
    st.markdown("**Transaction log**")
    if bank.log.entries:
        st.dataframe([t.row() for t in bank.log.entries], hide_index=True)
    else:
        st.info("No transactions yet.")
