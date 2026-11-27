"""Turns the AST into pictures.

to_dot() produces Graphviz DOT text. Streamlit draws it in the browser, so no
extra Graphviz installation is needed. to_text() gives a plain-text tree.
"""


def _escape(text):
    return text.replace("\\", "\\\\").replace('"', '\\"')


def to_dot(root):
    lines = ["digraph AST {",
             '  node [shape=box, style="rounded,filled", fontname="Helvetica", '
             'fillcolor="#E8F0FE", color="#3B6FB6"];',
             '  edge [color="#8899AA"];',
             "  ordering=out;"]       # keep operands in left-to-right order
    counter = 0

    def walk(node):
        nonlocal counter
        name = f"n{counter}"
        counter += 1
        is_leaf = isinstance(node, str)
        label = node if is_leaf else node.label()
        extra = ', fillcolor="#FFF4D6", color="#B8860B"' if is_leaf else ""
        lines.append(f'  {name} [label="{_escape(label)}"{extra}];')
        if not is_leaf:
            for child in node.children():
                child_name = walk(child)
                lines.append(f"  {name} -> {child_name};")
        return name

    walk(root)
    lines.append("}")
    return "\n".join(lines)


def to_text(root):
    lines = [root.label()]

    def walk(node, prefix):
        children = node.children()
        for index, child in enumerate(children):
            last = index == len(children) - 1
            is_leaf = isinstance(child, str)
            lines.append(prefix + ("└── " if last else "├── ")
                         + (child if is_leaf else child.label()))
            if not is_leaf:
                walk(child, prefix + ("    " if last else "│   "))

    walk(root, "")
    return "\n".join(lines)
