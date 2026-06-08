import sqlite3
import json
import os
from datetime import datetime
from typing import Optional
from dotenv import load_dotenv

load_dotenv()

DB_PATH = os.environ.get("SIMU_DB_PATH", os.path.join(os.path.dirname(__file__), "simu_trade.db"))


def get_conn():
    c = sqlite3.connect(DB_PATH, timeout=10)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    c = get_conn()
    c.executescript("""
        CREATE TABLE IF NOT EXISTS portfolio (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            initial_capital REAL NOT NULL DEFAULT 0,
            cash REAL NOT NULL DEFAULT 0,
            total_invested REAL NOT NULL DEFAULT 0,
            total_withdrawn REAL NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS positions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fund_code TEXT NOT NULL UNIQUE,
            fund_name TEXT NOT NULL DEFAULT '',
            shares REAL NOT NULL DEFAULT 0,
            avg_cost REAL NOT NULL DEFAULT 0,
            total_invested REAL NOT NULL DEFAULT 0,
            buy_date TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fund_code TEXT NOT NULL,
            fund_name TEXT NOT NULL DEFAULT '',
            action TEXT NOT NULL CHECK(action IN ('buy','sell','dividend')),
            amount REAL NOT NULL,
            shares REAL NOT NULL,
            price REAL NOT NULL,
            reason TEXT NOT NULL DEFAULT '',
            decision_id INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS decisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            status TEXT NOT NULL DEFAULT 'executed',
            decision_type TEXT NOT NULL DEFAULT 'AI',
            sector_report TEXT NOT NULL DEFAULT '',
            score_report TEXT NOT NULL DEFAULT '',
            risk_report TEXT NOT NULL DEFAULT '',
            pm_reasoning TEXT NOT NULL DEFAULT '',
            final_actions TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS daily_pnl (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL UNIQUE,
            cash REAL NOT NULL DEFAULT 0,
            position_value REAL NOT NULL DEFAULT 0,
            total_assets REAL NOT NULL DEFAULT 0,
            daily_pnl REAL NOT NULL DEFAULT 0,
            cumulative_pnl REAL NOT NULL DEFAULT 0,
            return_rate REAL NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS fund_pool (
            code TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            enabled INTEGER NOT NULL DEFAULT 1
        );
    """)
    c.commit()
    c.close()

    # Migration: add decision_type column if missing
    try:
        c2 = get_conn()
        c2.execute("ALTER TABLE decisions ADD COLUMN decision_type TEXT NOT NULL DEFAULT 'AI'")
        c2.commit()
        c2.close()
    except sqlite3.OperationalError:
        pass  # Column already exists


# --- Portfolio ---
def get_portfolio() -> Optional[dict]:
    c = get_conn()
    row = c.execute("SELECT * FROM portfolio ORDER BY id DESC LIMIT 1").fetchone()
    c.close()
    return dict(row) if row else None


def init_portfolio(capital: float):
    now = datetime.now().isoformat()
    c = get_conn()
    c.execute("DELETE FROM portfolio")
    c.execute("DELETE FROM positions")
    c.execute("DELETE FROM trades")
    c.execute("DELETE FROM decisions")
    c.execute("DELETE FROM daily_pnl")
    c.execute(
        "INSERT INTO portfolio (initial_capital, cash, total_invested, total_withdrawn, created_at, updated_at) VALUES (?,?,0,0,?,?)",
        (capital, capital, now, now),
    )
    c.commit()
    c.close()


def update_portfolio_cash(cash: float, total_invested: float):
    now = datetime.now().isoformat()
    c = get_conn()
    c.execute("UPDATE portfolio SET cash=?, total_invested=?, updated_at=? WHERE id=(SELECT max(id) FROM portfolio)", (cash, total_invested, now))
    c.commit()
    c.close()


# --- Positions ---
def get_positions() -> list[dict]:
    c = get_conn()
    rows = c.execute("SELECT * FROM positions").fetchall()
    c.close()
    return [dict(r) for r in rows]


def get_position(code: str) -> Optional[dict]:
    c = get_conn()
    row = c.execute("SELECT * FROM positions WHERE fund_code=?", (code,)).fetchone()
    c.close()
    return dict(row) if row else None


