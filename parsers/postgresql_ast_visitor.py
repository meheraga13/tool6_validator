import re
from typing import List, Dict, Any, Optional
from antlr4 import InputStream, CommonTokenStream
from generated.PostgreSQLLexer import PostgreSQLLexer
from generated.PostgreSQLParser import PostgreSQLParser
from generated.PostgreSQLParserVisitor import PostgreSQLParserVisitor


class PgAstVisitor(PostgreSQLParserVisitor):
    def __init__(self):
        super().__init__()

    # Entry point
    def visitRoot(self, ctx: PostgreSQLParser.RootContext) -> List[Dict[str, Any]]:
        return self.visit(ctx.stmtblock()) if ctx and ctx.stmtblock() else []

    def visitStmtblock(self, ctx: PostgreSQLParser.StmtblockContext) -> List[Dict[str, Any]]:
        return self.visit(ctx.stmtmulti()) if ctx and ctx.stmtmulti() else []

    def visitStmtmulti(self, ctx: PostgreSQLParser.StmtmultiContext) -> List[Dict[str, Any]]:
        results = []
        if ctx:
            for stmt in ctx.stmt():
                res = self.visit(stmt)
                if res:
                    if isinstance(res, list):
                        results.extend(res)
                    else:
                        results.append(res)
        return results

    # Function/procedure definition
    def visitCreatefunctionstmt(self, ctx: PostgreSQLParser.CreatefunctionstmtContext) -> List[Dict[str, Any]]:
        proc_name = ctx.func_name().getText() if ctx.func_name() else "unknown"
        proc_name = proc_name.lower()  # consistent formatting

        # Determine type (FUNCTION or PROCEDURE)
        text_upper = ctx.getText().upper()
        node_type = "PROCEDURE" if "PROCEDURE" in text_upper else "FUNCTION"

        # Parameters
        params = []
        if ctx.func_args_with_defaults():
            arg_list_ctx = ctx.func_args_with_defaults()
            arg_nodes = getattr(arg_list_ctx, "func_arg_default", None) or getattr(arg_list_ctx, "func_arg_with_default", [])
            if arg_nodes is None:
                arg_nodes = []
            for arg_ctx in arg_nodes:
                param = self.visit(arg_ctx)
                if param:
                    params.append(param)

        # Return type (fallback VOID)
        ret_type = ctx.func_return().getText() if ctx.func_return() else "VOID"
        ret_type = ret_type.upper()

        variables = []
        statements = []

        # Extract body from AS clauses
        if ctx.createfunc_opt_list():
            for opt_item in ctx.createfunc_opt_list().createfunc_opt_item():
                if hasattr(opt_item, "func_as") and opt_item.func_as():
                    body_text = opt_item.func_as().getText()
                    body_text_clean = self._clean_dollar_quotes(body_text)
                    nested_ast = self._parse_function_body(body_text_clean)
                    variables = nested_ast.get("variables", [])
                    statements = nested_ast.get("statements", [])

        return [{
            "type": node_type,
            "name": proc_name,
            "params": params,
            "return_type": ret_type,
            "variables": variables,
            "statements": statements,
        }]

    # Parameter parsing: include name, type, mode, optional default
    def visitFunc_arg_with_default(self, ctx: PostgreSQLParser.Func_arg_with_defaultContext) -> Optional[Dict[str, Any]]:
        arg = ctx.func_arg()
        if not arg:
            return None

        name = arg.param_name().getText() if arg.param_name() else None
        if name:
            name = name.lower()
        typ = arg.func_type().getText() if arg.func_type() else None
        if typ:
            typ = typ.upper()

        mode_ctx = arg.arg_class()
        mode = mode_ctx.getText().upper() if mode_ctx else "IN"
        if mode not in {"IN", "OUT", "INOUT"}:
            mode = "IN"  # default/fallback normalization

        param = {"name": name or "unknown", "type": typ or "unknown", "mode": mode}

        # Optional default value
        if ctx.DEFAULT() or ctx.EQUAL():
            default_expr = getattr(ctx, "default_expr", None)
            if default_expr is None:
                # Try to find default expression manually
                default_expr = None
                for c in ctx.getChildren():
                    if hasattr(c, "getText"):
                        ct = c.getText()
                        if ct.upper() == 'DEFAULT' or ct == '=':
                            siblings = list(ctx.children)
                            idx = siblings.index(c)
                            if idx + 1 < len(siblings):
                                default_expr = siblings[idx + 1]
                            break
            if default_expr:
                param["default"] = default_expr.getText() if hasattr(default_expr, "getText") else str(default_expr)

        return param

    # Visiting compound blocks (BEGIN ... END)
    def visitCompound_statement(self, ctx):
        if ctx.stmtmulti():
            return self.visit(ctx.stmtmulti())
        return []

    # Statement visitors

    def visitIf_statement(self, ctx):
        cond = ctx.condition().getText() if ctx.condition() else ""
        then_block = self.visit(ctx.then_block()) if ctx.then_block() else []
        else_block = self.visit(ctx.else_block()) if ctx.else_block() else []

        out = {"type": "IF", "condition": cond, "then": then_block}
        if else_block:
            out["else"] = else_block
        return out

    def visitWhile_statement(self, ctx):
        cond = ctx.condition().getText() if ctx.condition() else ""
        body = self.visit(ctx.body()) if ctx.body() else []
        return {"type": "WHILE", "condition": cond, "body": body}

    def visitFor_statement(self, ctx):
        cond = ctx.for_control().getText() if ctx.for_control() else ""
        body = self.visit(ctx.body()) if ctx.body() else []
        return {"type": "FOR", "condition": cond, "body": body}

    def visitCase_statement(self, ctx):
        expr = ctx.case_expr().getText() if ctx.case_expr() else ""
        whens = []
        if ctx.when_clauses():
            for w in ctx.when_clauses().when_clause():
                c = w.a_expr(0).getText() if w.a_expr(0) else ""
                then_stmts = self.visit(w.then_block()) if hasattr(w, "then_block") else []
                if then_stmts is None:
                    then_stmts = []
                if not isinstance(then_stmts, list):
                    then_stmts = [then_stmts]
                whens.append({"condition": c, "then": then_stmts})

        else_block = None
        if ctx.else_block():
            else_block = self.visit(ctx.else_block())
            if else_block is not None and not isinstance(else_block, list):
                else_block = [else_block]

        result = {"type": "CASE", "expression": expr, "when": whens}
        if else_block:
            result["else"] = else_block
        return result

    def visitSet_statement(self, ctx):
        tgt = ctx.set_target().getText() if hasattr(ctx, "set_target") and ctx.set_target() else ""
        val = ctx.value().getText() if hasattr(ctx, "value") and ctx.value() else ""
        return {"type": "SET", "command": f"{tgt} = {val}"}

    def visitReturnstmt(self, ctx):
        val = ctx.a_expr().getText() if ctx.a_expr() else ""
        return {"type": "RETURN", "value": val}

    def visitRaisestmt(self, ctx):
        return {"type": "RAISE", "message": ctx.getText()}

    def visitInsertstmt(self, ctx):
        return {"type": "INSERT", "raw": ctx.getText()}

    def visitUpdatestmt(self, ctx):
        return {"type": "UPDATE", "raw": ctx.getText()}

    def visitDeletestmt(self, ctx):
        return {"type": "DELETE", "raw": ctx.getText()}

    # Helper to clean dollar-quoted strings
    def _clean_dollar_quotes(self, text: str):
        m = re.match(r'\$[a-zA-Z0-9_]*\$(.*)\$[a-zA-Z0-9_]*\$', text, re.DOTALL)
        if m:
            return m.group(1).strip()
        m = re.match(r'\$\$(.*)\$\$', text, re.DOTALL)
        if m:
            return m.group(1).strip()
        return text.strip()

    # Recursive parse of function body string
    def _parse_function_body(self, body_text: str) -> Dict[str, Any]:
        input_stream = InputStream(body_text)
        lexer = PostgreSQLLexer(input_stream)
        tokens = CommonTokenStream(lexer)
        parser = PostgreSQLParser(tokens)
        parser.buildParseTrees = True
        tree = parser.root()
        visitor = PgAstVisitor()
        ast = visitor.visit(tree)
        if isinstance(ast, list):
            for item in ast:
                if isinstance(item, dict):
                    return {
                        "variables": item.get("variables", []),
                        "statements": item.get("statements", [])
                    }
        if isinstance(ast, dict):
            return ast
        return {"variables": [], "statements": []}

    # Flatten nested visitChildren results
    def visitChildren(self, node):
        results = []
        for c in node.getChildren():
            res = c.accept(self)
            if res is None:
                continue
            if isinstance(res, list):
                results.extend(res)
            else:
                results.append(res)
        if len(results) == 1:
            return results[0]
        return results
