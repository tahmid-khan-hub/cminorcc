from cminor.ast_nodes import Call
from cminor.symbols import SymbolTable

def format_symbols(table: SymbolTable) -> str:
    out: list[str] = []

    out.append("Functions")
    for f in table.functions.values():
        status = "defined" if f.defined else "declared only"
        out.append(f"  {f.name}  {f.ret_type}({f.param_count} int param(s))  " f"uid={f.uid}  @{f.line}:{f.col}  {status}")

    out.append("Variables")
    current = None
    for v in table.all_vars:
        if v.scope_id != current:
            current = v.scope_id
            out.append(f"  scope {v.scope_id} (depth {v.depth})")
        out.append(f"    {v.name}  {v.kind}  uid={v.uid}  @{v.line}:{v.col}")

    out.append("Uses")
    for u in sorted(table.uses, key=lambda n: (n.span.line, n.span.col)):
        s = u.symbol
        what = "call" if isinstance(u, Call) else "use"
        out.append(f"  @{u.span.line}:{u.span.col}  {what} {u.name} -> " f"uid={s.uid} ({s.kind} declared @{s.line}:{s.col})")

    return "\n".join(out)