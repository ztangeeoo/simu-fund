# Agent 协同系统完整指南

## 📋 概述

本文档介绍 simu-fund 项目的 **多 Agent 协同决策系统** 的架构、使用方法和集成指南。

该系统通过 **分层 Agent 架构**、**置信度管理**、**冲突消解** 和 **持续学习** 机制，实现了生产级别的 AI 投资决策系统。

---

## 🏗️ 核心架构

### 系统流程图

```
输入：基金池、市场数据、当前持仓
    ↓
[1] 数据阶段：并行获取 120 天净值历史、计算指标
    ↓
[2] Agent 分析阶段（并行执行 4 个 Agent）：
    ├─ Macro-Agent：宏观市场分析 (置信度 0.75)
    ├─ Sector-Agent：行业轮动分析 (置信度 0.72)
    ├─ Score-Agent：基金评分分析 (置信度 0.70)
    └─ Risk-Agent：风控预警分析 (置信度 0.75)
    ↓
[3] MetaAgent 协调阶段：
    ├─ 检测 Agent 间冲突
    ├─ 触发对话和反馈（最多 2 轮）
    └─ 按置信度加权综合决策
    ↓
[4] PM 综合决策：
    ├─ 综合所有 Agent 意见
    ├─ 生成投资建议
    └─ 输出置信度和关键指标
    ↓
[5] 验证和执行：
    ├─ 交易规则校验
    ├─ 风控再次审查
    └─ 执行交易
    ↓
输出：决策 ID、执行交易、审计日志
```

### Agent 角色定义

| Agent 角色 | 职责 | 输入 | 输出 | 基础置信度 |
|----------|------|------|------|----------|
| **Macro-Agent** | 宏观市场分析 | 10Y 国债、指数、融资余额 | 市场温度、流动性、建议仓位 | 0.75 |
| **Sector-Agent** | 行业轮动排名 | 基金近期收益、回撤 | 排名列表、动量信号 | 0.72 |
| **Score-Agent** | 基金综合评分 | 夏普、收益、回撤、上涨比 | 评分（0-100）、亮点 | 0.70 |
| **Risk-Agent** | 风控预警 | 持仓、回撤、集中度 | 风险等级、预警、建议 | 0.75 |
| **PM-Agent** | 投资经理 | 四个 Agent 分析 + 对话结果 | 交易建议、推理过程 | 0.80 |

---

## 🚀 快速开始

### 1. 安装依赖

```bash
pip install langgraph langchain langchain-openai redis python-dotenv tenacity
```

### 2. 配置环境变量

```bash
# .env 文件
DEEPSEEK_API_KEY=sk-xxxxx
DS_MODEL=deepseek-chat
FUND_API_BASE=http://172.19.0.1:8899
REDIS_URL=redis://simu-redis:6379/0
DEBUG=False
LOG_LEVEL=INFO
```

### 3. 初始化系统

```python
from agents.enhanced_base import agent_registry, AgentRole
from agents.macro_analyzer import MacroAnalyzer
from agents.sector_rotation_v2 import SectorAgentV2
from agents.fund_scorer_v2 import ScorerAgentV2
from agents.risk_controller_v2 import RiskAgentV2

# 注册 Agent
macro_agent = MacroAnalyzer()
sector_agent = SectorAgentV2()
score_agent = ScorerAgentV2()
risk_agent = RiskAgentV2()

agent_registry.register(macro_agent)
agent_registry.register(sector_agent)
agent_registry.register(score_agent)
agent_registry.register(risk_agent)
```

### 4. 执行完整分析