def upsert_position(code: str, name: str, shares: float, avg_cost: float, total_invested: float, buy_date: str):
    c = get_conn()
    c.execute(
        """INSERT INTO positions (fund_code, fund_name, shares, avg_cost, total_invested, buy_date)
           VALUES (?,?,?,?,?,?)
           ON CONFLICT(fund_code) DO UPDATE SET
           shares=?, avg_cost=?, total_invested=?, buy_date=? """,
        (code, name, shares, avg_cost, total_invested, buy_date, shares, avg_cost, total_invested, buy_date),
    )
    c.commit()
    c.close()


def delete_position(code: str):
    c = get_conn()
    c.execute("DELETE FROM positions WHERE fund_code=?", (code,))
    c.commit()
    c.close()


# --- Trades ---
def add_trade(code: str, name: str, action: str, amount: float, shares: float, price: float, reason: str, decision_id: int):
    now = datetime.now().isoformat()
    c = get_conn()
    c.execute(
        "INSERT INTO trades (fund_code, fund_name, action, amount, shares, price, reason, decision_id, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
        (code, name, action, amount, shares, price, reason, decision_id, now),
    )
    c.commit()
    c.close()


def get_trades(limit: int = 100) -> list[dict]:
    c = get_conn()
    rows = c.execute("SELECT * FROM trades ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    c.close()
    return [dict(r) for r in rows]


# --- Decisions ---
def add_decision(sector_rep: str, score_rep: str, risk_rep: str, pm_rep: str, actions: list, decision_type: str = "AI") -> int:
    now = datetime.now().isoformat()
    c = get_conn()
    cur = c.execute(
        "INSERT INTO decisions (status, decision_type, sector_report, score_report, risk_report, pm_reasoning, final_actions, created_at) VALUES (?,?,?,?,?,?,?,?)",
        ("executed", decision_type, sector_rep, score_rep, risk_rep, pm_rep, json.dumps(actions, ensure_ascii=False), now),
    )
    i = cur.lastrowid
    c.commit()
    c.close()
    return i


def get_decisions(limit: int = 50) -> list[dict]:
    c = get_conn()
    rows = c.execute("SELECT * FROM decisions ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    c.close()
    return [dict(r) for r in rows]


# --- Daily P&L ---
def save_daily_pnl(date: str, cash: float, pos_value: float, total_assets: float, daily_pnl: float, cumulative_pnl: float, return_rate: float):
    c = get_conn()
    c.execute(
        """INSERT OR REPLACE INTO daily_pnl (date, cash, position_value, total_assets, daily_pnl, cumulative_pnl, return_rate)
           VALUES (?,?,?,?,?,?,?)""",
        (date, cash, pos_value, total_assets, daily_pnl, cumulative_pnl, return_rate),
    )
    c.commit()
    c.close()


def get_daily_pnl(limit: int = 365) -> list[dict]:
    c = get_conn()
    rows = c.execute("SELECT * FROM daily_pnl ORDER BY date ASC LIMIT ?", (limit,)).fetchall()
    c.close()
    return [dict(r) for r in rows]


# --- Fund Pool ---
def get_fund_pool() -> list[dict]:
    c = get_conn()
    rows = c.execute("SELECT * FROM fund_pool ORDER BY code").fetchall()
    c.close()
    return [dict(r) for r in rows]


def set_fund_pool(codes: list[str], names: dict[str, str]):
    c = get_conn()
    c.execute("DELETE FROM fund_pool")
    for code in codes:
        c.execute("INSERT INTO fund_pool (code, name, enabled) VALUES (?,?,1)", (code, names.get(code, "")))
    c.commit()
    c.close()


def get_portfolio_summary() -> dict:
    """Get full portfolio summary with initial capital and current state."""
    p = get_portfolio()
    if not p:
        return {"initial_capital": 0, "cash": 0, "total_invested": 0}

    positions = get_positions()
    pos_value = sum(pos["total_invested"] for pos in positions)

    return {
        "initial_capital": p["initial_capital"],
        "cash": p["cash"],
        "total_invested": p["total_invested"],
        "position_value": pos_value,
        "total_assets": p["cash"] + pos_value,
    }
