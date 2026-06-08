"""
行业轮动 Agent — 使用 LangChain Prompt + JsonOutputParser
"""
import json
from langchain_core.prompts import ChatPromptTemplate
from .base import get_llm, json_parser


_PROMPT = ChatPromptTemplate.from_messages([
    ("user", """你是一位A股基金行业轮动分析师。分析以下基金近期表现，按动量强弱从高到低排序。

规则：
1. 近7日涨幅越大 > 排名越前
2. 近30日涨幅 > 近60日涨幅 = 加速上涨信号
3. 近30日涨幅 < 近60日涨幅 = 动能衰减
4. 最大回撤小的优先
5. 动量"加速" > 动量"衰减"
6. 输出格式必须是纯JSON，不要其他文字

输出JSON格式：
{{"ranked": ["基金代码1", "基金代码2", ...], "reason": "你的分析结论（中文，100字内）"}}

基金数据：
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
                f"7日{ind['ret_7']:.1f}%, 30日{ind['ret_30']:.1f}%, "
                f"60日{ind['ret_60']:.1f}%, 动量{ind['momentum']}, "
                f"回撤{ind['max_dd']:.1f}%"
            )
        else:
            history = nav_history.get(code, [])
            if not history:
                continue
            recent = history[:min(60, len(history))]
            # recent[0]=最新, recent[-1]=最旧
            n = len(recent)
            change_60 = ((recent[0]["nav"] / recent[-1]["nav"]) - 1) * 100 if n > 1 else 0
            change_30 = ((recent[0]["nav"] / recent[min(29, n - 1)]["nav"]) - 1) * 100 if n > 30 else 0
            change_7 = ((recent[0]["nav"] / recent[min(6, n - 1)]["nav"]) - 1) * 100 if n > 7 else 0
            peak = recent[-1]["nav"]
            max_dd = 0
            for r in recent:
                if r["nav"] > peak:
                    peak = r["nav"]
                dd = (peak - r["nav"]) / peak * 100
                if dd > max_dd:
                    max_dd = dd
            lines.append(
                f"{code} {info['name']}: "
                f"60日涨幅{change_60:.1f}%, 30日{change_30:.1f}%, "
                f"7日{change_7:.1f}%, 最大回撤{max_dd:.1f}%"
            )

    if not lines:
        return json.dumps({"ranked": [], "reason": "无足够数据"})

    chain = _PROMPT | get_llm(temperature=0.3) | json_parser
    try:
        result = chain.invoke({"fund_lines": "\n".join(lines)})
        return json.dumps(result, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"ranked": [], "reason": f"分析失败: {e}"})
