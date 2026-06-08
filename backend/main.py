"""
simu-fund — FastAPI 后端主入口
宏观市场数据 + 分层PM决策 + 交易规则校验
"""
import json
import os
import sys
import re
from datetime import datetime, date
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

sys.path.insert(0, os.path.dirname(__file__))

import database as db
from models import *
from agents import sector_rotation, fund_scorer, risk_controller
from portfolio_manager import decide as pm_decide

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
# MARKET CONTEXT — 纯实时数字，不走LLM
# ================================================================
def fetch_market_context() -> str:
    """生成宏观市场简报：纯数字，无AI生成内容。"""
    import httpx
    parts = []

    # 1. US markets from fund_api
    try:
        us = httpx.get(f"{FUND_API_BASE}/us_markets", timeout=10).json()
        us_items = []
        for k, v in us.items():
            name = v.get("name", k)
            pct = v.get("change_pct", "0")
            us_items.append(f"{name} {pct}")
        if us_items:
            parts.append("美股: " + " | ".join(us_items))
    except Exception:
        parts.append("美股: 数据暂不可用")

    # 2. A-share indices direct from qt.gtimg.cn (same API as fund_api)
    try:
        a_idx = {"sh000001": "上证", "sh000688": "科创50", "sz399678": "半导体"}
        a_codes = ",".join(a_idx.keys())
        resp = httpx.get(f"https://qt.gtimg.cn/q={a_codes}", timeout=10)
        raw = resp.text
        a_items = []
        for line in raw.strip().split(";"):
            x = line.split("~")
            if len(x) > 32:
                code = x[2]
                if code in a_idx:
                    chg = x[32]
                    a_items.append(f"{a_idx[code]} {chg}")
        if a_items:
            parts.append("A股: " + " | ".join(a_items))
    except Exception:
        parts.append("A股: 数据暂不可用")

    return " | ".join(parts)


# ================================================================
# INDICATOR CALC — 一次性算完，3个Agent共享
# ================================================================
def compute_indicators(nav_history: dict) -> dict:
    """
    为每只基金预计算指标，返回 {code: {...}}
    消除Agent之间口径不一致。
    """
    result = {}
    for code, history in nav_history.items():
        if not history or len(history) < 5:
            continue
        prices = [r["nav"] for r in history]
        n = len(prices)
        latest = prices[-1]

        # Returns
        ret_7 = ((prices[-1] / prices[min(-7, -1, key=lambda i: i)]) - 1) * 100 if n >= 7 else 0
        ret_30 = ((prices[-1] / prices[-30]) - 1) * 100 if n >= 30 else 0
        ret_60 = ((prices[-1] / prices[0]) - 1) * 100 if n >= 60 else ret_30

        # Max drawdown (full period)
        peak = prices[0]
        max_dd = 0
        for p in prices:
            if p > peak:
                peak = p
            dd = (peak - p) / peak * 100
            if dd > max_dd:
                max_dd = dd

        # Sharpe-like: avg daily return / std
        daily_returns = []
        for i in range(n - 1):
            dr = (prices[i + 1] / prices[i]) - 1
            daily_returns.append(dr)
        avg_dr = sum(daily_returns) / len(daily_returns) if daily_returns else 0
        std_dr = (sum((d - avg_dr) ** 2 for d in daily_returns) / len(daily_returns)) ** 0.5 if daily_returns else 1
        sharpe = (avg_dr / std_dr) * (252 ** 0.5) if std_dr > 0 else 0

        up_days = sum(1 for d in daily_returns if d > 0)
        up_ratio = up_days / len(daily_returns) * 100 if daily_returns else 50

        # Momentum: 30d > 60d = accelerating, 30d < 60d = decelerating
        momentum = "加速" if ret_30 > ret_60 else "衰减"

        result[code] = {
            "ret_7": round(ret_7, 2),
            "ret_30": round(ret_30, 2),
            "ret_60": round(ret_60, 2),
            "max_dd": round(max_dd, 2),
            "sharpe": round(sharpe, 2),
            "up_ratio": round(up_ratio, 1),
            "momentum": momentum,
        }
    return result


# ================================================================
# TRADING DAY CHECK
# ================================================================
def is_trading_day() -> bool:
    """简单校验：周一~周五且非 1/1, 5/1, 10/1-10/7"""
    today = date.today()
    # Weekend
    if today.weekday() >= 5:
        return False
    # Major holidays (simplified)
    m = today.month
    d = today.day
    if (m == 1 and d == 1) or (m == 5 and d == 1):
        return False
    if m == 10 and 1 <= d <= 7:
        return False
    return True


