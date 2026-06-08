"""
基金评分 Agent — 使用 LangChain Prompt + JsonOutputParser
"""
import json
from langchain_core.prompts import ChatPromptTemplate
from .base import get_llm, json_parser


_PROMPT = ChatPromptTemplate.from_messages([
    ("user", """你是一位基金评级分析师。根据以下定量指标给每只基金综合评分（0-100分）。

评分权重：
- 夏普比率：30%（越高越好，夏普>1为优秀）
- 上涨天数占比：20%（越高越好）
- 最大回撤：25%（越低越好，<10%为优秀）
- 总收益：25%（越高越好）

规则：
- 评分要拉开差距，好的基金80+，差的40-
- 如果一只基金回撤超过20%，自动扣20分
- 如果夏普比率为负，自动扣15分
- 输出格式必须是纯JSON，不要其他文字

输出JSON格式：
{{"scores": {{"基金代码": 分数}}, "highlight": "核心结论（中文，80字内）"}}

基金指标数据：
{fund_lines}
"""),
])


def analyze(fund_data: dict, nav_history: dict, indicators: dict = None) -> str:
    lines = []
    for code, info in fund_data.items():
        ind = indicators.get(code, {}) if indicators else {}
        if ind:
            lines.append(
                f"{code} {info['name']}: "
                f"年化夏普{ind['sharpe']:.2f}, "
                f"上涨天数占比{ind['up_ratio']:.0f}%, "
                f"最大回撤{ind['max_dd']:.1f}%, "
                f"60日收益{ind['ret_60']:.1f}%"
            )
        else:
            history = nav_history.get(code, [])
            if not history or len(history) < 5:
                continue
            recent = history[:min(120, len(history))]
            # recent[0]=最新, recent[-1]=最旧
            first_nav, last_nav = recent[-1]["nav"], recent[0]["nav"]
            total_return = ((last_nav / first_nav) - 1) * 100
            daily_returns = []
            for i in range(len(recent) - 1):
                daily_returns.append((recent[i]["nav"] / recent[i + 1]["nav"]) - 1)
            avg_dr = sum(daily_returns) / len(daily_returns) if daily_returns else 0
            std_dr = (
                (sum((d - avg_dr) ** 2 for d in daily_returns) / len(daily_returns)) ** 0.5
                if daily_returns else 1
            )
            sharpe = (avg_dr / std_dr) * (252 ** 0.5) if std_dr > 0 else 0
            up_days = sum(1 for d in daily_returns if d > 0)
            up_ratio = up_days / len(daily_returns) * 100 if daily_returns else 50
            peak, max_dd = recent[-1]["nav"], 0
            for r in recent:
                if r["nav"] > peak:
                    peak = r["nav"]
                dd = (peak - r["nav"]) / peak * 100
                if dd > max_dd:
                    max_dd = dd
            lines.append(
                f"{code} {info['name']}: "
                f"总收益{total_return:.1f}%, "
                f"年化夏普{sharpe:.2f}, "
                f"上涨天数占比{up_ratio:.0f}%, "
                f"最大回撤{max_dd:.1f}%"
            )

    if not lines:
        return json.dumps({"scores": {}, "highlight": "无足够数据"})

    chain = _PROMPT | get_llm(temperature=0.3) | json_parser
    try:
        result = chain.invoke({"fund_lines": "\n".join(lines)})
        return json.dumps(result, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"scores": {}, "highlight": f"分析失败: {e}"})
