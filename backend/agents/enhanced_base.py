"""
增强的 Agent 基类 - 支持置信度、对话和反馈机制
支持 Agent 间的对话、冲突消解和动态权重调整
"""
from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional, Callable
from enum import Enum
from datetime import datetime
import json
from abc import ABC, abstractmethod


class AgentRole(Enum):
    """Agent 角色定义"""
    MACRO = "macro_analyzer"           # 宏观分析师
    SECTOR = "sector_rotation"         # 行业轮动分析师
    SCORE = "fund_scorer"              # 基金评分分析师
    RISK = "risk_controller"           # 风控专家
    PM = "portfolio_manager"           # 投资组合经理
    VALIDATOR = "validator"            # 风控审查官


@dataclass
class AgentAnalysis:
    """
    Agent 分析结果结构
    包含分析内容、置信度、推理过程等完整信息
    """
    agent_role: AgentRole
    content: Dict[str, Any]                    # 原始分析内容（通常是 JSON）
    confidence: float                          # 0-1，置信度评分
    reasoning: str                             # 推理过程和逻辑
    key_metrics: Dict[str, Any]               # 关键指标
    concerns: List[str] = field(default_factory=list)           # 主要顾虑/风险
    suggested_actions: List[str] = field(default_factory=list)  # 建议行动
    can_explain: bool = True                  # 是否能解释决策
    metadata: Dict[str, Any] = field(default_factory=dict)      # 附加元数据
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "role": self.agent_role.value,
            "content": self.content,
            "confidence": round(self.confidence, 3),
            "reasoning": self.reasoning,
            "key_metrics": self.key_metrics,
            "concerns": self.concerns,
            "suggested_actions": self.suggested_actions,
            "can_explain": self.can_explain,
            "created_at": self.created_at,
        }


@dataclass
class AgentDialogue:
    """Agent 间的对话记录"""
    from_agent: AgentRole
    to_agent: AgentRole
    query: str                    # 问题
    response: str                # 回答
    dialogue_round: int           # 对话轮次
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "from_agent": self.from_agent.value,
            "to_agent": self.to_agent.value,
            "query": self.query,
            "response": self.response,
            "dialogue_round": self.dialogue_round,
            "timestamp": self.timestamp,
        }


@dataclass
class AgentConflict:
    """Agent 间的冲突检测"""
    conflict_type: str               # 冲突类型标识
    agents: List[AgentRole]         # 参与冲突的 Agent
    severity: str                    # 严重程度: low / medium / high
    description: str                # 冲突描述
    evidence: Dict[str, Any]        # 证据/数据
    resolution_strategy: Optional[str] = None  # 解决策略
    resolved: bool = False          # 是否已消解
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "conflict_type": self.conflict_type,
            "agents": [a.value for a in self.agents],
            "severity": self.severity,
            "description": self.description,
            "evidence": self.evidence,
            "resolution_strategy": self.resolution_strategy,
            "resolved": self.resolved,
        }


class EnhancedAgent(ABC):
    """
    增强的 Agent 基类
    
    支持功能：
    - 结构化分析输出（AgentAnalysis）
    - 置信度管理
    - Agent 间对话
    - 决策解释
    - 动态权重调整
    """
    
    def __init__(self, role: AgentRole, base_confidence: float = 0.7):
        self.role = role
        self.base_confidence = base_confidence
        self.current_confidence = base_confidence
        self.dialogue_history: List[AgentDialogue] = []
        self.analysis_history: List[AgentAnalysis] = []
        self.feedback_score = 0.0  # 累积反馈分数
        self.decisions_made = 0
        self.correct_decisions = 0
        self.accuracy_rate = 0.0
    
    @abstractmethod
    def analyze(self, **kwargs) -> AgentAnalysis:
        """
        执行分析，返回结构化结果
        各子类必须实现
        """
        raise NotImplementedError
    
    def explain(self, analysis: AgentAnalysis, query: str) -> str:
        """
        解释分析决策
        
        Args:
            analysis: 分析结果
            query: 用户查询或其他 Agent 的问题
        
        Returns:
            解释文本
        """
        raise NotImplementedError(f"{self.role.value} 暂未支持解释功能")
    
    def dialogue_with(self, other_agent: 'EnhancedAgent', query: str, dialogue_round: int = 1) -> AgentDialogue:
        """
        与其他 Agent 进行对话
        
        Args:
            other_agent: 对话对象
            query: 问题
            dialogue_round: 对话轮次
        
        Returns:
            对话记录
        """
        response = other_agent.explain(
            analysis=other_agent.analysis_history[-1] if other_agent.analysis_history else None,
            query=query
        )
        
        dialogue = AgentDialogue(
            from_agent=self.role,
            to_agent=other_agent.role,
            query=query,
            response=response,
            dialogue_round=dialogue_round,
        )
        
        self.dialogue_history.append(dialogue)
        other_agent.dialogue_history.append(dialogue)
        
        return dialogue
    
    def adjust_confidence(self, factor: float):
        """
        调整置信度
        
        Args:
            factor: 调整因子（-1.0 到 1.0）
        """
        adjustment = factor * 0.1  # 每次调整最多 10%
        self.current_confidence = max(0.1, min(0.95, self.current_confidence + adjustment))
    
    def record_feedback(self, feedback_score: float):
        """
        记录反馈分数
        
        Args:
            feedback_score: 反馈分数 (-1.0 到 1.0)
        """
        self.feedback_score += feedback_score
        self.adjust_confidence(feedback_score)
    
    def record_decision(self, analysis: AgentAnalysis):
        """记录决策"""
        self.decisions_made += 1
        self.analysis_history.append(analysis)
    
    def record_correctness(self, is_correct: bool):
        """记录决策正确性"""
        if is_correct:
            self.correct_decisions += 1
            self.record_feedback(0.8)
        else:
            self.record_feedback(-0.5)
        
        if self.decisions_made > 0:
            self.accuracy_rate = self.correct_decisions / self.decisions_made
    
    def get_stats(self) -> Dict[str, Any]:
        """获取 Agent 统计信息"""
        return {
            "role": self.role.value,
            "current_confidence": round(self.current_confidence, 3),
            "decisions_made": self.decisions_made,
            "correct_decisions": self.correct_decisions,
            "accuracy_rate": round(self.accuracy_rate, 3),
            "feedback_score": round(self.feedback_score, 3),
            "dialogue_count": len(self.dialogue_history),
            "analysis_history_count": len(self.analysis_history),
        }
    
    def reset(self):
        """重置 Agent 状态"""
        self.current_confidence = self.base_confidence
        self.dialogue_history = []
        self.analysis_history = []
        self.feedback_score = 0.0
        self.decisions_made = 0
        self.correct_decisions = 0
        self.accuracy_rate = 0.0


class AgentRegistry:
    """
    Agent 注册表
    管理所有 Agent 的生命周期和通信
    """
    
    def __init__(self):
        self.agents: Dict[AgentRole, EnhancedAgent] = {}
    
    def register(self, agent: EnhancedAgent):
        """注册 Agent"""
        self.agents[agent.role] = agent
    
    def get_agent(self, role: AgentRole) -> Optional[EnhancedAgent]:
        """获取 Agent"""
        return self.agents.get(role)
    
    def get_all_agents(self) -> Dict[AgentRole, EnhancedAgent]:
        """获取所有 Agent"""
        return self.agents.copy()
    
    def get_stats(self) -> Dict[str, Any]:
        """获取所有 Agent 的统计信息"""
        return {
            agent.role.value: agent.get_stats() 
            for agent in self.agents.values()
        }


# 全局 Agent 注册表
agent_registry = AgentRegistry()
