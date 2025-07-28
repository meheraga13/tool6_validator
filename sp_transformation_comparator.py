import argparse
import json
import logging
import os
import re
import sys
from pathlib import Path
from typing import Dict, Set, Tuple, List
from concurrent.futures import ThreadPoolExecutor, as_completed

import sqlparse

CONTROL_KEYWORDS = {'if', 'while', 'loop', 'begin', 'case', 'elseif', 'else', 'end'}
SQL_KEYWORDS = {
    'select', 'insert', 'update', 'delete', 'fetch', 'open', 'close',
    'cursor', 'call', 'execute', 'merge', 'truncate', 'return', 'raise'
}

TYPE_MAP = {
    'int': 'integer',
    'tinyint': 'smallint',
    'bigint': 'bigint',
    'smallint': 'smallint',
    'bit': 'boolean',
    'varchar': 'text',
    'nvarchar': 'text',
    'nchar': 'text',
    'char': 'text',
    'datetime': 'timestamp',
    'smalldatetime': 'timestamp',
    'money': 'numeric',
    'smallmoney': 'numeric',
    'float': 'double precision',
    'real': 'real',
    'numeric': 'numeric',
    'decimal': 'numeric',
    'text': 'text',
    'ntext': 'text',
    'longvarchar': 'text',
    'varbinary': 'bytea',
    'binary': 'bytea'
}

# ------------- I/O -----------------

def load_json_file(path: Path):
    with path.open(encoding='utf-8') as f:
        return json.load(f)

def read_text(path: Path) -> str:
    with path.open(encoding='utf-8') as f:
        return f.read()

def write_text(path: Path, content: str):
    with path.open('w', encoding='utf-8') as f:
        f.write(content)

# ------------- PG PARSER -----------------

def load_postgres_procedures(sql_text: str) -> Dict[str, str]:
    procedures: Dict[str, str] = {}
    try:
        for stmt_str in sqlparse.split(sql_text):
            stmt = stmt_str.strip()
            if not stmt:
                continue
            if re.match(r'create\s+(or\s+replace\s+)?function', stmt, re.IGNORECASE):
                name = _extract_pg_routine_name(stmt, kind='function')
                if name:
                    procedures[name.lower()] = stmt
            elif re.match(r'create\s+(or\s+replace\s+)?procedure', stmt, re.IGNORECASE):
                name = _extract_pg_routine_name(stmt, kind='procedure')
                if name:
                    procedures[name.lower()] = stmt
    except Exception as ex:
        logging.warning("PostgreSQL SQL parsing failed: %s", ex)
    return procedures

def _extract_pg_routine_name(stmt: str, kind: str) -> str:
    try:
        regex = rf'{kind}\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\('
        m = re.search(regex, stmt, flags=re.IGNORECASE)
        return m.group(1) if m else ''
    except Exception as ex:
        logging.warning("Failed to extract %s name from statement: %s", kind, ex)
        return ''

# ------------- Extract Keywords & Params -----------------

def extract_keywords_from_ast(ast_proc: dict) -> Tuple[Set[str], Set[str]]:
    control_flow: Set[str] = set()
    sql_constructs: Set[str] = set()
    for stmt in ast_proc.get("statements", []):
        stmt_lower = stmt.lower()
        tokens = set(re.findall(r'\b\w+\b', stmt_lower))
        control_flow.update(tokens & CONTROL_KEYWORDS)
        sql_constructs.update(tokens & SQL_KEYWORDS)
    return control_flow, sql_constructs

def extract_keywords_from_sql(sql_text: str) -> Tuple[Set[str], Set[str]]:
    control_flow: Set[str] = set()
    sql_constructs: Set[str] = set()
    for line in sql_text.lower().splitlines():
        tokens = set(re.findall(r'\b\w+\b', line))
        control_flow.update(tokens & CONTROL_KEYWORDS)
        sql_constructs.update(tokens & SQL_KEYWORDS)
    return control_flow, sql_constructs

def extract_pg_params(sql_text: str) -> Set[str]:
    result: Set[str] = set()
    try:
        m = re.search(r'(function|procedure)\s+\w+\s*\((.*?)\)', sql_text,
                      flags=re.IGNORECASE | re.DOTALL)
        if not m:
            return result
        param_block = m.group(2).strip()
        if not param_block:
            return result
        params = _split_params(param_block)
        for p in params:
            parts = re.findall(r'\b\w+\b', p)
            if not parts:
                continue
            mode = 'in'
            name, dtype = None, None
            idx = 0
            if parts[0].lower() in {'in', 'out', 'inout', 'variadic'}:
                mode = parts[0].lower()
                idx = 1
            if len(parts) - idx >= 2:
                name, dtype = parts[idx], parts[idx + 1]
            elif len(parts) - idx == 1:
                name, dtype = parts[idx], 'unknown'
            if name and dtype:
                result.add(f"{mode} {name} {dtype}")
    except Exception as ex:
        logging.warning("Failed to extract parameters: %s", ex)
    return result

