"""
宏观分析 Agent - 获取外部市场环境信息
分析市场情绪、流动性、政策面等因素
"""
import json
from langchain_core.prompts import ChatPromptTemplate
from .base import get_llm, json_parser
from .enhanced_base import EnhancedAgent, AgentRole, AgentAnalysis


class MacroAnalyzer(EnhancedAgent):
    """宏观分析 Agent"""
    
    def __init__(self):
        super().__init__(AgentRole.MACRO, base_confidence=0.75)
        self._prompt = ChatPromptTemplate.from_messages([
            ("user", """你是一位宏观经济分析师。基于以下市场信号评估当前 A 股市场环境。

评估要点：
1. 市场温度：极度悲观(-2) / 悲观(-1) / 中立(0) / 乐观(1) / 极度乐观(2)
2. 流动性环境：紧(-1) / 中立(0) / 宽松(1)
3. 政策面：负面(-1) / 中立(0) / 正面(1)
4. 建议仓位：保守(30%) / 中等(50%) / 积极(70%) / 激进(90%)
5. 建议关注板块：科技 / 消费 / 医药 / 金融 / 其他

数据输入：
{market_data}

输出纯JSON（不要多余文字）：
{{
  "market_sentiment": 0,
  "liquidity": 0,
  "policy_tone": 1,
  "suggested_position_pct": 50,
  "focus_sectors": ["科技"],
  "warnings": [],
  "opportunity": "市场平衡，建议均衡配置",
  "confidence": 0.7
}}
""")
        ])
    
    def analyze(self, market_indicators: dict = None, **kwargs) -> AgentAnalysis:
        """
        执行宏观分析
        
        Args:
            market_indicators: 市场指标字典
        
        Returns:
            AgentAnalysis: 分析结果
        """
        market_indicators = market_indicators or {}
        
        # 构建市场数据文本
        market_data = f"""
中国10年国债收益率: {market_indicators.get('bond_10y', 2.5):.2f}%
上证指数: {market_indicators.get('sh', 3000):.0f}
深证成指: {market_indicators.get('sz', 10000):.0f}
创业板指: {market_indicators.get('cy', 2100):.0f}
沪深300: {market_indicators.get('hs300', 4000):.0f}
融资余额: {market_indicators.get('margin_balance', 0):.2f}亿元
北向资金净流入: {market_indicators.get('north_flow', 0):.2f}亿元
        """
        
        chain = self._prompt | get_llm(temperature=0.2) | json_parser
        try:
            result = chain.invoke({"market_data": market_data})
        except Exception as e:
            result = {
                "market_sentiment": 0,
                "liquidity": 0,
                "policy_tone": 0,
                "suggested_position_pct": 50,
                "focus_sectors": [],
                "warnings": [f"分析失败: {str(e)[:50]}"],
                "opportunity": "",
                "confidence": 0.0
            }
        
        confidence = result.get("confidence", 0.7)
        self.current_confidence = confidence
        
        analysis = AgentAnalysis(
            agent_role=AgentRole.MACRO,
            content=result,
            confidence=confidence,
            reasoning=result.get("opportunity", "宏观分析已完成"),
            key_metrics={
                "market_sentiment": result.get("market_sentiment", 0),
                "liquidity": result.get("liquidity", 0),
                "policy_tone": result.get("policy_tone", 0),
                "suggested_position_pct": result.get("suggested_position_pct", 50),
            },
            concerns=result.get("warnings", []),
            suggested_actions=result.get("focus_sectors", []),
        )
        
        self.record_decision(analysis)
        return analysis
    
    def explain(self, analysis: AgentAnalysis, query: str) -> str:
        """解释宏观分析"""
        if not analysis:
            return "无宏观分析数据"
        
        content = analysis.content
        explanation = f"""
【宏观分析解释】

市场温度: {content.get('market_sentiment', 0)} (极悲观-2 ~ 极乐观+2)
流动性: {content.get('liquidity', 0)} (紧-1 ~ 宽松+1)
政策面: {content.get('policy_tone', 0)} (负面-1 ~ 正面+1)

建议配置：
- 建议仓位: {content.get('suggested_position_pct', 50)}%
- 关注板块: {', '.join(content.get('focus_sectors', []))} 

风险提示：
{chr(10).join(['- ' + w for w in content.get('warnings', [])])}

机会分析：
{content.get('opportunity', '暂无特殊机会')}

查询补充说明：{query}
        """
        return explanation
