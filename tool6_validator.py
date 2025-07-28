import pandas as pd
from sqlalchemy import create_engine, text
import difflib
import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Environment configurations
SYBASE_CONN = os.getenv('SYBASE_CONN')
POSTGRES_CONN = os.getenv('POSTGRES_CONN')
SYBASE_PROC_FILE = os.getenv('SYBASE_PROC_FILE')
POSTGRES_PROC_FILE = os.getenv('POSTGRES_PROC_FILE')
EXECUTE_COMMAND = os.getenv('EXECUTE_COMMAND')
TARGET_TABLES = os.getenv('TARGET_TABLES', '').split(',')

# Database engines
syb_engine = create_engine(SYBASE_CONN)
pg_engine = create_engine(POSTGRES_CONN)

def read_sql_file(path):
    with open(path, 'r') as f:
        return f.read()

def execute_script(engine, script):
    with engine.connect() as conn:
        for stmt in script.strip().split(';'):
            if stmt.strip():
                conn.execute(text(stmt))

def capture_table(engine, table):
    return pd.read_sql(f"SELECT * FROM {table.strip()}", engine).sort_values(by=engine.dialect.identifier_preparer.quote_identifier(table.strip().split()[0]))

def capture_result(engine, proc_call):
    return pd.read_sql(proc_call, engine)

def compare_dataframes(df1, df2):
    df1_str = df1.to_string(index=False)
    df2_str = df2.to_string(index=False)
    diff = '\n'.join(difflib.unified_diff(
        df1_str.splitlines(), df2_str.splitlines(), lineterm='', fromfile='Sybase', tofile='PostgreSQL'))
    return diff

def main():
    report_lines = []

    print("Deploying stored procedures...")
    execute_script(syb_engine, read_sql_file(SYBASE_PROC_FILE))
    execute_script(pg_engine, read_sql_file(POSTGRES_PROC_FILE))

    print("Capturing pre-state snapshots...")
    pre_syb = {t: capture_table(syb_engine, t) for t in TARGET_TABLES}
    pre_pg = {t: capture_table(pg_engine, t) for t in TARGET_TABLES}

    print("Executing procedures...")
    result_syb = capture_result(syb_engine, EXECUTE_COMMAND)
    result_pg = capture_result(pg_engine, EXECUTE_COMMAND)

    print("Capturing post-state snapshots...")
    post_syb = {t: capture_table(syb_engine, t) for t in TARGET_TABLES}
    post_pg = {t: capture_table(pg_engine, t) for t in TARGET_TABLES}

    report_lines.append("=== RESULT SET COMPARISON ===")
    if result_syb.equals(result_pg):
        report_lines.append("Result sets match")
    else:
        report_lines.append("Result sets differ:")
        report_lines.append(compare_dataframes(result_syb, result_pg))

    for t in TARGET_TABLES:
        report_lines.append(f"\n=== TABLE `{t}` COMPARISON ===")
        if post_syb[t].equals(post_pg[t]):
            report_lines.append("Table content matches")
        else:
            report_lines.append("Table content differs:")
            report_lines.append(compare_dataframes(post_syb[t], post_pg[t]))

    with open('output_validation_report.txt', 'w') as f:
        f.write('\n'.join(report_lines))
    print("Validation complete. Report saved to output_validation_report.txt")

if __name__ == "__main__":
    main()