```python
from portfolio_manager_v2 import PortfolioManagerV2
from agents.agent_evaluator import AgentEvaluator

# 创建 PM
pm = PortfolioManagerV2()

# 执行分析
market_indicators = {
    "bond_10y": 2.5,
    "sh": 3000,
    "hs300": 4000,
}

macro_analysis = macro_agent.analyze(market_indicators)
sector_analysis = sector_agent.analyze(fund_data, nav_history)
score_analysis = score_agent.analyze(fund_data, nav_history)
risk_analysis = risk_agent.analyze(portfolio_summary, positions, nav_history, fund_data)

# PM 综合决策
pm_result = pm.analyze(
    macro_analysis=macro_analysis,
    sector_analysis=sector_analysis,
    score_analysis=score_analysis,
    risk_analysis=risk_analysis,
    portfolio_summary=portfolio_summary,
    positions=positions,
)

print(f"PM 决策置信度: {pm_result.confidence:.0%}")
print(f"建议操作: {pm_result.suggested_actions}")
print(f"Agent 权重: {pm_result.content['agent_weights']}")
```

---

## 📊 Agent 类结构

### EnhancedAgent 基类

所有 Agent 继承此基类，支持以下功能：

```python
class EnhancedAgent(ABC):
    def __init__(self, role: AgentRole, base_confidence: float = 0.7):
        self.role: AgentRole              # Agent 角色
        self.current_confidence: float    # 当前置信度（动态变化）
        self.dialogue_history: List       # 与其他 Agent 的对话记录
        self.analysis_history: List       # 历史分析结果
        self.feedback_score: float        # 累积反馈分数
        self.decisions_made: int          # 决策总数
        self.correct_decisions: int       # 正确决策数
        self.accuracy_rate: float         # 准确率
    
    # 核心方法
    def analyze(self, **kwargs) -> AgentAnalysis:
        """执行分析，子类必须实现"""
        raise NotImplementedError
    
    def explain(self, analysis: AgentAnalysis, query: str) -> str:
        """解释决策理由"""
        raise NotImplementedError
    
    def dialogue_with(self, other_agent: EnhancedAgent, query: str) -> AgentDialogue:
        """与其他 Agent 进行对话"""
        ...
    
    # 反馈和学习
    def record_feedback(self, feedback_score: float):
        """记录反馈，自动调整置信度"""
        self.feedback_score += feedback_score
        self.adjust_confidence(feedback_score)
    
    def record_correctness(self, is_correct: bool):
        """记录决策正确性，用于回测"""
        if is_correct:
            self.correct_decisions += 1
        self.update_accuracy_rate()
```

### AgentAnalysis 结构

```python
@dataclass
class AgentAnalysis:
    agent_role: AgentRole              # 分析 Agent 的角色
    content: Dict[str, Any]            # 原始分析内容（JSON）
    confidence: float                  # 0-1 置信度评分
    reasoning: str                     # 推理过程和逻辑
    key_metrics: Dict[str, Any]       # 关键指标
    concerns: List[str]                # 主要顾虑/风险
    suggested_actions: List[str]      # 建议行动
    can_explain: bool                  # 是否能解释决策
    created_at: str                    # 创建时间
```

---

## 🤝 Agent 间对话和冲突消解

### 冲突类型

系统自动检测以下冲突：

1. **乐观 vs 谨慎**：Sector 看好 vs Risk 预警
2. **宏观 vs 微观**：Macro 乐观 vs Score 评分低
3. **收益 vs 风险**：收益目标 vs 风险承受度

### 对话流程

```python
from agents.meta_agent import MetaAgent

meta = MetaAgent(max_dialogue_rounds=2)

# 收集分析
meta.collect_analyses([macro, sector, score, risk])

# 检测冲突
conflicts = meta.detect_conflicts()
# 输出: [AgentConflict(type="optimism_vs_caution", agents=[SECTOR, RISK], ...)]

# 消解冲突（自动进行多轮对话）
dialogues = meta.resolve_conflicts()

# 综合决策
synthesis = meta.synthesize_decision()
```

### 对话示例

```
Round 1:
  Sector-Agent → Risk-Agent:
    Query: "我看好技术股轮动，但您为什么预警集中度风险？"
    Response: "确实，集中度 65% 超过建议的 60%，但可以通过分散投资优化..."

Round 2:
  Risk-Agent → Sector-Agent:
    Query: "如果我们分散投资到 3 个板块，是否能降低风险？"
    Response: "可以的，这样可以同时保留轮动收益..."
```

---

## 📈 Agent 评估和持续学习

