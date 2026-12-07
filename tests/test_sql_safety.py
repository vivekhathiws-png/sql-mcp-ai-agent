
import sqlite3
import tempfile
import unittest
from pathlib import Path

from sql_safety import validate_select, execute_readonly_query


class SQLSafetyTests(unittest.TestCase):

    def create_test_database(self, db):
        conn = sqlite3.connect(db)
        try:
            conn.execute("CREATE TABLE demo (value INTEGER)")
            conn.execute("INSERT INTO demo VALUES (42)")
            conn.commit()
        finally:
            conn.close()

    def test_accepts_select(self):
        self.assertIn("SELECT", validate_select("SELECT 1"))

    def test_accepts_cte(self):
        query = "WITH x AS (SELECT 1) SELECT * FROM x"
        self.assertIn("WITH", validate_select(query))

    def test_rejects_delete(self):
        with self.assertRaises(ValueError):
            validate_select("DELETE FROM customers")

    def test_rejects_update(self):
        with self.assertRaises(ValueError):
            validate_select("UPDATE customers SET city = 'Mumbai'")

    def test_rejects_drop(self):
        with self.assertRaises(ValueError):
            validate_select("DROP TABLE customers")

    def test_rejects_insert(self):
        with self.assertRaises(ValueError):
            validate_select(
                "INSERT INTO customers VALUES (1, 'Test', 'Mumbai', 'Retail')"
            )

    def test_rejects_multiple_statements(self):
        with self.assertRaises(ValueError):
            validate_select("SELECT 1; SELECT 2")

    def test_rejects_empty_query(self):
        with self.assertRaises(ValueError):
            validate_select("")

    def test_rejects_invalid_sql(self):
        with self.assertRaises(ValueError):
            validate_select("SELECT FROM WHERE")

    def test_readonly_execution(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "test.db"
            self.create_test_database(db)

            result = execute_readonly_query(
                "SELECT value FROM demo", db
            )

            self.assertEqual(result["rows"][0]["value"], 42)

    def test_database_unchanged_after_delete(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "test.db"
            self.create_test_database(db)

            with self.assertRaises(ValueError):
                execute_readonly_query("DELETE FROM demo", db)

            conn = sqlite3.connect(db)
            try:
                count = conn.execute(
                    "SELECT COUNT(*) FROM demo"
                ).fetchone()[0]
            finally:
                conn.close()

            self.assertEqual(count, 1)

    
    def test_delete_is_rejected_by_database_layer(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "test.db"
            self.create_test_database(db)

            with self.assertRaises(ValueError):
                execute_readonly_query(
                    "DELETE FROM demo",
                    db
                )

            result = execute_readonly_query(
                "SELECT COUNT(*) AS total FROM demo",
                db
            )

            self.assertEqual(result["rows"][0]["total"], 1)



if __name__ == "__main__":
    unittest.main()
