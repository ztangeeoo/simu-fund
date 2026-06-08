"""
simu-fund — FastAPI 后端主入口
宏观市场数据 + 分层PM决策 + 交易规则校验
"""
import json
import os
import sys
import re
from datetime import datetime, date
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

sys.path.insert(0, os.path.dirname(__file__))

load_dotenv()

# 全量基金列表（与前端正向数据源同步，当外部API `/funds` 返回不全时使用）
FULL_FUND_LIST: dict[str, str] = {
    "007300": "国联安半导体ETF联接A",
    "012629": "广发半导体芯片ETF联接A",
    "018816": "华安中证存储芯片ETF联接A",
    "012969": "鹏华中证半导体设备联接A",
    "020722": "国寿安保数字经济A",
    "017102": "大摩数字经济A",
    "020899": "天弘通信设备指数A",
    "017853": "易方达云计算ETF联接A",
    "012321": "东财云计算增强A",
    "005729": "南方人工智能混合",
    "005962": "宝盈人工智能A",
    "008961": "华商科技创新混合",
    "100032": "富国中证红利增强A",
    "090010": "大成中证红利指数A",
    "002611": "博时黄金ETF联接C",
    "001475": "易方达国防军工A",
    "588000": "华夏科创50ETF联接A",
}

import database as db
import cache
from models import *
from portfolio_manager import decide as pm_decide
from graph.workflow import get_workflow

