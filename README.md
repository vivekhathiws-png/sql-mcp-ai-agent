# SQL MCP Agent

A local AI agent that answers natural-language questions about a sample sales database. The LLM discovers tools exposed by an MCP server, generates SQL, calls a read-only query tool, and explains the results.

## Architecture

```text
User question
    |
agent_client.py  -- OpenAI tool-calling loop
    |
MCP over stdio
    |
mcp_server.py   -- schema resource + database tools
    |
SQLite sales.db -- read-only query execution
```

## Requirements

- Python 3.10+
- An OpenAI API key with API access and available credit
- Internet connection for package installation and LLM requests

## Setup (Windows PowerShell)

```powershell
cd path\to\sql-mcp-agent
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Open `.env` and set your API key:

```env
OPENAI_API_KEY=your_real_key
OPENAI_MODEL=gpt-4o-mini
DATABASE_PATH=data/sales.db
MAX_ROWS=100
QUERY_TIMEOUT_SECONDS=5
```

Create and seed the database:

```powershell
python seed_db.py
```

Start the agent:

```powershell
python agent_client.py
```

The MCP server is launched automatically by the client over standard input/output. You do not need to start `mcp_server.py` in a separate terminal.

## Example questions

- Which 5 customers have spent the most?
- What is the revenue by product category?
- Show completed orders by month.
- Which products have generated the highest revenue?
- Compare sales in Mumbai and Pune.
- How many orders are pending or cancelled?

## Tools exposed by the MCP server

| Tool/resource | Purpose |
|---|---|
| `list_tables` | Lists database tables |
| `describe_table` | Returns a table's columns and metadata |
| `query_database` | Runs a single read-only SELECT |
| `salesdb://schema` | MCP resource containing the database schema |

## Safety features

- SQL is parsed and restricted to a single SELECT statement.
- SQLite is opened in read-only URI mode.
- SQLite authorizer blocks write/DDL/attach/pragma operations.
- Query results are capped by `MAX_ROWS`.
- The LLM tool loop is capped at six rounds.

This is a learning/demo project, not a hardened production database gateway. For production, add authentication, per-user authorization, stronger query cost controls, audit storage, secret management, and a carefully scoped database account.

## Project structure

```text
sql-mcp-agent/
├── .env.example
├── .gitignore
├── README.md
├── requirements.txt
├── seed_db.py
├── sql_safety.py
├── mcp_server.py
├── agent_client.py
└── data/
    └── sales.db  # generated locally by seed_db.py; intentionally gitignored
```

## Troubleshooting

- `OPENAI_API_KEY` error: check that `.env` exists in the project root and contains a valid key.
- `ModuleNotFoundError`: activate the virtual environment and run `pip install -r requirements.txt`.
- Database not found: run `python seed_db.py` from the project folder.
- PowerShell activation blocked: run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`, then activate again.