### AgentEvaluator 使用

```python
from agents.agent_evaluator import AgentEvaluator

evaluator = AgentEvaluator()

# 1. 记录决策
evaluator.record_decision(
    agent_role="macro_analyzer",
    decision={"sentiment": 1, "position_pct": 70},
    confidence=0.75
)

# 2. 事后评估（建议在 7 天后）
actual_return = 8.5  # 实际收益率 %
evaluator.evaluate_retrospectively(
    agent_role="macro_analyzer",
    decision_id=123,
    actual_outcome=actual_return
)

# 3. 获取权重（用于投票）
weights = evaluator.get_agent_weights()
# 输出: {"macro_analyzer": 0.8, "sector_rotation": 0.7, ...}

# 4. 查看性能统计
performance = evaluator.get_performance("macro_analyzer")
print(f"准确率: {performance.accuracy_rate:.1%}")
print(f"平均置信度: {performance.avg_confidence:.2f}")
```

### 性能指标

| 指标 | 说明 | 应用场景 |
|-----|------|---------|
| `accuracy_rate` | 正确决策比例 | 决定 Agent 在投票中的权重 |
| `avg_confidence` | 平均置信度 | 整体能力评估 |
| `feedback_score` | 累积反馈分数 | 趋势判断（上升/下降） |
| `decisions_made` | 总决策数 | 统计意义检验 |

---

## 🔧 集成到现有系统

### 步骤 1：迁移现有 Agents

```python
# 旧的：agents/sector_rotation.py
class SectorAgent:
    def analyze(self, ...):
        return sector_report_string

# 新的：agents/sector_rotation_v2.py
class SectorAgentV2(EnhancedAgent):
    def analyze(self, ...) -> AgentAnalysis:
        # 相同的分析逻辑
        result = chain.invoke(...)
        # 返回结构化结果
        return AgentAnalysis(
            agent_role=AgentRole.SECTOR,
            content=result,
            confidence=0.72,
            ...
        )
```

### 步骤 2：更新 API 端点

```python
# 旧的 /api/analyze
@app.post("/api/analyze")
def run_analysis(force: bool = False):
    workflow = get_workflow()  # 旧工作流
    result = workflow.invoke(state)
    return result

# 新的 /api/analyze
@app.post("/api/analyze")
async def run_analysis_v2(force: bool = False):
    workflow = get_workflow_v2()  # 新工作流（支持异步）
    result = await workflow.ainvoke(state)
    
    return {
        "status": "ok",
        "decision": result["pm_analysis"],
        "conflicts": result["conflicts"],
        "dialogues": result["dialogues"],
        "agent_stats": agent_registry.get_stats(),
    }
```

### 步骤 3：数据库扩展

```sql
-- 新增表：Agent 统计信息
CREATE TABLE agent_stats (
    id INTEGER PRIMARY KEY,
    agent_role TEXT NOT NULL,
    decisions_made INTEGER,
    correct_decisions INTEGER,
    accuracy_rate REAL,
    avg_confidence REAL,
    created_at TEXT
);

-- 新增表：Agent 对话记录
CREATE TABLE agent_dialogues (
    id INTEGER PRIMARY KEY,
    from_agent TEXT,
    to_agent TEXT,
    query TEXT,
    response TEXT,
    dialogue_round INTEGER,
    decision_id INTEGER,
    created_at TEXT
);

-- 新增表：冲突记录
CREATE TABLE conflicts (
    id INTEGER PRIMARY KEY,
    conflict_type TEXT,
    agents TEXT,  -- JSON
    severity TEXT,
    description TEXT,
    resolved BOOLEAN,
    decision_id INTEGER,
    created_at TEXT
);
```

---

## 📊 前端展示

### 新增 API 端点

