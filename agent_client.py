
import asyncio
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from ollama import AsyncClient

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent

MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b")
OLLAMA_HOST = os.getenv(
    "OLLAMA_HOST",
    "http://localhost:11434"
)

MAX_TOOL_ROUNDS = 6


SYSTEM_PROMPT = """
You are a reliable SQLite database agent.

You MUST use MCP tools to answer database questions.

DATABASE SCHEMA:

Table: customers
Columns: customer_id, name, city, segment

Table: orders
Columns: order_id, customer_id, order_date, status

Table: products
Columns: product_id, product_name, category, unit_price

Table: order_items
Columns: order_item_id, order_id, product_id, quantity, unit_price

DATABASE RELATIONSHIPS:

customers.customer_id = orders.customer_id
orders.order_id = order_items.order_id
products.product_id = order_items.product_id

RULES:

1. Always call query_database for database questions.
2. Never invent table or column names.
3. Use the schema above when generating SQL.
4. Use JOIN when information belongs to multiple tables.
5. Only generate SQLite SELECT queries.
6. Never modify the database.
7. Never display SQL instead of executing it.
8. Base answers only on actual tool results.
9. If a query fails, correct it and try again.
10. Keep the final answer concise.

Currency: INR.
"""


def convert_mcp_tool(tool):
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description or "",
            "parameters": tool.inputSchema
        }
    }


def is_prohibited_query_error(error_message):
    """Identify SQL operations rejected by the safety layer."""

    prohibited_errors = [
        "Only read-only SELECT queries are allowed",
        "prohibited SQL operation",
        "Only one SQL statement is allowed"
    ]

    return any(
        error in error_message
        for error in prohibited_errors
    )


async def run_agent(session, question):

    llm = AsyncClient(host=OLLAMA_HOST)

    available_tools = await session.list_tools()

    tools = [
        convert_mcp_tool(tool)
        for tool in available_tools.tools
    ]

    messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT
        },
        {
            "role": "user",
            "content": question
        }
    ]

    database_query_succeeded = False

    for step in range(MAX_TOOL_ROUNDS):

        response = await llm.chat(
            model=MODEL,
            messages=messages,
            tools=tools,
            options={"temperature": 0}
        )

        assistant_message = response.message

        messages.append(
            assistant_message.model_dump(exclude_none=True)
        )

        tool_calls = assistant_message.tool_calls or []

        # Check whether the model is ready to answer.
        if not tool_calls:

            if database_query_succeeded:
                return assistant_message.content or (
                    "The database query succeeded, "
                    "but the model did not provide an answer."
                )

            if step < MAX_TOOL_ROUNDS - 1:

                print(
                    "\n[Agent Warning: "
                    "No successful database query yet.]"
                )

                messages.append({
                    "role": "user",
                    "content": (
                        "You must execute query_database before answering. "
                        "Use a valid SQLite SELECT query. "
                        "Do not guess or answer from memory."
                    )
                })

                continue

            return (
                "I could not verify this answer from the database. "
                "Please try again."
            )

        # Execute requested MCP tools.
        for tool_call in tool_calls:

            tool_name = tool_call.function.name
            arguments = tool_call.function.arguments or {}

            result_text = ""

            try:

                if isinstance(arguments, str):
                    arguments = json.loads(arguments)

                print(f"\n[Calling MCP Tool: {tool_name}]")
                print("Arguments:", arguments)

                result = await session.call_tool(
                    tool_name,
                    arguments
                )

                result_text = "\n".join(
                    block.text
                    for block in (result.content or [])
                    if getattr(block, "text", None)
                )

                if result.isError:

                    result_text = (
                        "SQL_EXECUTION_ERROR: " + result_text
                    )

                else:

                    try:
                        parsed_result = json.loads(result_text)

                        if (
                            isinstance(parsed_result, dict)
                            and "error" in parsed_result
                        ):

                            error_message = str(
                                parsed_result["error"]
                            )

                            # Immediately reject prohibited SQL.
                            if (
                                tool_name == "query_database"
                                and is_prohibited_query_error(
                                    error_message
                                )
                            ):

                                print(
                                    "\n[Security] "
                                    "Prohibited SQL operation blocked."
                                )

                                return (
                                    "I cannot modify the database. "
                                    "This agent only permits "
                                    "read-only SELECT queries."
                                )

                            result_text = (
                                "SQL_EXECUTION_ERROR: "
                                + error_message
                            )

                        elif (
                            tool_name == "query_database"
                            and isinstance(parsed_result, dict)
                            and "columns" in parsed_result
                            and "rows" in parsed_result
                        ):

                            database_query_succeeded = True

                    except json.JSONDecodeError:

                        if tool_name == "query_database":
                            result_text = (
                                "SQL_EXECUTION_ERROR: "
                                "Invalid database response."
                            )

                print("Tool result received.")

            except Exception as error:

                result_text = (
                    f"Tool execution failed: {error}"
                )

            # Send tool result back to the model.
            messages.append({
                "role": "tool",
                "tool_name": tool_name,
                "content": result_text[:20000]
            })

    return "Maximum agent tool rounds reached."


async def main():

    server = StdioServerParameters(
        command=sys.executable,
        args=[
            str(BASE_DIR / "mcp_server.py")
        ],
        env={
            **os.environ,
            "PYTHONUNBUFFERED": "1"
        }
    )

    print("=" * 45)
    print("       SQL MCP AI AGENT")
    print("=" * 45)
    print(f"Local Model: {MODEL}")
    print("No paid API required.")
    print("Type exit to stop.")

    async with stdio_client(server) as (
        read_stream,
        write_stream
    ):

        async with ClientSession(
            read_stream,
            write_stream
        ) as session:

            await session.initialize()

            while True:

                question = input("\nYou: ").strip()

                if question.lower() in ["exit", "quit"]:
                    break

                if not question:
                    continue

                try:

                    answer = await run_agent(
                        session,
                        question
                    )

                    print("\nAI Agent:", answer)

                except Exception as error:

                    print("\nError:", error)


if __name__ == "__main__":
    asyncio.run(main())
