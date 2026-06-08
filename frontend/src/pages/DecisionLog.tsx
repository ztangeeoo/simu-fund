import React, { useEffect, useState } from 'react'
import { getDecisions, Decision } from '../api'

export default function DecisionLog() {
  const [decisions, setDecisions] = useState<Decision[]>([])

  useEffect(() => {
    getDecisions(50).then(r => setDecisions(r.decisions || [])).catch(() => {})
  }, [])

  return (
    <div className="page">
      <div className="card">
        <div className="card-header">智能决策日志</div>
        {decisions.length === 0 ? (
          <div className="empty-state">暂无决策记录，点击仪表盘"触发智能决策"开始</div>
        ) : (
          decisions.map(d => (
            <div key={d.id} className="decision-card">
              <div className="decision-header">
                <span className="decision-id">#{d.id}</span>
                <span className="decision-time">{d.created_at.slice(0, 19)}</span>
                <span className={`badge ${d.status}`}>{d.status === 'executed' ? '已执行' : d.status}</span>
              </div>

              {/* Executed Actions */}
              <div className="decision-actions">
                {(d.final_actions || []).map((a: any, i: number) => (
                  <span key={i} className={`trade-tag ${a.action}`}>
                    {a.action === 'buy' ? '买入' : a.action === 'sell' ? '卖出' : '持有'} {a.fund_code}
                    {a.amount ? ` ¥${a.amount.toLocaleString()}` : ''}
                  </span>
                ))}
              </div>

              {/* Reasoning */}
              <div className="pm-reasoning">{d.pm_reasoning}</div>

              {/* Agent Reports (collapsible) */}
              <details className="agent-reports">
                <summary>查看3个Agent分析报告</summary>
                <div className="report-section">
                  <div className="report-label">📊 行业轮动 Agent</div>
                  <pre className="report-pre">{formatJson(d.sector_report)}</pre>
                </div>
                <div className="report-section">
                  <div className="report-label">⭐ 基金评分 Agent</div>
                  <pre className="report-pre">{formatJson(d.score_report)}</pre>
                </div>
                <div className="report-section">
                  <div className="report-label">⚠️ 风控预警 Agent</div>
                  <pre className="report-pre">{formatJson(d.risk_report)}</pre>
                </div>
              </details>
            </div>
          ))
        )}
      </div>
    </div>
  )
}

function formatJson(s: string): string {
  try {
    return JSON.stringify(JSON.parse(s), null, 2)
  } catch {
    // If it contains markdown code block markers, clean them
    let clean = s.replace(/```json\n?/g, '').replace(/```\n?/g, '').trim()
    try {
      return JSON.stringify(JSON.parse(clean), null, 2)
    } catch {
      return s
    }
  }
}
