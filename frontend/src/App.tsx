import React, { useState, useEffect } from 'react'
import Dashboard from './pages/Dashboard'
import Positions from './pages/Positions'
import DecisionLog from './pages/DecisionLog'
import FundPanels from './pages/FundPanels'
import { getStatus, initSim, resetSim, Status } from './api'

type Tab = 'dashboard' | 'positions' | 'log' | 'fund'

export default function App() {
  const [tab, setTab] = useState<Tab>('dashboard')
  const [status, setStatus] = useState<Status | null>(null)
  const [loading, setLoading] = useState(true)
  const [showInit, setShowInit] = useState(false)
  const [initCapital, setInitCapital] = useState('50000')
  const [initFunds, setInitFunds] = useState('020722,007300')

  const loadStatus = async () => {
    try {
      const s = await getStatus()
      setStatus(s)
      if (!s.initialized) setShowInit(true)
    } catch {
      setShowInit(true)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { loadStatus() }, [])

  const handleInit = async () => {
    const cap = parseFloat(initCapital)
    if (isNaN(cap) || cap <= 0) return
    await initSim(cap, initFunds.split(',').map(s => s.trim()).filter(Boolean))
    setShowInit(false)
    await loadStatus()
  }

  const handleReset = async () => {
    const cap = parseFloat(initCapital)
    if (isNaN(cap) || cap <= 0) return
    await resetSim(cap)
    await loadStatus()
  }

  if (loading) return <div className="app"><div className="loading">加载中...</div></div>

  if (showInit) {
    return (
      <div className="app init-screen">
        <div className="init-card">
          <h1>模拟交易系统</h1>
          <p className="subtitle">多智能体协同决策 · A股基金模拟</p>
          <div className="form-row">
            <label>初始资金（元）</label>
            <input type="number" value={initCapital} onChange={e => setInitCapital(e.target.value)} min={1000} />
          </div>
          <div className="form-row">
            <label>候选基金代码（逗号分隔）</label>
            <input type="text" value={initFunds} onChange={e => setInitFunds(e.target.value)} placeholder="020722,007300" />
          </div>
          <button className="btn-primary" onClick={handleInit}>启动模拟</button>
        </div>
      </div>
    )
  }

  const tabs: { key: Tab; label: string }[] = [
    { key: 'dashboard', label: '仪表盘' },
    { key: 'positions', label: '持仓管理' },
    { key: 'log', label: '决策日志' },
    { key: 'fund', label: '基金面板' },
  ]

  return (
    <div className="app">
      <header className="header">
        <div className="header-left">
          <h1>simu-fund</h1>
          <span className="header-subtitle">多智能体模拟交易</span>
        </div>
        <div className="header-right">
          <span className={`pnl-badge ${(status?.total_pnl || 0) >= 0 ? 'up' : 'down'}`}>
            {(status?.total_pnl || 0) >= 0 ? '▲' : '▼'} {(status?.return_rate || 0).toFixed(2)}%
          </span>
          <span className="assets-badge">¥{(status?.total_assets || 0).toLocaleString()}</span>
          <button className="btn-sm" onClick={() => setShowInit(true)}>重置</button>
        </div>
      </header>

      <nav className="tabs">
        {tabs.map(t => (
          <button key={t.key} className={`tab ${tab === t.key ? 'active' : ''}`} onClick={() => setTab(t.key)}>{t.label}</button>
        ))}
      </nav>

      <main className="main">
        {tab === 'dashboard' && <Dashboard status={status!} onRefresh={loadStatus} />}
        {tab === 'positions' && <Positions />}
        {tab === 'log' && <DecisionLog />}
        {tab === 'fund' && <FundPanels />}
      </main>
    </div>
  )
}
