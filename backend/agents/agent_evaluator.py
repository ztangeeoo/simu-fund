"""
Agent 评估系统 - 持续改进 Agent 的置信度和权重
基于历史决策结果不断优化 Agent 的参数
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, Any, Optional
from .enhanced_base import AgentRole


@dataclass
class AgentPerformance:
    """Agent 性能指标"""
    agent_role: str
    decisions_made: int = 0
    correct_decisions: int = 0
    avg_confidence: float = 0.7
    accuracy_rate: float = 0.0
    last_evaluated: datetime = field(default_factory=datetime.now)
    feedback_history: list = field(default_factory=list)
    
    def update_accuracy(self):
        """更新准确度"""
        if self.decisions_made > 0:
            self.accuracy_rate = self.correct_decisions / self.decisions_made
    
    def adjust_confidence(self, feedback_score: float):
        """基于反馈调整置信度"""
        # feedback_score: -1.0 ~ 1.0
        self.avg_confidence = max(0.1, min(0.95, 
            self.avg_confidence + feedback_score * 0.05
        ))
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "agent_role": self.agent_role,
            "decisions_made": self.decisions_made,
            "correct_decisions": self.correct_decisions,
            "accuracy_rate": round(self.accuracy_rate, 3),
            "avg_confidence": round(self.avg_confidence, 3),
            "last_evaluated": self.last_evaluated.isoformat(),
        }


class AgentEvaluator:
    """Agent 评估器"""
    
    def __init__(self):
        self.performance_db: Dict[str, AgentPerformance] = {}
    
    def record_decision(self, agent_role: str, decision: Dict[str, Any], confidence: float):
        """记录 Agent 的决策"""
        if agent_role not in self.performance_db:
            self.performance_db[agent_role] = AgentPerformance(agent_role)
        
        perf = self.performance_db[agent_role]
        perf.decisions_made += 1
        perf.avg_confidence = (perf.avg_confidence + confidence) / 2
    
    def evaluate_retrospectively(self, agent_role: str, decision_id: int, actual_outcome: float):
        """
        事后评估决策质量
        
        Args:
            agent_role: Agent 角色
            decision_id: 决策 ID
            actual_outcome: 实际收益率 (%)
        """
        if agent_role not in self.performance_db:
            return
        
        perf = self.performance_db[agent_role]
        
        # 如果实际收益 > 5%（基准），记为正确决策
        expected_return = 5.0
        if actual_outcome > expected_return:
            perf.correct_decisions += 1
            feedback_score = min(1.0, (actual_outcome - expected_return) / 10)
        else:
            feedback_score = max(-1.0, (actual_outcome - expected_return) / 10)
        
        perf.update_accuracy()
        perf.adjust_confidence(feedback_score)
        perf.feedback_history.append({
            "decision_id": decision_id,
            "feedback_score": feedback_score,
            "actual_outcome": actual_outcome,
            "timestamp": datetime.now().isoformat()
        })
        perf.last_evaluated = datetime.now()
    
    def get_agent_weights(self) -> Dict[str, float]:
        """获取所有 Agent 的权重（用于投票）"""
        total_accuracy = sum(p.accuracy_rate for p in self.performance_db.values())
        
        if total_accuracy == 0:
            return {role: 1.0 for role in self.performance_db}
        
        return {
            role: perf.accuracy_rate / total_accuracy 
            for role, perf in self.performance_db.items()
        }
    
    def get_performance(self, agent_role: str) -> Optional[AgentPerformance]:
        """获取 Agent 性能"""
        return self.performance_db.get(agent_role)
    
    def get_all_performance(self) -> Dict[str, AgentPerformance]:
        """获取所有 Agent 性能"""
        return self.performance_db.copy()
    
    def reset(self):
        """重置评估"""
        self.performance_db.clear()
