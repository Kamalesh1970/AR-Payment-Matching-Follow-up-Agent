import json
import os
import sqlite3
from datetime import date, datetime, timedelta

DB_PATH = os.path.join(os.path.dirname(__file__), "ar_agent.db")


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    conn = get_connection()
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            aliases TEXT NOT NULL DEFAULT '[]'
        );

        CREATE TABLE IF NOT EXISTS invoices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            invoice_no TEXT NOT NULL UNIQUE,
            customer_id INTEGER NOT NULL,
            amount REAL NOT NULL,
            due_date TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'paid', 'partial')),
            FOREIGN KEY (customer_id) REFERENCES customers(id)
        );

        CREATE TABLE IF NOT EXISTS bank_txns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            amount REAL NOT NULL,
            payer_name TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            date TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'unmatched' CHECK(status IN ('unmatched', 'suggested', 'approved', 'rejected'))
        );

        CREATE TABLE IF NOT EXISTS suggestions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            txn_id INTEGER NOT NULL,
            invoice_ids_json TEXT NOT NULL,
            total REAL NOT NULL,
            variance REAL NOT NULL,
            confidence REAL NOT NULL,
            reasons_json TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'approved', 'rejected')),
            FOREIGN KEY (txn_id) REFERENCES bank_txns(id)
        );

        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            action TEXT NOT NULL,
            details TEXT NOT NULL,
            timestamp TEXT NOT NULL
        );
        """
    )
    conn.commit()

    count = cur.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
    if count == 0:
        seed_data(conn)
    conn.close()


def seed_data(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()
    cur.executescript(
        """
        DELETE FROM audit_log;
        DELETE FROM suggestions;
        DELETE FROM bank_txns;
        DELETE FROM invoices;
        DELETE FROM customers;
        DELETE FROM sqlite_sequence;
        """
    )

    today = date.today()

    def days_ago(n: int) -> str:
        return (today - timedelta(days=n)).isoformat()

    def days_ahead(n: int) -> str:
        return (today + timedelta(days=n)).isoformat()

    customers = [
        ("ABC Traders", json.dumps(["ABC TRDRS"])),
        ("Sunrise Retail", json.dumps([])),
        ("Kovai Electronics", json.dumps([])),
    ]
    cur.executemany("INSERT INTO customers (name, aliases) VALUES (?, ?)", customers)

    # Customer IDs: 1 = ABC Traders, 2 = Sunrise Retail, 3 = Kovai Electronics
    invoices = [
        # ABC Traders: 60000 + 50000 + 40000 = 150000 (short payment case for 145000)
        ("INV-1041", 1, 60000.0, days_ago(25), "open"),
        ("INV-1047", 1, 50000.0, days_ago(12), "open"),
        ("INV-1052", 1, 40000.0, days_ago(4), "open"),
        # Sunrise Retail: 65000 + 45000 = 110000 (exact match with references)
        ("INV-2001", 2, 65000.0, days_ago(35), "open"),
        ("INV-2002", 2, 45000.0, days_ago(15), "open"),
        ("INV-2003", 2, 32000.0, days_ahead(5), "open"),
        # Kovai Electronics: 45000 + 30000 = 75000 (empty note case), 52000 (matches unknown sender)
        ("INV-3001", 3, 45000.0, days_ago(32), "open"),
        ("INV-3002", 3, 30000.0, days_ago(5), "open"),
        ("INV-3003", 3, 52000.0, days_ago(10), "open"),
    ]
    cur.executemany(
        "INSERT INTO invoices (invoice_no, customer_id, amount, due_date, status) VALUES (?, ?, ?, ?, ?)",
        invoices,
    )

    bank_txns = [
        (145000.0, "ABC TRDRS", "inv pmt oct", days_ago(1), "unmatched"),
        (110000.0, "Sunrise Retail", "INV-2001 and INV-2002", days_ago(1), "unmatched"),
        (52000.0, "Unknown Sender", "payment", days_ago(2), "unmatched"),
        (75000.0, "Kovai Electronics", "", days_ago(0), "unmatched"),
    ]
    cur.executemany(
        "INSERT INTO bank_txns (amount, payer_name, note, date, status) VALUES (?, ?, ?, ?, ?)",
        bank_txns,
    )

    cur.execute(
        "INSERT INTO audit_log (action, details, timestamp) VALUES (?, ?, ?)",
        ("SEED_DB", "Initialized demo customers, invoices, and bank transactions", datetime.now().isoformat(timespec="seconds")),
    )
    conn.commit()


def reset_db() -> None:
    conn = get_connection()
    seed_data(conn)
    conn.close()

