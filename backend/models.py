from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


class InitRequest(BaseModel):
    capital: float = 50000.0
    fund_pool: list[str] = ["020722", "007300"]


class TradeAction(BaseModel):
    fund_code: str
    action: str  # buy / sell / hold
    amount: float = 0
    reason: str = ""
    confidence: float = 0.0


class DecisionResult(BaseModel):
    actions: list[TradeAction]
    sector_report: str = ""
    score_report: str = ""
    risk_report: str = ""
    pm_reasoning: str = ""


class Position(BaseModel):
    fund_code: str
    fund_name: str
    shares: float
    avg_cost: float
    current_value: float
    total_invested: float
    pnl: float = 0.0
    pnl_pct: float = 0.0
    buy_date: str = ""
    days_held: int = 0


class TradeRecord(BaseModel):
    id: int
    fund_code: str
    fund_name: str
    action: str
    amount: float
    shares: float
    price: float
    reason: str
    decision_id: int
    created_at: str


class DecisionRecord(BaseModel):
    id: int
    status: str
    sector_report: str
    score_report: str
    risk_report: str
    pm_reasoning: str
    final_actions: str
    created_at: str


class PnLSummary(BaseModel):
    initial_capital: float
    current_capital: float
    total_invested: float
    total_pnl: float
    total_return_pct: float
    cash: float
    position_value: float
    total_assets: float


class FundInfo(BaseModel):
    code: str
    name: str
    enabled: bool = True
