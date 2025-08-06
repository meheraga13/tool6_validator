
import logging
from typing import List, Dict, Optional

from antlr4 import InputStream, CommonTokenStream
from antlr4.error.ErrorListener import ErrorListener
from jsonschema import validate, ValidationError

from .base_parser import BaseSQLParser  # Adjust as per your project structure
from generated.PostgreSQLLexer import PostgreSQLLexer
from generated.PostgreSQLParser import PostgreSQLParser as AntlrParser
from .postgresql_ast_visitor import PgAstVisitor  # Your visitor implementation

logger = logging.getLogger(__name__)

class PostgreSQLParserError(Exception):
    pass

class ANTLRErrorListener(ErrorListener):
    def __init__(self):
        super().__init__()
        self.errors = []
        self.has_errors = False

    def syntaxError(self, recognizer, offendingSymbol, line, column, msg, e):
        error_msg = f"Line {line}, Col {column}: {msg}"
        self.errors.append(error_msg)
        self.has_errors = True
        logger.error(f"ANTLR Syntax Error: {error_msg}")

class PostgreSQLParser(BaseSQLParser):
    def __init__(self):
        super().__init__()
        self.ast_schema = self._load_schema()

    def supports_dialect(self, dialect_name: str) -> bool:
        return dialect_name.lower() in {"postgresql", "pgsql", "postgres"}

    def parse(self, sql_content: str) -> List[Dict]:
        # Parse top-level SQL text to ANTLR tree and extract AST
        ast = self._parse_with_antlr(sql_content)
        if ast is None:
            raise PostgreSQLParserError("ANTLR parsing failed; no fallback available.")

        try:
            validate(instance=ast, schema=self.ast_schema)
        except ValidationError as err:
            logger.error(f"AST validation failed: {err.message}")
            raise PostgreSQLParserError(err.message)

        logger.info("Parsing and validation successful.")
        return ast

    def _load_schema(self) -> dict:
        # Regex pattern for SQL types with optional precision
        pattern = r"^(VOID|INT|INTEGER|BIGINT|SMALLINT|TINYINT|VARCHAR|CHAR|NVARCHAR|TEXT|BOOLEAN|DATE|TIMESTAMP|DATETIME|TIME|FLOAT|NUMERIC|DECIMAL)(\(\d+(,\d+)?\))?$"
        # Your JSON Schema as per last detailed schema you have
        return {
            "$schema": "http://json-schema.org/draft-07/schema#",
            "title": "PostgreSQL Stored Procedure AST",
            "type": "array",
            "items": {
                "type": "object",
                "required": ["proc_name", "params", "return_type", "variables", "statements"],
                "properties": {
                    "proc_name": {"type": "string", "minLength": 1},
                    "params": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["name", "type", "mode"],
                            "properties": {
                                "name": {"type": "string", "minLength": 1},
                                "type": {"type": "string", "pattern": pattern},
                                "mode": {"type": "string", "enum": ["IN", "OUT", "INOUT"]},
                                "default": {"type": ["string", "number", "boolean", "null"]},
                            },
                            "additionalProperties": False,
                        },
                    },
                    "return_type": {"type": "string", "pattern": pattern},
                    "variables": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["name", "type"],
                            "properties": {
                                "name": {"type": "string", "minLength": 1},
                                "type": {"type": "string", "pattern": pattern},
                                "default": {"type": ["string", "number", "boolean", "null"]},
                            },
                            "additionalProperties": False,
                        },
                    },
                    "statements": {
                        "type": "array",
                        "maxItems": 500,
                        "items": {"$ref": "#/definitions/statement"},
                    },
                },
                "additionalProperties": False,
            },
            "definitions": {
                "expression": {
                    "oneOf": [
                        {"type": "string"},
                        {
                            "type": "object",
                            "required": ["op", "left", "right"],
                            "properties": {
                                "op": {"type": "string"},
                                "left": {"$ref": "#/definitions/expression"},
                                "right": {"$ref": "#/definitions/expression"},
                            },
                        },
                    ],
                },
                "statement": {
                    "type": "object",
                    "required": ["type"],
                    "properties": {
                        "type": {
                            "type": "string",
                            "enum": [
                                "SET", "UPDATE", "INSERT", "DELETE", "SELECT_INTO",
                                "DECLARE_CURSOR", "OPEN_CURSOR", "FETCH_CURSOR",
                                "CLOSE_CURSOR", "DEALLOCATE_CURSOR", "RETURN", "IF",
                                "WHILE", "FOR_CURSOR_LOOP", "RAISE", "TRY", "EXCEPTION_HANDLER",
                                "EXECUTE_PROCEDURE", "LOG_MESSAGE", "RAW_SQL",
                                "BEGIN_TRANSACTION", "COMMIT", "ROLLBACK",
                                "DECLARE_TEMP_TABLE", "EXECUTE_USING", "CASE"
                            ]
                        },
                        "name": {"type": "string"},
                        "target": {"type": "string"},
                        "raw": {"type": "string"},
                        "value": {"$ref": "#/definitions/expression"},
                        "expression": {"$ref": "#/definitions/expression"},
                        "message": {"type": "string"},
                        "condition": {"$ref": "#/definitions/expression"},
                        "exception": {"type": "string"},
                        "query": {"type": "string"},
                        "table": {"type": "string"},
                        "set": {
                            "type": "object",
                            "patternProperties": {
                                "^.*$": {"$ref": "#/definitions/expression"}
                            },
                            "additionalProperties": False,
                        },
                        "where": {"$ref": "#/definitions/expression"},
                        "columns": {"type": "array", "items": {"type": "string"}},
                        "values": {"type": "array", "items": {"$ref": "#/definitions/expression"}},
                        "cursor_name": {"type": "string"},
                        "into_vars": {"type": "array", "items": {"type": "string"}},
                        "fetch_into": {"type": "array", "items": {"type": "string"}},
                        "procedure": {"type": "string"},
                        "args": {"type": "array", "items": {"$ref": "#/definitions/expression"}},
                        "then": {"type": "array", "maxItems": 20, "items": {"$ref": "#/definitions/statement"}},
                        "else": {"type": "array", "maxItems": 20, "items": {"$ref": "#/definitions/statement"}},
                        "body": {"type": "array", "maxItems": 20, "items": {"$ref": "#/definitions/statement"}},
                        "when_clauses": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "required": ["condition", "then"],
                                "properties": {
                                    "condition": {"$ref": "#/definitions/expression"},
                                    "then": {"type": "array", "items": {"$ref": "#/definitions/statement"}},
                                },
                            },
                        },
                        "catch": {
                            "type": "array",
                            "maxItems": 5,
                            "items": {
                                "type": "object",
                                "required": ["exception", "body"],
                                "properties": {
                                    "exception": {"type": "string"},
                                    "body": {"type": "array", "maxItems": 20, "items": {"$ref": "#/definitions/statement"}},
                                },
                                "additionalProperties": False,
                            },
                        },
                    },
                    "additionalProperties": False,
                },
            },
        }

    def _parse_with_antlr(self, sql_content: str) -> Optional[List[Dict]]:
        try:
            input_stream = InputStream(sql_content)
            lexer = PostgreSQLLexer(input_stream)
            token_stream = CommonTokenStream(lexer)
            parser = AntlrParser(token_stream)
            error_listener = ANTLRErrorListener()
            parser.removeErrorListeners()
            parser.addErrorListener(error_listener)

            tree = parser.root()

            if error_listener.has_errors:
                logger.error(f"ANTLR Syntax Errors: {error_listener.errors}")
                return None

            visitor = PgAstVisitor()
            ast = visitor.visit(tree)

            # ast should be a list of procedure dicts compliant with schema
            if isinstance(ast, dict):
                return [ast]
            return ast

        except Exception as e:
            logger.error(f"ANTLR Parsing Exception: {e}")
            return None