# ================================================================
# DATA FETCHERS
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
    try:
        resp = httpx.get(f"{FUND_API_BASE}/funds", timeout=10)
        return resp.json().get("funds", {})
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
    """完整决策链路：宏观 → Agent并行 → PM分层 → 规则校验 → 执行"""
    p = db.get_portfolio()
    if not p:
        raise HTTPException(400, "请先初始化（POST /api/init）")

    # ---- RULE CHECK: 交易日 ----
    if not is_trading_day() and not force:
        return {"status": "skip", "reason": "非交易日，跳过决策"}

    positions = db.get_positions()
    fund_pool = db.get_fund_pool()
    pool_codes = [f["code"] for f in fund_pool if f["enabled"]]
    if not pool_codes:
        raise HTTPException(400, "候选基金池为空")

    fund_list = fetch_fund_list()
    fund_data = {code: {"name": fund_list.get(code, code)} for code in pool_codes}

    # ---- DATA: 拉净值 + 算指标 ----
    nav_history = {}
    for code in pool_codes:
        nav_history[code] = fetch_nav_history(code, 120)

    if not any(nav_history.values()):
        raise HTTPException(503, "无法获取基金净值数据")

    indicators = compute_indicators(nav_history)

    # ---- MACRO: 宏观市场数据 ----
    macro_context = fetch_market_context()

    # ---- STEP 1: 3个Agent并行分析 ----
    # Agent入口统一：传入预计算的indicators，不再各自查库
    sector_result = sector_rotation.analyze(fund_data, nav_history, indicators)
    score_result = fund_scorer.analyze(fund_data, nav_history, indicators)
    portfolio_summary = db.get_portfolio_summary()
    risk_result = risk_controller.analyze(portfolio_summary, positions, nav_history, fund_data)

    # ---- STEP 2: PM分层决策 ----
    pm_actions, pm_reasoning, decision_type = pm_decide(
        sector_result, score_result, risk_result,
        portfolio_summary, positions, fund_data,
        macro_context,
    )

    # ---- STEP 3: 交易规则校验（拦截废单）----
    actions, blocked = validate_trades(pm_actions, positions, p, fund_list)
    if blocked:
        pm_reasoning += f" | 拦截: {'; '.join(blocked)}"

    # ---- STEP 4: 执行 ----
    executed = []
    decision_id = db.add_decision(sector_result, score_result, risk_result, pm_reasoning, actions, decision_type)

    cash = p["cash"]
    for act in actions:
        code = act.get("fund_code", "")
        action = act.get("action", "hold")
        amount = float(act.get("amount", 0))
        reason = act.get("reason", "")
        name = fund_list.get(code, code)

        if action == "buy" and amount > 0:
            if amount > cash:
                amount = cash
            if amount < 100:
                continue
            nav_data = nav_history.get(code, [])
            price = nav_data[-1]["nav"] if nav_data else 1.0
            shares = amount / price
            existing = db.get_position(code)
            if existing:
                new_shares = existing["shares"] + shares
                new_cost = (existing["total_invested"] + amount) / new_shares
                new_invested = existing["total_invested"] + amount
                db.upsert_position(code, name, new_shares, new_cost, new_invested, existing["buy_date"])
            else:
                db.upsert_position(code, name, shares, price, amount, datetime.now().isoformat())
            db.add_trade(code, name, "buy", amount, shares, price, reason, decision_id)
            cash -= amount
            executed.append({"fund_code": code, "action": "buy", "amount": round(amount, 2), "shares": round(shares, 4)})

        elif action == "sell" and amount > 0:
            existing = db.get_position(code)
            if not existing:
                continue
            sell_ratio = min(amount / existing["total_invested"], 1.0) if existing["total_invested"] > 0 else 1.0
            sell_shares = existing["shares"] * sell_ratio
            sell_amount = existing["total_invested"] * sell_ratio
            # 7天惩罚 (already checked in validate_trades but keep here for safety)
            days_held = 0
            if existing["buy_date"]:
                try:
                    bd = datetime.fromisoformat(existing["buy_date"])
                    days_held = (datetime.now() - bd).days
                except:
                    pass
            penalty = 0
            if days_held < 7:
                penalty = sell_amount * 0.015
            nav_data = nav_history.get(code, [])
            price = nav_data[-1]["nav"] if nav_data else existing["avg_cost"]
            cash_in = sell_amount - penalty
            new_shares = existing["shares"] - sell_shares
            if new_shares <= 0.001:
                db.delete_position(code)
            else:
                db.upsert_position(code, name, new_shares, existing["avg_cost"], existing["total_invested"] - sell_amount, existing["buy_date"])
            db.add_trade(code, name, "sell", cash_in, sell_shares, price,
                         f"{reason}" + (f"(7天内赎回费{penalty:.2f}元)" if penalty > 0 else ""), decision_id)
            cash += cash_in
            executed.append({"fund_code": code, "action": "sell", "amount": round(cash_in, 2), "shares": round(sell_shares, 4)})

    # ---- 更新组合状态 ----
    total_invested = sum(p["total_invested"] for p in db.get_positions())
    db.update_portfolio_cash(cash, total_invested)

    pos_value = sum(p["total_invested"] for p in db.get_positions())
    total_assets = cash + pos_value
    total_pnl = total_assets - p["initial_capital"]
    return_rate = (total_pnl / p["initial_capital"]) * 100 if p["initial_capital"] > 0 else 0
    today = datetime.now().strftime("%Y-%m-%d")
    prev = db.get_daily_pnl(2)
    prev_assets = prev[-2]["total_assets"] if len(prev) >= 2 else total_assets
    daily_pnl = total_assets - prev_assets
    db.save_daily_pnl(today, cash, pos_value, total_assets, daily_pnl, total_pnl, return_rate)

    return {
        "status": "ok",
        "decision_id": decision_id,
        "decision_type": decision_type,
        "executed": executed,
        "blocked": blocked,
        "macro_context": macro_context,
        "portfolio_after": {
            "cash": round(cash, 2),
            "position_value": round(pos_value, 2),
            "total_assets": round(total_assets, 2),
            "total_pnl": round(total_pnl, 2),
            "return_rate": round(return_rate, 2),
        },
        "reports": {
            "sector": sector_result,
            "score": score_result,
            "risk": risk_result,
            "pm": pm_reasoning,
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