def _split_params(param_block: str) -> List[str]:
    params = []
    buf = []
    depth = 0
    for ch in param_block:
        if ch == '(':
            depth += 1
            buf.append(ch)
        elif ch == ')':
            depth -= 1
            buf.append(ch)
        elif ch == ',' and depth == 0:
            params.append(''.join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    if buf:
        params.append(''.join(buf).strip())
    return params

def get_sybase_params(ast_proc: dict) -> Set[str]:
    params = ast_proc.get("params", [])
    result: Set[str] = set()
    for p in params:
        parts = p.lower().split()
        if len(parts) == 2:
            result.add(f"in {parts[0]} {parts[1]}")
        elif len(parts) >= 3:
            result.add(f"{parts[0]} {parts[1]} {parts[2]}")
    return result

# ------------- Normalize -----------------

def normalize_type(dtype: str) -> str:
    return TYPE_MAP.get(dtype.lower(), dtype.lower())

def normalize_param(param: str) -> str:
    tokens = param.lower().split()
    if len(tokens) < 3:
        return param.lower()
    mode, name, dtype = tokens[0], tokens[1], tokens[2]
    dtype = normalize_type(dtype)
    return f"{mode} {name} {dtype}"

def normalize_params(params: Set[str]) -> Set[str]:
    return {normalize_param(p) for p in params}

# ------------- Format Report -----------------

def format_section(title: str, sybase_set: Set[str], postgres_set: Set[str]) -> List[str]:
    lines = [f"\n■ {title.upper()} DIFFERENCES:"]
    only_sybase = sybase_set - postgres_set
    only_postgres = postgres_set - sybase_set
    if not only_sybase and not only_postgres:
        lines.append("    ✓ No differences found.")
    if only_sybase:
        lines.append(f"    - Missing in Postgres: {', '.join(sorted(only_sybase))}")
    if only_postgres:
        lines.append(f"    - Missing in Sybase  : {', '.join(sorted(only_postgres))}")
    return lines

# ------------- Comparison -----------------

def compare_single_procedure(
    syb_proc_name: str,
    syb_ast: dict,
    pg_code: str,
    lineage: dict,
    pg_procs: Dict[str, str]
) -> Tuple[str, bool]:
    report: List[str] = []
    has_diffs = False
    pg_proc_name = syb_proc_name.lower()

    report.append("=" * 100)
    report.append(f"PROCEDURE COMPARISON: Sybase '{syb_proc_name}'  ⇄  Postgres '{pg_proc_name}'")
    report.append("=" * 100)

    if not pg_code:
        report.append(f"[WARNING] Postgres SQL procedure not found for: {syb_proc_name}")
        has_diffs = True
        miss_deps = _missing_dependencies(lineage, syb_proc_name, pg_procs)
        if miss_deps:
            report.append(f"    ⚠ Missing dependent Postgres procedures: {', '.join(sorted(miss_deps))}")
        report.append("-" * 100)
        return "\n".join(report), True

    syb_ctrl, syb_sql = extract_keywords_from_ast(syb_ast)
    pg_ctrl, pg_sql = extract_keywords_from_sql(pg_code)

    syb_params = normalize_params(get_sybase_params(syb_ast))
    pg_params = normalize_params(extract_pg_params(pg_code))

    for title, s_set, p_set in [
        ("Control Flow", syb_ctrl, pg_ctrl),
        ("SQL Constructs", syb_sql, pg_sql),
        ("Parameters", syb_params, pg_params),
    ]:
        lines = format_section(title, s_set, p_set)
        report.extend(lines)
        if len(lines) > 2 and "✓ No differences found." not in lines[1]:
            has_diffs = True

    miss_deps = _missing_dependencies(lineage, syb_proc_name, pg_procs)
    if miss_deps:
        has_diffs = True
        report.append("\n■ DEPENDENCY CHECK:")
        report.append(f"    ⚠ Missing dependent Postgres procedures: {', '.join(sorted(miss_deps))}")

    report.append("-" * 100)
    return "\n".join(report), has_diffs

def _missing_dependencies(lineage: dict, syb_proc_name: str, pg_procs: Dict[str, str]) -> Set[str]:
    deps = set()
    for name, obj in lineage.items():
        if obj.get("type") == "procedure" and name == syb_proc_name:
            deps.update({callee for callee in obj.get("calls", []) if callee.lower() not in pg_procs})
            break
    return deps

def compare_procedures(ast: dict, lineage: dict, pg_procs: Dict[str, str]) -> Tuple[str, bool]:
    reports: List[str] = []
    has_diffs = False
    futures = []

    with ThreadPoolExecutor() as executor:
        for syb_proc_name, syb_ast in ast.items():
            pg_code = pg_procs.get(syb_proc_name.lower(), "")
            futures.append(executor.submit(
                compare_single_procedure,
                syb_proc_name, syb_ast, pg_code, lineage, pg_procs
            ))

        for future in as_completed(futures):
            report_chunk, diff_found = future.result()
            reports.append(report_chunk)
            if diff_found:
                has_diffs = True

    return "\n".join(reports), has_diffs

# ------------- Validation -----------------

def validate_ast_schema(ast: dict) -> bool:
    for proc_name, proc in ast.items():
        if not isinstance(proc, dict):
            logging.error("Invalid AST entry for '%s': not a dictionary.", proc_name)
            return False
        if "statements" not in proc:
            logging.error("Missing 'statements' in AST for '%s'", proc_name)
            return False
    return True

def validate_lineage_schema(lineage: dict) -> bool:
    if not isinstance(lineage, dict):
        logging.error("Lineage must be a dictionary.")
        return False
    for key, obj in lineage.items():
        if not isinstance(obj, dict):
            logging.error("Lineage value for '%s' is not a dictionary.", key)
            return False
        if "type" not in obj:
            logging.error("Missing 'type' in lineage object for '%s'", key)
            return False
        if obj.get("type") == "procedure" and not isinstance(obj.get("calls", []), list):
            logging.error("'calls' for procedure '%s' must be a list.", key)
            return False
    return True

# ------------- CLI -----------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Compare Sybase AST with PostgreSQL SQL (single file) using dependency lineage.")
    parser.add_argument('--ast', required=True, help="Path to ast.json")
    parser.add_argument('--lineage', required=True, help="Path to lineage.json")
    parser.add_argument('--postgres', required=True, help="Path to PostgreSQL SQL file")
    parser.add_argument('--out', required=False, help="Output file/folder for report")
    parser.add_argument('--strict', action='store_true',
                        help="Exit non-zero if differences are found")
    parser.add_argument('--log-level', default='INFO',
                        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'])
    return parser.parse_args()

def setup_logging(level: str):
    logging.basicConfig(level=getattr(logging, level), format='[%(levelname)s] %(message)s')

def main():
    args = parse_args()
    setup_logging(args.log_level)

    ast_path = Path(args.ast)
    lineage_path = Path(args.lineage)
    postgres_path = Path(args.postgres)

    if not ast_path.exists() or not lineage_path.exists() or not postgres_path.exists():
        logging.error("One or more input files do not exist.")
        sys.exit(2)

    try:
        ast = load_json_file(ast_path)
        lineage = load_json_file(lineage_path)
        if not validate_ast_schema(ast) or not validate_lineage_schema(lineage):
            sys.exit(2)
    except Exception as ex:
        logging.exception("JSON parsing failed: %s", ex)
        sys.exit(2)

    try:
        sql_text = read_text(postgres_path)
        pg_procs = load_postgres_procedures(sql_text)
    except Exception as ex:
        logging.exception("Failed to read PostgreSQL SQL: %s", ex)
        sys.exit(2)

    logging.info("Starting comparison...")
    report_text, has_diffs = compare_procedures(ast, lineage, pg_procs)
    logging.info("\n" + report_text)

    if args.out:
        out_path = Path(args.out)
        if out_path.is_dir():
            out_path /= "validation_report.txt"
        try:
            write_text(out_path, report_text)
            logging.info("Report written to: %s", out_path)
        except Exception as ex:
            logging.exception("Could not write output file: %s", ex)

    if args.strict and has_diffs:
        logging.error("Differences detected. Exiting with failure due to --strict.")
        sys.exit(1)

    logging.info("Done. %s", "Differences found." if has_diffs else "No differences found.")
    sys.exit(0)

if __name__ == "__main__":
    main()
