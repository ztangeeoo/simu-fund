"""
风控预警 Agent — 评估当前组合风险
"""
import json
from .base import call_deepseek


def analyze(portfolio_summary: dict, positions: list[dict], nav_history: dict, fund_data: dict) -> str:
    lines = [f"总资产: {portfolio_summary.get('total_assets', 0):.0f}元"]
    lines.append(f"持仓市值: {portfolio_summary.get('position_value', 0):.0f}元")
    lines.append(f"现金: {portfolio_summary.get('cash', 0):.0f}元")

    if positions:
        lines.append("\n持仓明细：")
        for pos in positions:
            code = pos["fund_code"]
            history = nav_history.get(code, [])
            dd = 0
            if history:
                recent = history[:min(60, len(history))]
                peak = recent[-1]["nav"]
                for r in recent:
                    if r["nav"] > peak:
                        peak = r["nav"]
                    d = (peak - r["nav"]) / peak * 100
                    if d > dd:
                        dd = d
            name = fund_data.get(code, {}).get("name", code)
            lines.append(
                f"  {code} {name}: 投入{pos['total_invested']:.0f}元, "
                f"当前估值{pos['total_invested']:.0f}元, "
                f"近60日最大回撤{dd:.1f}%"
            )

        # Concentration
        total = sum(p["total_invested"] for p in positions)
        concentration = []
        for p in positions:
            ratio = p["total_invested"] / total * 100 if total > 0 else 0
            concentration.append(f"{p['fund_code']} {ratio:.0f}%")
        lines.append(f"\n持仓集中度: {' | '.join(concentration)}")

    prompt = f"""你是一位风控专家。评估以下模拟投资组合的风险状况。

评分规则：
1. 风险等级：低/中/高/极高
2. 最大建议仓位：单只不超过总额度的60%
3. 如果最大回撤>15% 预警，>25% 建议止损
4. 如果单只集中度>50%，预警集中度风险
5. 如果现金占比<20%，预警流动性风险

输出JSON格式（必须纯JSON，不要其他文字）：
{{"risk_level": "低/中/高/极高", "warnings": ["预警1", "预警2"], "max_position_pct": 60, "suggested_cash_pct": 20}}

组合数据：
{chr(10).join(lines)}
"""
    return call_deepseek(prompt)
