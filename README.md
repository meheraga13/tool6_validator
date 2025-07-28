cat > README.md << 'EOF'
# Tool 6: Transformation Validation & Reporting

This tool validates stored procedure transformation from **Sybase ASE** to **PostgreSQL** in two phases:
1. **Transformation Comparison**: Structural and semantic analysis of converted SQL.
2. **Runtime Validation**: Execution of procedures and result/table comparison across environments.

---

## Features

### 1. Transformation Comparison
- Parses Sybase procedures (from `ast.json`) and PostgreSQL procedures (from `.sql` file).
- Compares:
  - Control flow constructs (`IF`, `WHILE`, `CASE`, etc.)
  - SQL operations (`SELECT`, `INSERT`, etc.)
  - Parameter modes, names, and types
- Reports structural mismatches and missing PostgreSQL dependencies.

### 2. Runtime Validation
- Deploys and runs both Sybase and PostgreSQL procedures.
- Captures and compares:
  - Result sets
  - Table content (pre and post execution)
- Reports any mismatches in output.

---

## Approach

### Transformation Comparison
- Use a JSON-based AST (`ast.json`) generated from Sybase procedure parsing.
- Load corresponding PostgreSQL procedures from `.sql` files.
- Compare:
  - Control flow constructs used
  - SQL statement types
  - Parameter mode, name, and type (normalized)
- Check dependency lineage via `lineage.json` and identify unresolved calls.

### Runtime Validation
- Deploy Sybase and PostgreSQL versions of the procedure to two target databases.
- Execute procedure using a representative call (e.g., `EXEC sp_main_report 1;`).
- Capture:
  - Result sets from both executions
  - Table content before and after execution (`TARGET_TABLES`)
- Compare them using:
  - `.equals()` for DataFrames
  - `difflib.unified_diff` for line-based diffs

---

## Folder Structure

\`\`\`
.
├── ast.json                   # AST metadata for Sybase procedures
├── lineage.json              # Dependency graph of procedures
├── postgres_proc.sql         # Transformed PostgreSQL procedures
├── sybase_proc.sql           # Original Sybase procedure script
├── validator_runtime.py      # Executes runtime validation
├── validator_compare.py      # Performs transformation comparison
├── .env                      # Connection strings and environment variables
├── .gitignore                # Ensures .env is not committed
├── output_validation_report.txt
├── validation_report.txt
\`\`\`

---

## Usage

### 1. Transformation Comparison

\`\`\`bash
python validator_compare.py \\
  --ast ast.json \\
  --lineage lineage.json \\
  --postgres postgres_proc.sql \\
  --out validation_report.txt \\
  --strict
\`\`\`

### 2. Runtime Validation

Set values in `.env` file:

\`\`\`
SYBASE_CONN=sybase+pyodbc://localhost:postgres@DSN_NAME
POSTGRES_CONN=postgresql+psycopg2://localhost:postgres@localhost:5432/tool6_validator
SYBASE_PROC_FILE=sybase_proc.sql
POSTGRES_PROC_FILE=postgres_proc.sql
EXECUTE_COMMAND=EXEC sp_main_report 1;
TARGET_TABLES=report
\`\`\`

Then run:

\`\`\`bash
python validator_runtime.py
\`\`\`

---

## Output Samples

- `validation_report.txt`: Structural comparison report between Sybase AST and PostgreSQL SQL
- `output_validation_report.txt`: Runtime result and table diff report

---

## Problems Faced During Development

- **Sybase parsing is limited** due to lack of native open-source parsers.
  - Workaround: Used AST generation as an intermediate format.
- **PostgreSQL parsing** via regex had edge cases (e.g., nested parentheses in parameters).
- **Data type mismatches** (e.g., `varchar` vs `text`, `tinyint` vs `smallint`) led to false negatives.
- **Stored procedure dependencies** were hard to match 1:1 without a call graph; handled via lineage checks.
- **Result comparison** was tricky when result set ordering was inconsistent; solved via sorting DataFrames.
- **.env file wasn’t ignored** unless `git rm --cached .env` was used after first commit.

---

## Further Steps

- Integrate both tools into a unified CLI (`tool6_validator`) using `argparse` and subcommands.
- Add CI job (GitHub Actions) to run transformation validation on each PR.
- Create `tests/` directory for unit tests on normalization and diff logic.
- Extend PostgreSQL parser to better support multi-line procedure declarations and edge cases.
- Add support for returning diff results as JSON for UI consumption.

---

## Tips for Future Developers

- Check `.env` file for connection strings and entrypoint procedure call.
- Use `validator_compare.py` to check transformation quality before attempting execution.
- Use `validator_runtime.py` for logic/behavioral validation and output integrity.
- Logs and outputs go to:
  - `validation_report.txt` — structural diff
  - `output_validation_report.txt` — runtime diff
- If `.env` is not ignored, run:
  \`\`\`bash
  git rm --cached .env
  echo ".env" >> .gitignore
  \`\`\`
- If comparison yields false negatives, check for:
  - Param type normalization issues
  - Missing PostgreSQL dependencies not implemented
  - Table row ordering differences

---

## Requirements

- Python 3.8+
- Packages:
  - `sqlparse`
  - `pandas`
  - `sqlalchemy`
  - `pyodbc` (for Sybase)
  - `psycopg2` (for PostgreSQL)
  - `python-dotenv`

Install dependencies:

\`\`\`bash
pip install -r requirements.txt
\`\`\`

---

## License

Proprietary internal tool for validation. Do not distribute externally without approval.
EOF
