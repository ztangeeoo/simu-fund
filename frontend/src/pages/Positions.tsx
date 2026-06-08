import React, { useEffect, useState } from 'react'
import ReactEChartsCore from 'echarts-for-react'
import { getPositions, getTrades, Position, Trade, getFunds, updatePool } from '../api'

export default function Positions() {
  const [positions, setPositions] = useState<Position[]>([])
  const [trades, setTrades] = useState<Trade[]>([])
  const [cash, setCash] = useState(0)
  const [funds, setFunds] = useState<any[]>([])
  const [editingPool, setEditingPool] = useState(false)
  const [poolText, setPoolText] = useState('')

  useEffect(() => {
    load()
  }, [])

  const load = async () => {
    const [p, t, f] = await Promise.all([getPositions(), getTrades(50), getFunds()])
    setPositions(p.positions)
    setTrades(t.trades)
    setCash(p.cash)
    setFunds(f.available || [])
    setPoolText((f.pool || []).map((x: any) => x.code).join(','))
  }

  const handleSavePool = async () => {
    const codes = poolText.split(',').map(s => s.trim()).filter(Boolean)
    await updatePool(codes)
    setEditingPool(false)
    load()
  }

  // Position pie chart
  const pieOption = positions.length > 0 ? {
    tooltip: { trigger: 'item' as const, formatter: '{b}: {c}元 ({d}%)' },
    series: [{
      type: 'pie',
      radius: ['45%', '70%'],
      center: ['50%', '50%'],
      data: positions.map(p => ({
        name: p.fund_name,
        value: p.total_invested,
        itemStyle: { color: p.pnl >= 0 ? '#22c55e' : '#ef4444' },
      })),
      label: { color: '#ccc', fontSize: 12 },
      emphasis: { label: { fontSize: 14, fontWeight: 'bold' } },
    }],
  } : null

  return (
    <div className="page">
      {/* Fund Pool Editor */}
      <div className="card">
        <div className="card-header">
          候选基金池
          <button className="btn-sm" onClick={() => setEditingPool(!editingPool)}>
            {editingPool ? '取消' : '编辑'}
          </button>
        </div>
        {editingPool ? (
          <div className="pool-edit">
            <input type="text" value={poolText} onChange={e => setPoolText(e.target.value)} placeholder="基金代码,逗号分隔" />
            <button className="btn-primary btn-sm" onClick={handleSavePool}>保存</button>
          </div>
        ) : (
          <div className="pool-list">
            {(funds.filter(f => f.in_pool) || []).map((f: any) => (
              <span key={f.code} className="pool-tag">{f.name} ({f.code})</span>
            ))}
          </div>
        )}
      </div>

      {/* Holdings */}
      <div className="card">
        <div className="card-header">
          当前持仓
          <span className="badge">现金 ¥{cash.toLocaleString()}</span>
        </div>
        {positions.length === 0 ? (
          <div className="empty-state">暂无持仓，点击仪表盘"触发智能决策"开始交易</div>
        ) : (
          <>
            {pieOption && (
              <div style={{ height: 240 }}>
                <ReactEChartsCore option={pieOption} style={{ height: 240 }} />
              </div>
            )}
            <table className="table">
              <thead>
                <tr>
                  <th>基金</th>
                  <th>份额</th>
                  <th>成本价</th>
                  <th>投入</th>
                  <th>现值</th>
                  <th>盈亏</th>
                  <th>持有</th>
                </tr>
              </thead>
              <tbody>
                {positions.map(p => (
                  <tr key={p.fund_code}>
                    <td><span className="fund-name">{p.fund_name}</span><span className="fund-code">{p.fund_code}</span></td>
                    <td>{p.shares.toFixed(2)}</td>
                    <td>¥{p.avg_cost.toFixed(4)}</td>
                    <td>¥{p.total_invested.toLocaleString()}</td>
                    <td>¥{p.current_value.toLocaleString()}</td>
                    <td className={p.pnl >= 0 ? 'up' : 'down'}>{p.pnl >= 0 ? '+' : ''}¥{p.pnl.toFixed(2)} ({p.pnl_pct >= 0 ? '+' : ''}{p.pnl_pct.toFixed(2)}%)</td>
                    <td>{p.days_held}天</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </div>

      {/* Trade History */}
      <div className="card">
        <div className="card-header">交易记录</div>
        {trades.length === 0 ? (
          <div className="empty-state">暂无交易记录</div>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>时间</th>
                <th>基金</th>
                <th>方向</th>
                <th>金额</th>
                <th>份额</th>
                <th>净值</th>
                <th>理由</th>
              </tr>
            </thead>
            <tbody>
              {trades.map(t => (
                <tr key={t.id}>
                  <td className="time">{t.created_at.slice(5, 16)}</td>
                  <td><span className="fund-code">{t.fund_code}</span></td>
                  <td><span className={`tag ${t.action}`}>{t.action === 'buy' ? '买入' : '卖出'}</span></td>
                  <td>¥{t.amount.toLocaleString()}</td>
                  <td>{t.shares.toFixed(2)}</td>
                  <td>¥{t.price.toFixed(4)}</td>
                  <td className="reason">{t.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}
