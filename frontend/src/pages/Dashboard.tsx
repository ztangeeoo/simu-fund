import React, { useEffect, useState } from 'react'
import ReactEChartsCore from 'echarts-for-react'
import { getEquity, getStatus, runAnalysis, Status, EquityRecord } from '../api'

interface Props {
  status: Status
  onRefresh: () => void
}

export default function Dashboard({ status, onRefresh }: Props) {
  const [equity, setEquity] = useState<EquityRecord[]>([])
  const [analyzing, setAnalyzing] = useState(false)
  const [result, setResult] = useState<any>(null)

  useEffect(() => {
    getEquity().then(r => setEquity(r.records || [])).catch(() => {})
  }, [status])

  const handleAnalyze = async () => {
    setAnalyzing(true)
    setResult(null)
    try {
      const r = await runAnalysis()
      setResult(r)
      onRefresh()
    } catch (e: any) {
      setResult({ error: e.message })
    } finally {
      setAnalyzing(false)
    }
  }

  const equityOption = {
    tooltip: { trigger: 'axis' as const },
    grid: { left: 60, right: 20, top: 40, bottom: 40 },
    xAxis: { type: 'category' as const, data: equity.map(r => r.date.slice(5)), axisLabel: { color: '#888' } },
    yAxis: {
      type: 'value' as const,
      axisLabel: { color: '#888', formatter: (v: number) => (v / 10000).toFixed(1) + '万' },
      splitLine: { lineStyle: { color: '#1e1e1e' } },
    },
    series: [
      {
        name: '总资产',
        type: 'line',
        data: equity.map(r => r.total_assets),
        smooth: true,
        lineStyle: { color: '#3b82f6', width: 2 },
        areaStyle: { color: { type: 'linear', x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: 'rgba(59,130,246,0.3)' }, { offset: 1, color: 'rgba(59,130,246,0)' }] } },
        symbol: 'none',
      },
      {
        name: '基准（初始）',
        type: 'line',
        data: equity.map(() => status?.initial_capital || 50000),
        lineStyle: { color: '#555', width: 1, type: 'dashed' },
        symbol: 'none',
      },
    ],
  }

  const pnlColor = (status?.total_pnl || 0) >= 0 ? '#22c55e' : '#ef4444'

  return (
    <div className="page">
      {/* Summary Cards */}
      <div className="summary-cards">
        <div className="card">
          <div className="card-label">初始资金</div>
          <div className="card-value">¥{(status?.initial_capital || 0).toLocaleString()}</div>
        </div>
        <div className="card">
          <div className="card-label">总资产</div>
          <div className="card-value">¥{(status?.total_assets || 0).toLocaleString()}</div>
        </div>
        <div className="card">
          <div className="card-label">持仓市值</div>
          <div className="card-value">¥{(status?.position_value || 0).toLocaleString()}</div>
        </div>
        <div className="card">
          <div className="card-label">现金余额</div>
          <div className="card-value">¥{(status?.cash || 0).toLocaleString()}</div>
        </div>
        <div className="card">
          <div className="card-label">总盈亏</div>
          <div className="card-value" style={{ color: pnlColor }}>
            {status?.total_pnl >= 0 ? '+' : ''}¥{(status?.total_pnl || 0).toLocaleString()}
          </div>
        </div>
        <div className="card">
          <div className="card-label">收益率</div>
          <div className="card-value" style={{ color: pnlColor }}>
            {status?.return_rate >= 0 ? '+' : ''}{(status?.return_rate || 0).toFixed(2)}%
          </div>
        </div>
      </div>

      {/* Actions */}
      <div className="action-bar">
        <button className="btn-primary" onClick={handleAnalyze} disabled={analyzing}>
          {analyzing ? '智能决策中...' : '▶ 触发智能决策'}
        </button>
        {result?.executed && (
          <span className="action-result">
            执行了 {result.executed.length} 笔交易 | 总资产 ¥{result.portfolio_after.total_assets.toLocaleString()}
          </span>
        )}
      </div>

      {/* Equity Curve */}
      <div className="card chart-card">
        <div className="card-header">资产曲线</div>
        {equity.length > 0 ? (
          <ReactEChartsCore option={equityOption} style={{ height: 320 }} />
        ) : (
          <div className="empty-chart">暂无数据，点击"触发智能决策"开始</div>
        )}
      </div>

      {/* Latest Analysis Result */}
      {result && !result.error && (
        <div className="card">
          <div className="card-header">最新决策结果</div>
          <div className="trade-list">
            {result.executed?.map((e: any, i: number) => (
              <div key={i} className={`trade-item ${e.action}`}>
                <span className="trade-action">{e.action === 'buy' ? '买入' : '卖出'}</span>
                <span className="trade-fund">{e.fund_code}</span>
                <span className="trade-amount">¥{e.amount.toLocaleString()}</span>
                <span className="trade-reason">{e.reason}</span>
              </div>
            ))}
          </div>
          {result.reports && (
            <details className="report-detail">
              <summary>查看完整决策报告</summary>
              <pre className="report-pre">{JSON.stringify(result.reports, null, 2)}</pre>
            </details>
          )}
        </div>
      )}

      {result?.error && (
        <div className="card error-card">
          <div className="card-header">决策失败</div>
          <p>{result.error}</p>
        </div>
      )}
    </div>
  )
}
