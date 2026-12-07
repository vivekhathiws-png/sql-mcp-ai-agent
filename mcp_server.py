"""MCP server exposing database schema and safe read-only SQL tools."""
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

from sql_safety import execute_readonly_query, get_schema

load_dotenv()
DB_PATH = Path(os.getenv("DATABASE_PATH", "data/sales.db"))
if not DB_PATH.is_absolute():
    DB_PATH = Path(__file__).parent / DB_PATH

mcp = FastMCP("sales-sql-server")

@mcp.resource("salesdb://schema")
def database_schema() -> str:
    """Return the tables, columns, types, and keys in the sales database."""
    return get_schema(DB_PATH)

@mcp.tool()
def list_tables() -> str:
    """List all available database tables."""
    schema = json.loads(get_schema(DB_PATH))
    return json.dumps([table["table"] for table in schema], indent=2)

@mcp.tool()
def describe_table(table_name: str) -> str:
    """Describe columns in a table. Use this before writing SQL if unsure."""
    schema = json.loads(get_schema(DB_PATH))
    for table in schema:
        if table["table"].lower() == table_name.lower():
            return json.dumps(table, indent=2)
    return json.dumps({"error": f"Unknown table: {table_name}"})

@mcp.tool()
def query_database(sql: str) -> str:
    """Execute one read-only SELECT query. Writes and multiple statements are blocked."""
    try:
        return json.dumps(execute_readonly_query(sql, DB_PATH), indent=2, default=str)
    except Exception as exc:
        return json.dumps({"error": str(exc)})

if __name__ == "__main__":
    mcp.run(transport="stdio")
