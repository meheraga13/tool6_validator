from .postgresql_parser import PostgreSQLParser
# from .sybase_parser import SybaseParser   # Uncomment when you implement it

from typing import Union

def get_parser_for_dialect(dialect: str) -> Union[PostgreSQLParser]:  # Add other types if needed
    """
    Factory function that returns an initialized parser object for the given SQL dialect.
    """
    dialect = dialect.lower()

    if dialect == "postgresql":
        return PostgreSQLParser()

    # elif dialect == "sybase":
    #     return SybaseParser()

    raise ValueError(f"No parser available for dialect: {dialect}")
