"""
风控预警 Agent — 使用 LangChain Prompt + JsonOutputParser
修复：使用 current_value（市值）而非 total_invested（成本）
"""
import json
from langchain_core.prompts import ChatPromptTemplate
from .base import get_llm, json_parser


_PROMPT = ChatPromptTemplate.from_messages([
    ("user", """你是一位风控专家。评估以下模拟投资组合的风险状况。

评分规则：
1. 风险等级：低/中/高/极高
2. 最大建议仓位：单只不超过总额度的60%
3. 如果最大回撤>15% 预警，>25% 建议止损
4. 如果单只集中度>50%，预警集中度风险
5. 如果现金占比<20%，预警流动性风险

输出纯JSON（不要其他文字）：
{{"risk_level": "低/中/高/极高", "warnings": ["预警1", "预警2"], "max_position_pct": 60, "suggested_cash_pct": 20}}

组合数据：
{portfolio_lines}
"""),
])


def analyze(
    portfolio_summary: dict,
    positions: list[dict],
    nav_history: dict,
    fund_data: dict,
) -> str:
    lines = [
        f"总资产: {portfolio_summary.get('total_assets', 0):.0f}元",
        f"持仓市值: {portfolio_summary.get('position_value', 0):.0f}元",
        f"现金: {portfolio_summary.get('cash', 0):.0f}元",
    ]

    if positions:
        lines.append("\n持仓明细：")
        total_value = sum(
            p.get("current_value", p["total_invested"]) for p in positions
        )
        for pos in positions:
            code = pos["fund_code"]
            # 优先用实时市值，其次用成本
            current_value = pos.get("current_value", pos["total_invested"])
            pnl_pct = pos.get("pnl_pct", 0)

            # 计算近60日最大回撤
            history = nav_history.get(code, [])
            dd = 0
            if history:
                recent = history[:min(60, len(history))]
                peak = recent[-1]["nav"]  # 最旧价格作为起始峰值
                for r in recent:
                    if r["nav"] > peak:
                        peak = r["nav"]
                    d = (peak - r["nav"]) / peak * 100
                    if d > dd:
                        dd = d

            name = fund_data.get(code, {}).get("name", code)
            concentration = current_value / total_value * 100 if total_value > 0 else 0
            lines.append(
                f"  {code} {name}: "
                f"成本{pos['total_invested']:.0f}元, "
                f"市值{current_value:.0f}元, "
                f"盈亏{pnl_pct:+.1f}%, "
                f"集中度{concentration:.0f}%, "
                f"近60日最大回撤{dd:.1f}%"
            )

    chain = _PROMPT | get_llm(temperature=0.1) | json_parser
    try:
        result = chain.invoke({"portfolio_lines": "\n".join(lines)})
        return json.dumps(result, ensure_ascii=False)
    except Exception as e:
        return json.dumps({
            "risk_level": "中",
            "warnings": [f"风控分析失败: {e}"],
            "max_position_pct": 60,
            "suggested_cash_pct": 20,
        })
