"""
Meta-Agent 协调官 - 协调所有 Agent 的决策编排
检测 Agent 间冲突，触发对话和反馈，综合决策
"""
import json
from typing import List, Dict, Any, Optional
from datetime import datetime
from .enhanced_base import EnhancedAgent, AgentRole, AgentAnalysis, AgentConflict, AgentDialogue


class MetaAgent:
    """
    决策编排官：
    1. 获取所有 Agent 分析结果
    2. 检测 Agent 间冲突
    3. 触发对话和反馈
    4. 最终综合决策
    """
    
    def __init__(self, max_dialogue_rounds: int = 2):
        self.analyses: Dict[AgentRole, AgentAnalysis] = {}
        self.conflicts: List[AgentConflict] = []
        self.dialogues: List[AgentDialogue] = []
        self.dialogue_rounds = 0
        self.max_dialogue_rounds = max_dialogue_rounds
        self.agents: Dict[AgentRole, EnhancedAgent] = {}
    
    def register_agent(self, agent: EnhancedAgent):
        """注册 Agent"""
        self.agents[agent.role] = agent
    
    def collect_analyses(self, analyses: List[AgentAnalysis]):
        """收集所有 Agent 的分析"""
        for analysis in analyses:
            self.analyses[analysis.agent_role] = analysis
    
    def detect_conflicts(self) -> List[AgentConflict]:
        """检测 Agent 间的冲突"""
        conflicts = []
        
        # 冲突1：Sector Agent 看好 vs Risk Agent 预警
        sector = self.analyses.get(AgentRole.SECTOR)
        risk = self.analyses.get(AgentRole.RISK)
        
        if sector and risk and sector.suggested_actions and risk.concerns:
            conflicts.append(AgentConflict(
                conflict_type="optimism_vs_caution",
                agents=[AgentRole.SECTOR, AgentRole.RISK],
                severity="medium",
                description="行业轮动看好 vs 风控预警",
                evidence={
                    "sector_actions": sector.suggested_actions[:2],
                    "risk_concerns": risk.concerns[:2],
                }
            ))
        
        # 冲突2：Score Agent 评分低 vs Macro Agent 看好
        score = self.analyses.get(AgentRole.SCORE)
        macro = self.analyses.get(AgentRole.MACRO)
        
        if macro and score:
            macro_position = macro.content.get("suggested_position_pct", 50)
            score_avg = sum(v for v in score.content.get("scores", {}).values()) / max(1, len(score.content.get("scores", {})))
            
            if macro_position > 60 and score_avg < 50:
                conflicts.append(AgentConflict(
                    conflict_type="macro_vs_micro",
                    agents=[AgentRole.MACRO, AgentRole.SCORE],
                    severity="low",
                    description="宏观环境好 vs 微观基金评分不佳",
                    evidence={
                        "macro_position_pct": macro_position,
                        "score_avg": score_avg,
                    }
                ))
        
        self.conflicts = conflicts
        return conflicts
    
    def resolve_conflicts(self) -> List[AgentDialogue]:
        """通过 Agent 对话来消除冲突"""
        if not self.conflicts or self.dialogue_rounds >= self.max_dialogue_rounds:
            return self.dialogues
        
        self.dialogue_rounds += 1
        
        for conflict in self.conflicts:
            if conflict.resolved:
                continue
            
            agent_a_role = conflict.agents[0]
            agent_b_role = conflict.agents[1]
            
            agent_a = self.agents.get(agent_a_role)
            agent_b = self.agents.get(agent_b_role)
            
            if not agent_a or not agent_b:
                continue
            
            # 构建对话
            query = f"""
            {agent_b_role.value} 的分析显示: {conflict.description}
            
            您的分析是: {self.analyses[agent_a_role].reasoning}
            
            能否解释为什么会有这样的不同观点？
            """
            
            try:
                dialogue = agent_a.dialogue_with(agent_b, query, self.dialogue_rounds)
                self.dialogues.append(dialogue)
                
                # 根据对话调整置信度
                conflict.resolved = True
                conflict.resolution_strategy = "dialogue"
                
            except Exception as e:
                # 对话失败，标记但继续
                pass
        
        return self.dialogues
    
    def synthesize_decision(self) -> Dict[str, Any]:
        """
        综合所有 Agent 分析，生成最终决策
        """
        # 按置信度加权汇总所有建议
        weighted_suggestions = {}
        total_confidence = 0
        agent_weights = {}
        
        for role, analysis in self.analyses.items():
            weight = analysis.confidence
            agent_weights[role.value] = weight
            total_confidence += weight
            
            if analysis.suggested_actions:
                for action in analysis.suggested_actions:
                    if action not in weighted_suggestions:
                        weighted_suggestions[action] = 0
                    weighted_suggestions[action] += weight
        
        # 归一化权重
        if total_confidence > 0:
            agent_weights = {k: v / total_confidence for k, v in agent_weights.items()}
        
        # 排序建议
        top_actions = sorted(
            weighted_suggestions.items(),
            key=lambda x: x[1],
            reverse=True
        )[:5]
        
        synthesis = {
            "top_actions": [a[0] for a in top_actions],
            "action_scores": {a[0]: round(a[1], 3) for a in top_actions},
            "agent_weights": {k: round(v, 3) for k, v in agent_weights.items()},
            "conflicts_detected": len([c for c in self.conflicts if not c.resolved]),
            "conflicts_resolved": len([c for c in self.conflicts if c.resolved]),
            "dialogue_rounds": self.dialogue_rounds,
            "all_analyses": {k.value: v.to_dict() for k, v in self.analyses.items()},
            "dialogues": [d.to_dict() for d in self.dialogues],
            "reasoning": self._generate_reasoning(),
        }
        
        return synthesis
    
    def _generate_reasoning(self) -> str:
        """生成决策推理过程"""
        reasoning_parts = []
        
        # 按置信度排序
        sorted_analyses = sorted(
            self.analyses.items(),
            key=lambda x: x[1].confidence,
            reverse=True
        )
        
        for role, analysis in sorted_analyses:
            reasoning_parts.append(
                f"【{role.value}】(置信度 {analysis.confidence:.0%})\n"
                f"{analysis.reasoning}\n"
            )
        
        if self.conflicts:
            resolved_count = len([c for c in self.conflicts if c.resolved])
            reasoning_parts.append(
                f"\n【冲突消解】\n"
                f"共检测 {len(self.conflicts)} 项冲突，已消解 {resolved_count} 项，"
                f"通过 {self.dialogue_rounds} 轮对话"
            )
        
        return "\n".join(reasoning_parts)
    
    def reset(self):
        """重置状态"""
        self.analyses.clear()
        self.conflicts.clear()
        self.dialogues.clear()
        self.dialogue_rounds = 0