app = FastAPI(title="simu-fund", version="2.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

FUND_API_BASE = os.environ.get("FUND_API_BASE", "http://172.19.0.1:8899")


@app.on_event("startup")
async def startup():
    db.init_db()
    if not db.get_portfolio():
        db.init_portfolio(50000.0)
        db.set_fund_pool(["020722", "007300"], {"020722": "国寿数字经济A", "007300": "国联安半导体ETF联接A"})


# ================================================================
# TRADING DAY CHECK — 保留供外部调用参考，实际由 graph/nodes.py 执行
# ================================================================
def is_trading_day() -> bool:
    today = date.today()
    if today.weekday() >= 5:
        return False
    m = today.month
    d = today.day
    if (m == 1 and d == 1) or (m == 5 and d == 1):
        return False
    if m == 10 and 1 <= d <= 7:
        return False
    return True


# ================================================================
# DATA FETCHERS — 保留供 /api/positions 等端点直接使用
# ================================================================
def fetch_nav_history(code: str, days: int = 120) -> list[dict]:
    import httpx
    try:
        resp = httpx.get(f"{FUND_API_BASE}/nav?code={code}&days={days}", timeout=15)
        data = resp.json()
        items = data.get("data", [])
        items.reverse()
        return items
    except Exception:
        return []


def fetch_realtime(code: str) -> dict:
    import httpx
    try:
        resp = httpx.get(f"{FUND_API_BASE}/realtime?codes={code}", timeout=10)
        return resp.json().get(code, {})
    except Exception:
        return {}


def fetch_fund_list() -> dict:
    import httpx
    today = __import__('datetime').date.today().isoformat()
    cache_key = f"fund_list:{today}"
    cached = cache.get(cache_key)
    if cached:
        return cached
    try:
        resp = httpx.get(f"{FUND_API_BASE}/funds", timeout=10)
        result = resp.json().get("funds", {})
        cache.set(cache_key, result, ttl=cache.TTL_FUND_LIST)
        return result
    except Exception:
        return {"020722": "国寿数字经济A", "007300": "国联安半导体ETF联接A"}


# ================================================================
# API ENDPOINTS
# ================================================================

@app.get("/api/status")
def get_status():
    p = db.get_portfolio()
    if not p:
        return {"initialized": False}
    positions = db.get_positions()
    pos_value = sum(pos["total_invested"] for pos in positions)
    total_assets = p["cash"] + pos_value
    total_pnl = total_assets - p["initial_capital"]
    return_rate = (total_pnl / p["initial_capital"]) * 100 if p["initial_capital"] > 0 else 0
    return {
        "initialized": True,
        "initial_capital": round(p["initial_capital"], 2),
        "cash": round(p["cash"], 2),
        "total_invested": round(p["total_invested"], 2),
        "position_value": round(pos_value, 2),
        "total_assets": round(total_assets, 2),
        "total_pnl": round(total_pnl, 2),
        "return_rate": round(return_rate, 2),
        "updated_at": p["updated_at"],
    }


@app.post("/api/init")
def init_simulation(req: InitRequest):
    if req.capital <= 0:
        raise HTTPException(400, "资本金必须>0")
    db.init_portfolio(req.capital)
    fund_list = fetch_fund_list()
    names = {}
    for code in req.fund_pool:
        names[code] = fund_list.get(code, code)
    db.set_fund_pool(req.fund_pool, names)
    return {"status": "ok", "capital": req.capital, "funds": req.fund_pool}


@app.get("/api/positions")
def get_positions():
    positions = db.get_positions()
    p = db.get_portfolio()
    cash = p["cash"] if p else 0
    fund_list = fetch_fund_list()
    result = []
    for pos in positions:
        code = pos["fund_code"]
        rt = fetch_realtime(code)
        current_nav = rt.get("gsz") or rt.get("nav") or 0
        shares = pos["shares"]
        current_value = shares * current_nav if current_nav and shares > 0 else pos["total_invested"]
        pnl = current_value - pos["total_invested"]
        pnl_pct = (pnl / pos["total_invested"]) * 100 if pos["total_invested"] > 0 else 0
        days_held = 0
        if pos["buy_date"]:
            try:
                bd = datetime.fromisoformat(pos["buy_date"])
                days_held = (datetime.now() - bd).days
            except:
                pass
        result.append({
            "fund_code": code,
            "fund_name": fund_list.get(code, pos["fund_name"]),
            "shares": round(shares, 4),
            "avg_cost": round(pos["avg_cost"], 4),
            "current_value": round(current_value, 2),
            "total_invested": round(pos["total_invested"], 2),
            "pnl": round(pnl, 2),
            "pnl_pct": round(pnl_pct, 2),
            "buy_date": pos["buy_date"],
            "days_held": days_held,
        })
    return {"positions": result, "cash": round(cash, 2)}


@app.get("/api/trades")
def get_trades(limit: int = 100):
    trades = db.get_trades(limit)
    fund_list = fetch_fund_list()
    return {
        "trades": [
            {
                "id": t["id"],
                "fund_code": t["fund_code"],
                "fund_name": fund_list.get(t["fund_code"], t["fund_name"]),
                "action": t["action"],
                "amount": round(t["amount"], 2),
                "shares": round(t["shares"], 4),
                "price": round(t["price"], 4),
                "reason": t["reason"],
                "decision_id": t["decision_id"],
                "created_at": t["created_at"],
            }
            for t in trades
        ]
    }


@app.get("/api/decisions")
def get_decisions(limit: int = 50):
    decisions = db.get_decisions(limit)
    return {
        "decisions": [
            {
                "id": d["id"],
                "status": d["status"],
                "decision_type": d.get("decision_type", "AI"),
                "sector_report": d["sector_report"],
                "score_report": d["score_report"],
                "risk_report": d["risk_report"],
                "pm_reasoning": d["pm_reasoning"],
                "final_actions": json.loads(d["final_actions"]) if isinstance(d["final_actions"], str) else d["final_actions"],
                "created_at": d["created_at"],
            }
            for d in decisions
        ]
    }


@app.get("/api/equity")
def get_equity():
    records = db.get_daily_pnl()
    return {
        "records": [
            {
                "date": r["date"],
                "total_assets": round(r["total_assets"], 2),
                "cash": round(r["cash"], 2),
                "position_value": round(r["position_value"], 2),
                "daily_pnl": round(r["daily_pnl"], 2),
                "cumulative_pnl": round(r["cumulative_pnl"], 2),
                "return_rate": round(r["return_rate"], 2),
            }
            for r in records
        ]
    }


@app.get("/api/funds")
def get_available_funds():
    fund_list = fetch_fund_list()
    pool = db.get_fund_pool()
    pool_codes = {f["code"] for f in pool}
    return {
        "available": [{"code": k, "name": v, "in_pool": k in pool_codes} for k, v in fund_list.items()],
        "pool": [{"code": f["code"], "name": f["name"]} for f in pool if f["enabled"]],
    }


@app.post("/api/pool")
def update_fund_pool(data: dict):
    codes = data.get("codes", [])
    fund_list = fetch_fund_list()
    names = {code: fund_list.get(code, code) for code in codes}
    db.set_fund_pool(codes, names)
    return {"status": "ok", "count": len(codes)}


@app.post("/api/analyze")
def run_analysis(force: bool = False):
    """完整决策链路（LangGraph）：交易日检查 → 数据 → 指标 → [三Agent并行] → PM → 校验 → 执行"""
    p = db.get_portfolio()
    if not p:
        raise HTTPException(400, "请先初始化（POST /api/init）")

    fund_pool = db.get_fund_pool()
    pool_codes = [f["code"] for f in fund_pool if f["enabled"]]
    if not pool_codes:
        raise HTTPException(400, "候选基金池为空")

    fund_list = fetch_fund_list()
    fund_data = {code: {"name": fund_list.get(code, code)} for code in pool_codes}

    # 初始化 LangGraph State
    initial_state = {
        "pool_codes":      pool_codes,
        "fund_data":       fund_data,
        "force":           force,
        "nav_history":     {},
        "indicators":      {},
        "macro_context":   "",
        "realtime_prices": {},
        "sector_report":   "",
        "score_report":    "",
        "risk_report":     "",
        "pm_actions":      [],
        "pm_reasoning":    "",
        "decision_type":   "AI",
        "valid_actions":   [],
        "blocked":         [],
        "executed":        [],
        "decision_id":     0,
        "skip":            False,
        "skip_reason":     "",
        "error":           None,
    }

    # 执行 LangGraph 工作流
    workflow = get_workflow()
    final_state = workflow.invoke(initial_state)

    # 跳过（非交易日）
    if final_state.get("skip"):
        return {"status": "skip", "reason": final_state.get("skip_reason", "非交易日")}

    # 读取执行后的最新组合状态
    p_after = db.get_portfolio()
    positions_after = db.get_positions()
    pos_value = sum(pos["total_invested"] for pos in positions_after)
    cash = p_after["cash"] if p_after else 0
    total_assets = cash + pos_value
    total_pnl = total_assets - p["initial_capital"]
    return_rate = (total_pnl / p["initial_capital"]) * 100 if p["initial_capital"] > 0 else 0

    return {
        "status":        "ok",
        "decision_id":   final_state.get("decision_id", 0),
        "decision_type": final_state.get("decision_type", "AI"),
        "executed":      final_state.get("executed", []),
        "blocked":       final_state.get("blocked", []),
        "macro_context": final_state.get("macro_context", ""),
        "portfolio_after": {
            "cash":           round(cash, 2),
            "position_value": round(pos_value, 2),
            "total_assets":   round(total_assets, 2),
            "total_pnl":      round(total_pnl, 2),
            "return_rate":    round(return_rate, 2),
        },
        "reports": {
            "sector": final_state.get("sector_report", ""),
            "score":  final_state.get("score_report", ""),
            "risk":   final_state.get("risk_report", ""),
            "pm":     final_state.get("pm_reasoning", ""),
        },
    }


def validate_trades(actions: list, positions: list, portfolio: dict, fund_list: dict) -> tuple[list, list]:
    """
    交易规则校验：拦截不合理交易。
    Returns: (valid_actions, blocked_reasons)
    """
    init_capital = portfolio.get("initial_capital", 50000)
    cash = portfolio.get("cash", 0)
    MAX_POSITIONS = 99  # 不限制持仓数量
    MAX_SINGLE_PCT = 60

    valid = []
    blocked = []
    current_codes = {p["fund_code"] for p in positions}
    buy_targets = [a for a in actions if a.get("action") == "buy"]
    sell_targets = [a for a in actions if a.get("action") == "sell"]

    # 计算卖出后的预计状态
    projected_cash = cash
    projected_positions = {p["fund_code"]: p["total_invested"] for p in positions}
    for a in sell_targets:
        code = a["fund_code"]
        amt = min(a["amount"], projected_positions.get(code, 0))
        projected_cash += amt
        projected_positions[code] = projected_positions.get(code, 0) - amt
        if projected_positions[code] <= 0:
            del projected_positions[code]
            current_codes.discard(code)

    for a in actions:
        code = a["fund_code"]
        action = a["action"]
        amount = a["amount"]
        name = fund_list.get(code, code)

        if action == "buy":
            # 规则1: 最多持有3只
            if len(current_codes) >= MAX_POSITIONS and code not in current_codes:
                blocked.append(f"买入{code}超过持仓上限({MAX_POSITIONS}只)")
                continue
            # 规则2: 现金不足
            if amount > projected_cash:
                amount = projected_cash
                if amount < 100:
                    blocked.append(f"买入{code}现金不足")
                    continue
            # 规则3: 单只不超过总额60%
            total_after = projected_positions.get(code, 0) + amount
            if total_after / init_capital * 100 > MAX_SINGLE_PCT:
                amount = init_capital * MAX_SINGLE_PCT / 100 - projected_positions.get(code, 0)
                amount = max(amount, 0)
                if amount < 100:
                    blocked.append(f"买入{code}超过单只上限({MAX_SINGLE_PCT}%)")
                    continue
            a["amount"] = round(amount, -1)  # 取整
            projected_cash -= amount
            projected_positions[code] = projected_positions.get(code, 0) + amount
            current_codes.add(code)
            valid.append(a)

        elif action == "sell":
            existing = next((p for p in positions if p["fund_code"] == code), None)
            if not existing:
                continue
            # 规则4: 7天惩罚检查
            days_held = 0
            if existing["buy_date"]:
                try:
                    bd = datetime.fromisoformat(existing["buy_date"])
                    days_held = (datetime.now() - bd).days
                except:
                    pass
            if days_held < 7 and existing["total_invested"] > 1000:
                # 7天内卖要罚1.5%，提醒但允许执行（用户知道代价）
                a["reason"] += f"(<7天,赎1.5%)"
            valid.append(a)
            projected_cash += amount
            projected_positions[code] = projected_positions.get(code, 0) - amount
            if projected_positions.get(code, 0) <= 0:
                current_codes.discard(code)

        elif action == "hold":
            pass  # hold 不操作

    return valid, blocked


@app.post("/api/reset")
def reset_simulation(data: dict = {}):
    capital = float(data.get("capital", 50000))
    db.init_portfolio(capital)
    return {"status": "ok", "capital": capital}