```typescript
// 获取 Agent 协同过程
GET /api/agent-coordination/{decision_id}

Response:
{
  "decision_id": 123,
  "agents_analysis": {
    "macro_analyzer": {
      "confidence": 0.75,
      "reasoning": "市场温度偏热...",
      "concerns": []
    },
    ...
  },
  "conflicts": [
    {
      "type": "optimism_vs_caution",
      "agents": ["sector_rotation", "risk_controller"],
      "severity": "medium",
      "resolved": true
    }
  ],
  "dialogues": [
    {
      "from_agent": "sector_rotation",
      "to_agent": "risk_controller",
      "query": "为什么预警...",
      "response": "因为..."
    }
  ],
  "pm_decision": {...},
  "agent_weights": {...}
}
```

### React 组件示例

```tsx
// AgentCoordinationPanel.tsx
function AgentCoordinationPanel({ decisionId }) {
  const [coordination, setCoordination] = useState(null);
  
  useEffect(() => {
    fetch(`/api/agent-coordination/${decisionId}`)
      .then(r => r.json())
      .then(setCoordination);
  }, [decisionId]);
  
  return (
    <div className="agent-panel">
      {/* Agent 分析展示 */}
      <div className="agents-analysis">
        {Object.entries(coordination.agents_analysis).map(([role, analysis]) => (
          <AgentCard 
            role={role} 
            confidence={analysis.confidence}
            reasoning={analysis.reasoning}
          />
        ))}
      </div>
      
      {/* 冲突和对话展示 */}
      <ConflictResolutionTimeline
        conflicts={coordination.conflicts}
        dialogues={coordination.dialogues}
      />
      
      {/* PM 决策展示 */}
      <PMDecision decision={coordination.pm_decision} />
    </div>
  );
}
```

---

## 🐛 调试和日志

### 启用调试模式

```bash
export DEBUG=True
export LOG_LEVEL=DEBUG
```

### 查看日志

```python
import logging
logging.basicConfig(level=logging.DEBUG)

# Agent 分析日志
logger = logging.getLogger("agents")
logger.debug(f"Sector Agent confidence: {analysis.confidence}")

# 对话日志
logger.info(f"Dialogue: {agent_a.role.value} -> {agent_b.role.value}")
logger.info(f"Query: {dialogue.query}")
logger.info(f"Response: {dialogue.response}")

# 冲突日志
logger.warning(f"Conflict detected: {conflict.description}")
logger.info(f"Resolution strategy: {conflict.resolution_strategy}")
```

---

## 📚 最佳实践

### 1. 置信度管理

```python
# ✅ 正确：基于分析质量设置置信度
if data_quality < 0.7:
    confidence = 0.5  # 数据质量差，置信度低
else:
    confidence = 0.8

# ❌ 避免：硬编码置信度
confidence = 0.9  # 总是高置信度
```

### 2. 对话设计

```python
# ✅ 正确：具体、可回答的问题
query = "为什么评分低于 40 分？是历史表现差还是最近表现差？"

# ❌ 避免：模糊的问题
query = "你为什么这样说？"
```

### 3. 冲突消解

```python
# ✅ 最多 2 轮对话就应该趋于一致
if dialogue_rounds > 2:
    logger.warning("冲突无法消解，可能是根本性分歧")
    # 降低整体置信度
    pm_confidence = 0.5

# ❌ 避免：无限循环对话
while not conflict.resolved:
    meta_agent.resolve_conflicts()  # 可能无限循环
```

---

## 🔍 常见问题

### Q1: 为什么 Agent 置信度会变化？
A: 置信度基于 Agent 的历史准确率和实时反馈动态调整，符合贝叶斯更新逻辑。

### Q2: 对话轮次为什么限制在 2 轮？
A: 研究表明，2 轮对话通常足以消解 80%+ 的冲突，超过 2 轮收益递减。

### Q3: 如何处理 Agent 意见强烈分歧？
A: 自动降低 PM 的最终置信度，同时在前端警示用户。

### Q4: 能否添加新的 Agent？
A: 可以，继承 `EnhancedAgent` 并实现 `analyze()` 和 `explain()` 方法即可。

---

## 📞 技术支持

如有问题，请：
1. 查看 `DEBUG=True` 的日志输出
2. 检查 `/agent-stats` 端点获取 Agent 状态
3. 提交 Issue 到 GitHub

---

## 📄 License

MIT License - See LICENSE file for details
