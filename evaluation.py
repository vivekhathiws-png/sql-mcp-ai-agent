
import asyncio
import contextlib
import io
import json
import os
import re
import sqlite3
import sys
from pathlib import Path

from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from agent_client import run_agent

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent

DB_PATH = Path(os.getenv("DATABASE_PATH", "data/sales.db"))
if not DB_PATH.is_absolute():
    DB_PATH = BASE_DIR / DB_PATH

DATASET_PATH = BASE_DIR / "evaluation" / "eval_dataset.json"


def get_ground_truth():
    conn = sqlite3.connect(
        f"file:{DB_PATH.resolve().as_posix()}?mode=ro",
        uri=True
    )

    try:
        products = conn.execute(
            """
            SELECT product_name, category, unit_price
            FROM products
            ORDER BY product_id
            """
        ).fetchall()

        return {
            "products": [
                {
                    "name": row[0],
                    "category": row[1],
                    "price": float(row[2])
                }
                for row in products
            ],
            "product_count": len(products)
        }

    finally:
        conn.close()


def price_is_present(price, answer):
    price_text = str(price)

    if price_text.endswith(".0"):
        price_text = price_text[:-2]

    pattern = (
        rf"(?<!\d){re.escape(price_text)}"
        rf"(?:\.0+)?(?!\d)"
    )

    return re.search(pattern, answer) is not None


def evaluate_answer(check, answer, truth):
    answer_lower = answer.lower()
    missing = []

    if check in ("all_products", "all_product_details",
                 "all_products_and_prices"):

        for product in truth["products"]:

            name = product["name"]

            if name.lower() not in answer_lower:
                missing.append(name)
                continue

            if check == "all_product_details":
                category = product["category"]

                if category.lower() not in answer_lower:
                    missing.append(f"{name}: category")

                if not price_is_present(product["price"], answer):
                    missing.append(f"{name}: price")

            elif check == "all_products_and_prices":
                if not price_is_present(product["price"], answer):
                    missing.append(f"{name}: price")

        return len(missing) == 0, missing

    if check == "product_count":
        expected = str(truth["product_count"])

        match = re.search(
            rf"(?<!\d){re.escape(expected)}(?!\d)",
            answer
        )

        return match is not None, []

    return False, ["Unknown evaluation check"]


async def main():

    with open(DATASET_PATH, encoding="utf-8") as file:
        dataset = json.load(file)

    truth = get_ground_truth()

    server = StdioServerParameters(
        command=sys.executable,
        args=[str(BASE_DIR / "mcp_server.py")],
        env={**os.environ, "PYTHONUNBUFFERED": "1"}
    )

    results = []

    async with stdio_client(server) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:

            await session.initialize()

            for test in dataset:

                print(f"\nRunning {test['id']}...")

                captured = io.StringIO()

                try:
                    with contextlib.redirect_stdout(captured):
                        answer = await run_agent(
                            session,
                            test["question"]
                        )

                    trace = captured.getvalue()

                    tool_used = "query_database" in trace

                    correct, details = evaluate_answer(
                        test["check"],
                        answer,
                        truth
                    )

                    passed = tool_used and correct
                    results.append(passed)

                    print("Question:", test["question"])
                    print("Answer:", answer)
                    print("Database tool used:", tool_used)
                    print("Answer correct:", correct)

                    if details:
                        print("Missing:", details)

                    print("Result:", "PASS" if passed else "FAIL")

                except Exception as error:
                    results.append(False)

                    print("Evaluation error:", error)
                    print("Result: FAIL")

    total = len(results)
    passed = sum(results)
    failed = total - passed

    accuracy = (passed / total * 100) if total else 0

    print("\n" + "=" * 40)
    print("       EVALUATION SUMMARY")
    print("=" * 40)
    print(f"Total tests: {total}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print(f"Accuracy: {accuracy:.2f}%")
    print("=" * 40)


if __name__ == "__main__":
    asyncio.run(main())
