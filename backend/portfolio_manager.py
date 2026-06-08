"""
Portfolio Manager — 分层决策引擎
第1层：硬规则（不走LLM），第2层：LLM仲裁，第3层：Cost校验
"""
import json
from agents.base import call_deepseek


def decide(
    sector_report: str,
    score_report: str,
    risk_report: str,
    portfolio_summary: dict,
    positions: list[dict],
    fund_data: dict,
    macro_context: str = "",
) -> tuple[list[dict], str, str]:
    """
    Returns: (actions, reasoning, decision_type)
    decision_type: "RULE" (code规则), "AI" (LLM仲裁)
    """
    # Parse reports
    try:
        sector = json.loads(sector_report)
    except (json.JSONDecodeError, TypeError):
        sector = {"ranked": [], "reason": sector_report[:200]}

    try:
        scores = json.loads(score_report)
    except (json.JSONDecodeError, TypeError):
        scores = {"scores": {}, "highlight": score_report[:200]}

    try:
        risk = json.loads(risk_report)
    except (json.JSONDecodeError, TypeError):
        risk = {"risk_level": "中", "warnings": [], "max_position_pct": 60, "suggested_cash_pct": 20}

    ranked = sector.get("ranked", [])
    score_map = scores.get("scores", {})
    risk_level = risk.get("risk_level", "中")
    warnings = risk.get("warnings", [])
    max_pos_pct = risk.get("max_position_pct", 60)
    suggested_cash_pct = risk.get("suggested_cash_pct", 20)

    total_assets = portfolio_summary.get("total_assets", 0)
    cash = portfolio_summary.get("cash", 0)
    cash_pct = cash / total_assets * 100 if total_assets > 0 else 100
    init_capital = portfolio_summary.get("initial_capital", 50000)

    # --- Strategy config (tunable) ---
    MAX_POSITIONS = 99  # 不限制持仓数量
    MAX_SINGLE_PCT = 60
    MIN_CASH_PCT = 20
    BUY_CASH_RATIO = 0.4  # 每次买入用现金的多少比例
    SELL_SCORE_THRESHOLD = 30  # 评分低于此值考虑卖出
    AUTO_BUY_SCORE = 75  # 评分高于此值可自动买入
    TOP_N_THRESHOLD = 2  # 轮动前N名才考虑买入

    # ================================================================
    # TIER 1: HARD RULES (no LLM)
    # ================================================================
    actions = []

    # Current position codes set
    existing_codes = {p["fund_code"] for p in positions}

    # --- RULE 1: risk极高 → 强制减仓到最低 ---
    if risk_level == "极高":
        for pos in positions:
            actions.append({
                "fund_code": pos["fund_code"],
                "action": "sell",
                "amount": pos["total_invested"] * 0.5,  # 卖一半
                "reason": f"风控极高强制减仓({','.join(warnings)})",
                "confidence": 1.0,
            })
        decision_type = "RULE"
        reasoning = f"风控等级极高，{', '.join(warnings)}，强制减仓50%"
        return actions, reasoning, decision_type

    # --- RULE 2: 持仓基金评分 < threshold → 卖出 ---
    for pos in positions:
        code = pos["fund_code"]
        sc = score_map.get(code, 50)
        if sc < SELL_SCORE_THRESHOLD and pos["total_invested"] > 500:
            # 检查排名是否也在下滑
            rank = ranked.index(code) + 1 if code in ranked else 99
            if rank > TOP_N_THRESHOLD + 1:
                actions.append({
                    "fund_code": code,
                    "action": "sell",
                    "amount": pos["total_invested"] * 0.5,
                    "reason": f"评分{sc}低于阈值，排名第{rank}",
                    "confidence": 0.8,
                })

    # --- RULE 3: 有现金+有候选 → 按评分自动买入（不限数量）---
    for rank_idx, code in enumerate(ranked):
        if rank_idx >= TOP_N_THRESHOLD:
            break  # 只看前N名
        if code in existing_codes:
            continue  # 已经持有
        sc = score_map.get(code, 0)
        if sc >= AUTO_BUY_SCORE:
            buy_amt = min(cash * BUY_CASH_RATIO, init_capital * (MAX_SINGLE_PCT / 100) * 0.5)
            if buy_amt >= 500:
                    actions.append({
                        "fund_code": code,
                        "action": "buy",
                        "amount": round(buy_amt, -1),  # 取整到10
                        "reason": f"轮动第{rank_idx+1}+评分{sc}，自动买入",
                        "confidence": 0.9,
                    })
                    cash -= buy_amt

    # ================================================================
    # TIER 2: LLM ARBITRATION (only if rules didn't cover it)
    # ================================================================
    if not actions or cash > 0:
        llm_actions, llm_reasoning = _llm_arbitrate(
            sector_report, score_report, risk_report,
            portfolio_summary, positions, fund_data,
            macro_context, ranked, score_map, risk_level,
            existing_codes, actions, cash, warnings,
        )
        actions.extend(llm_actions)
        decision_type = "AI" if not actions else "RULE+AI"
        reasoning = llm_reasoning if actions else reasoning
    else:
        decision_type = "RULE"
        reasoning = "硬规则覆盖本次决策"

    # --- TIER 3: Cost validation happens in main.py ---

    return actions, reasoning, decision_type


