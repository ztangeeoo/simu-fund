"""
改进的投资经理 PM v2 - 支持与其他 Agent 对话和多轮反馈
"""
import json
from typing import List, Dict, Any, Optional
from datetime import datetime

from agents.enhanced_base import EnhancedAgent, AgentRole, AgentAnalysis
from agents.meta_agent import MetaAgent
from agents.base import get_llm
from langchain_core.messages import HumanMessage


class PortfolioManagerV2(EnhancedAgent):
    """
    改进的投资经理 Agent
    
    功能：
    - 收集四个基础 Agent 的分析
    - 通过 MetaAgent 检测和消除冲突
    - 生成综合投资决策
    - 支持解释决策理由
    """
    
    def __init__(self):
        super().__init__(AgentRole.PM, base_confidence=0.80)
        self.meta_agent = MetaAgent(max_dialogue_rounds=2)
    
    def analyze(self,
                macro_analysis: AgentAnalysis,
                sector_analysis: AgentAnalysis,
                score_analysis: AgentAnalysis,
                risk_analysis: AgentAnalysis,
                portfolio_summary: dict,
                positions: list,
                **kwargs) -> AgentAnalysis:
        """
        综合分析所有 Agent 的输出
        
        Args:
            macro_analysis: 宏观分析结果
            sector_analysis: 行业轮动分析
            score_analysis: 基金评分分析
            risk_analysis: 风控分析
            portfolio_summary: 投资组合摘要
            positions: 当前持仓
        
        Returns:
            AgentAnalysis: PM 的决策结果
        """
        # 收集所有分析
        self.meta_agent.collect_analyses([
            macro_analysis,
            sector_analysis,
            score_analysis,
            risk_analysis,
        ])
        
        # 注册 Agent（用于对话）
        from agents.enhanced_base import agent_registry
        for analysis in [macro_analysis, sector_analysis, score_analysis, risk_analysis]:
            agent = agent_registry.get_agent(analysis.agent_role)
            if agent:
                self.meta_agent.register_agent(agent)
        
        # 检测冲突
        conflicts = self.meta_agent.detect_conflicts()
        
        # 迭代消除冲突
        while conflicts and self.meta_agent.dialogue_rounds < 2:
            self.meta_agent.resolve_conflicts()
            conflicts = self.meta_agent.detect_conflicts()
        
        # 综合决策
        synthesis = self.meta_agent.synthesize_decision()
        
        # 转换为交易行动
        actions = self._synthesize_to_actions(
            synthesis,
            portfolio_summary,
            positions,
            sector_analysis,
            score_analysis,
            risk_analysis
        )
        
        # 生成 PM 的最终分析
        pm_analysis = AgentAnalysis(
            agent_role=AgentRole.PM,
            content=synthesis,
            confidence=self._calculate_final_confidence(synthesis),
            reasoning=synthesis.get("reasoning", ""),
            key_metrics={
                "conflicts_detected": len([c for c in conflicts if not c.resolved]),
                "dialogue_rounds": self.meta_agent.dialogue_rounds,
                "proposed_actions": len(actions),
                "macro_sentiment": macro_analysis.content.get("market_sentiment", 0),
                "agent_weights": synthesis.get("agent_weights", {}),
            },
            suggested_actions=actions,
            concerns=self._identify_concerns(synthesis, risk_analysis),
        )
        
        self.record_decision(pm_analysis)
        return pm_analysis
    
    def explain(self, analysis: AgentAnalysis, query: str) -> str:
        """
        解释为什么做出这个决策
        """
        prompt = f"""
作为投资经理，请解释您的决策：

查询: {query}

决策依据:
{analysis.reasoning}

各 Agent 置信度和权重:
{json.dumps(analysis.content.get('all_analyses', {}), indent=2, ensure_ascii=False)[:1000]}

综合决策:
{json.dumps(analysis.suggested_actions, ensure_ascii=False)[:500]}

请提供专业、易懂的解释。
        """\n        llm = get_llm(temperature=0.3)\n        response = llm.invoke([HumanMessage(content=prompt)])\n        return response.content\n    \n    def _synthesize_to_actions(self,\n                               synthesis: Dict[str, Any],\n                               portfolio_summary: dict,\n                               positions: list,\n                               sector_analysis: AgentAnalysis,\n                               score_analysis: AgentAnalysis,\n                               risk_analysis: AgentAnalysis) -> List[str]:\n        \"\"\"\n        从综合决策生成具体交易行动\n        \"\"\"\n        actions = []\n        \n        # 获取排名前 3 的基金\n        top_actions = synthesis.get(\"top_actions\", [])[:3]\n        \n        # 获取已持仓\n        existing_codes = {p[\"fund_code\"] for p in positions}\n        \n        # 获取风控建议\n        max_position_pct = risk_analysis.content.get(\"max_position_pct\", 60)\n        suggested_cash_pct = risk_analysis.content.get(\"suggested_cash_pct\", 20)\n        \n        # 生成买入行动\n        for code in top_actions:\n            if code not in existing_codes:\n                actions.append(f\"buy {code}\")\n        \n        # 生成卖出行动 - 对于评分低的持仓\n        scores = score_analysis.content.get(\"scores\", {})\n        for pos in positions:\n            code = pos[\"fund_code\"]\n            score = scores.get(code, 50)\n            if score < 40:  # 评分过低\n                actions.append(f\"sell {code}\")\n        \n        return actions\n    \n    def _calculate_final_confidence(self, synthesis: Dict[str, Any]) -> float:\n        \"\"\"\n        计算最终置信度\n        基于 Agent 权重的一致性和对话轮次\n        \"\"\"\n        agent_weights = synthesis.get(\"agent_weights\", {})\n        \n        if not agent_weights:\n            return 0.7\n        \n        weights = list(agent_weights.values())\n        # 权重越均匀，置信度越低（说明 Agent 意见不一致）\n        avg_weight = sum(weights) / len(weights)\n        consistency = 1 - (sum(abs(w - avg_weight) for w in weights) / len(weights) / avg_weight)\n        \n        # 对话轮次越多，置信度降低\n        dialogue_penalty = synthesis.get(\"dialogue_rounds\", 0) * 0.05\n        \n        base_confidence = 0.75\n        final_confidence = base_confidence * consistency - dialogue_penalty\n        \n        return max(0.5, min(0.95, final_confidence))\n    \n    def _identify_concerns(self, synthesis: Dict[str, Any], risk_analysis: AgentAnalysis) -> List[str]:\n        \"\"\"\n        识别主要风险和顾虑\n        \"\"\"\n        concerns = []\n        \n        # 风控预警\n        concerns.extend(risk_analysis.concerns)\n        \n        # 冲突未完全消解\n        if synthesis.get(\"conflicts_detected\", 0) > 0:\n            concerns.append(f\"存在 {synthesis['conflicts_detected']} 项未消解冲突\")\n        \n        # Agent 意见分歧大\n        agent_weights = synthesis.get(\"agent_weights\", {})\n        if agent_weights and max(agent_weights.values()) - min(agent_weights.values()) > 0.5:\n            concerns.append(\"各 Agent 意见差异较大，需谨慎\")\n        \n        return concerns\n    \n    def reset(self):\n        \"\"\"重置状态\"\"\"\n        super().reset()\n        self.meta_agent.reset()
