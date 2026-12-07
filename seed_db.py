"""Create and seed a small sales database for the SQL MCP Agent."""
from pathlib import Path
import sqlite3

DB_PATH = Path(__file__).parent / "data" / "sales.db"

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS customers (
    customer_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    city TEXT NOT NULL,
    segment TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    product_id INTEGER PRIMARY KEY,
    product_name TEXT NOT NULL,
    category TEXT NOT NULL,
    unit_price REAL NOT NULL CHECK(unit_price >= 0)
);

CREATE TABLE IF NOT EXISTS orders (
    order_id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
    order_date TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('completed', 'pending', 'cancelled'))
);

CREATE TABLE IF NOT EXISTS order_items (
    order_item_id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(order_id),
    product_id INTEGER NOT NULL REFERENCES products(product_id),
    quantity INTEGER NOT NULL CHECK(quantity > 0),
    unit_price REAL NOT NULL CHECK(unit_price >= 0)
);
"""

def seed_database(db_path: Path = DB_PATH) -> Path:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.executescript(SCHEMA)
        # Keep the script repeatable: reset only this demo database's sample rows.
        for table in ("order_items", "orders", "products", "customers"):
            conn.execute(f"DELETE FROM {table}")

        customers = [
            (1, "Rahul Sharma", "Mumbai", "Retail"),
            (2, "Priya Patel", "Pune", "Corporate"),
            (3, "Amit Shah", "Nashik", "Retail"),
            (4, "Neha Desai", "Mumbai", "Small Business"),
            (5, "Arjun Mehta", "Thane", "Corporate"),
            (6, "Sara Khan", "Pune", "Retail"),
        ]
        products = [
            (1, "Wireless Mouse", "Accessories", 799.0),
            (2, "Mechanical Keyboard", "Accessories", 2499.0),
            (3, "Laptop Stand", "Office", 1299.0),
            (4, "USB-C Hub", "Accessories", 1899.0),
            (5, "27-inch Monitor", "Electronics", 14999.0),
        ]
        orders = [
            (1001, 1, "2026-01-05", "completed"),
            (1002, 2, "2026-01-08", "completed"),
            (1003, 1, "2026-01-18", "completed"),
            (1004, 3, "2026-02-02", "pending"),
            (1005, 4, "2026-02-10", "completed"),
            (1006, 5, "2026-02-14", "cancelled"),
            (1007, 6, "2026-03-01", "completed"),
            (1008, 2, "2026-03-04", "completed"),
            (1009, 4, "2026-03-09", "pending"),
            (1010, 3, "2026-03-12", "completed"),
        ]
        items = [
            (1, 1001, 1, 2, 799.0), (2, 1001, 2, 1, 2499.0),
            (3, 1002, 5, 1, 14999.0), (4, 1002, 4, 2, 1899.0),
            (5, 1003, 3, 2, 1299.0), (6, 1003, 1, 1, 799.0),
            (7, 1004, 2, 1, 2499.0), (8, 1005, 5, 2, 14999.0),
            (9, 1005, 3, 1, 1299.0), (10, 1006, 4, 1, 1899.0),
            (11, 1007, 1, 3, 799.0), (12, 1007, 3, 1, 1299.0),
            (13, 1008, 2, 2, 2499.0), (14, 1008, 4, 1, 1899.0),
            (15, 1009, 5, 1, 14999.0), (16, 1010, 3, 2, 1299.0),
        ]
        conn.executemany("INSERT INTO customers VALUES (?, ?, ?, ?)", customers)
        conn.executemany("INSERT INTO products VALUES (?, ?, ?, ?)", products)
        conn.executemany("INSERT INTO orders VALUES (?, ?, ?, ?)", orders)
        conn.executemany("INSERT INTO order_items VALUES (?, ?, ?, ?, ?)", items)
        conn.commit()
    return db_path

if __name__ == "__main__":
    print(f"Seeded demo database: {seed_database()}")