def _llm_arbitrate(
    sector_report, score_report, risk_report,
    portfolio_summary, positions, fund_data,
    macro_context, ranked, score_map, risk_level,
    existing_codes, rule_actions, cash, risk_warnings,
) -> tuple:
    """LLM仲裁 — 处理规则未覆盖的模糊情况。"""
    total_assets = portfolio_summary.get("total_assets", 0)
    cash_pct = cash / total_assets * 100 if total_assets > 0 else 100

    positions_str = "\n".join([
        f"{p['fund_code']} {p['fund_name']}: 投入{p['total_invested']:.0f}元, 份额{p['shares']:.2f}"
        for p in positions
    ]) if positions else "空仓"

    rule_summary = "; ".join([
        f"{a['action']} {a['fund_code']} ¥{a['amount']:.0f}({a['reason']})"
        for a in rule_actions
    ]) if rule_actions else "无"

    prompt = f"""你是一位投资组合经理。以下是当前的市场环境、分析师报告和已有规则决策，请处理规则未覆盖的剩余事项。

【外部市场】
{macro_context}

【当前组合】
- 总资产: {total_assets:.0f}元, 现金: {cash:.0f}元 ({cash_pct:.0f}%)
- 现有持仓:
{positions_str}

【已有规则决策（已执行）】
{rule_summary}

【行业轮动排名】
{json.dumps(ranked, ensure_ascii=False)}

【评分报告】
{json.dumps(score_map, ensure_ascii=False)}

【风控】
等级: {risk_level}, 警告: {', '.join(risk_warnings)}

【剩余待处理】
- 现金剩余: {cash:.0f}元
- 规则未覆盖的基金: 是否需要额外操作？
- 如果轮动排名前列的基金评分一般、但外部市场环境好，可以考虑补仓
- 如果外部市场风险大（美股大跌/A股大跌），优先谨慎

决策规则：
1. 不限制持仓数量，可持有任意多只
2. 单只不超过总额60%
3. 无需重复规则已做的事情
4. 如果没有需调整的，输出 hold
5. 卖出理由必须明确（评分低/排名下降/风控/外部风险）
6. 买入金额为剩余现金的30-50%

输出纯JSON（不要多余文字）：
{{"actions": [{{"fund_code":"代码","action":"buy/sell/hold","amount":金额,"reason":"理由","confidence":0.0~1.0}}], "reasoning":"简短的决策逻辑"}}
"""
    result = call_deepseek(prompt)
    try:
        pm_json = json.loads(result)
        return pm_json.get("actions", []), pm_json.get("reasoning", "")
    except (json.JSONDecodeError, TypeError):
        return [], result[:200]
