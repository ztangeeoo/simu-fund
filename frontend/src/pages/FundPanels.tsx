import React, { useState, useEffect, useRef, useCallback } from 'react'
import { marked } from 'marked'

const API = ''
const NAV_DAYS = 60
const RT_CODES = '020722,007300,012969,020899,100032,005729,002611,001475,017853,012321,008961,588000,018816,090010,012629'

type Tab = 'sectors' | 'realtime' | 'reports' | 'usmarkets' | 'workflows'
type Status = 'buy' | 'add' | 'watch' | 'hot' | 'down'

interface FI { code: string; name: string; sector: string; sub: string }
const ALL_FUNDS: FI[] = [
  { code: '007300', name: '国联安半导体ETF联接A', sector: '半导体', sub: '全产业链' },
  { code: '012629', name: '广发半导体芯片ETF联接A', sector: '半导体', sub: '芯片' },
  { code: '018816', name: '华安中证存储芯片ETF联接A', sector: '半导体', sub: '存储芯片' },
  { code: '012969', name: '鹏华中证半导体设备联接A', sector: '半导体', sub: '设备' },
  { code: '020722', name: '国寿安保数字经济A', sector: '数字经济', sub: '光通信' },
  { code: '017102', name: '大摩数字经济A', sector: '数字经济', sub: 'AI数字' },
  { code: '020899', name: '天弘通信设备指数A', sector: '通信', sub: '光模块' },
  { code: '017853', name: '易方达云计算ETF联接A', sector: '云计算', sub: 'AI基建' },
  { code: '012321', name: '东财云计算增强A', sector: '云计算', sub: '增强' },
  { code: '005729', name: '南方人工智能混合', sector: 'AI', sub: '主动' },
  { code: '005962', name: '宝盈人工智能A', sector: 'AI', sub: '主动' },
  { code: '008961', name: '华商科技创新混合', sector: 'AI', sub: '科创' },
  { code: '100032', name: '富国中证红利增强A', sector: '红利', sub: '低波' },
  { code: '090010', name: '大成中证红利指数A', sector: '红利', sub: '指数' },
  { code: '002611', name: '博时黄金ETF联接C', sector: '黄金', sub: '避险' },
  { code: '001475', name: '易方达国防军工A', sector: '军工', sub: '航空' },
  { code: '588000', name: '华夏科创50ETF联接A', sector: '科创', sub: '宽基' },
]

const SM: Record<string, string[]> = {}
ALL_FUNDS.forEach(f => { if (!SM[f.sector]) SM[f.sector] = []; SM[f.sector].push(f.code) })
const SO = ['半导体', '数字经济', '通信', '云计算', 'AI', '红利', '黄金', '军工', '科创']

interface Rpt { id: number; type: string; content: string; time: string }
interface FA { code: string; cur: string; retrace: string; trend5d: string; upDays: number; vol: string; posInRange: string; score: number; status: Status; badge: string }
interface SA { sector: string; codes: string[]; funds: FA[]; best: FA; bestCode: string; avgRetrace: string; fundCount: number; status: Status; badge: string; reason: string }
interface RI { name: string; nav: number; gsz: number; gszzl: number; time: string }
interface UI { name: string; price: string; change_pct: string }
interface WI { id: string; name: string; active: boolean; last_execution: string | null; last_status: string | null; webhooks: { path: string; method: string }[] }
interface NP { date: string; nav: number; change: number | null }

const fmtPct = (n: any) => { const v = typeof n === 'string' ? parseFloat(n) : (n ?? 0); return v >= 0 ? '+' + v.toFixed(2) + '%' : v.toFixed(2) + '%' }
const pc = (n: any) => parseFloat(String(n ?? 0)) >= 0 ? '#22c55e' : '#ef4444'
const fd = (d: string) => d?.substring(0, 10) ?? ''
const ft = (d: string) => d?.replace('T', ' ').substring(0, 16) ?? ''
const parseC = (c: any) => { if (typeof c === 'string') { try { return JSON.parse(c) } catch { return c } } return c }

async function fj<T>(p: string): Promise<T> { const r = await fetch(API + p); if (!r.ok) throw Error(String(r.status)); return r.json() }

async function af(code: string): Promise<FA | null> {
  try {
    const d = await fj<{ data: NP[] }>(`/api/nav?code=${code}&days=${NAV_DAYS}`)
    if (!d.data || d.data.length < 5) return null
    const ps = d.data.slice().reverse(), ns = ps.map(p => p.nav), cs = ps.map(p => parseFloat(String(p.change ?? 0)))
    const c = ns[ns.length - 1], h = Math.max(...ns), l = Math.min(...ns)
    const ret = ((c / h - 1) * 100), pos = h > l ? ((c - l) / (h - l) * 100) : 50
    const la5 = ns.slice(-5), t5 = la5.length > 1 ? ((la5[la5.length - 1] / la5[0] - 1) * 100) : 0
    const ud = cs.slice(-5).filter(v => v > 0).length, vo = cs.length > 1 ? cs.reduce((a, b) => a + Math.abs(b), 0) / cs.length : 0
    let s = 0
    if (ret > -5) s = 30; else if (ret > -8) s = 50; else if (ret > -12) s = 40; else if (ret > -20) s = 25; else s = 10
    if (t5 > 3) s += 20; else if (t5 > 0) s += 30; else if (t5 > -3) s += 10
    s += ud * 5
    if (vo < 2) s += 10; else if (vo > 4) s -= 10
    let st: Status, bg: string
    if (ret > -3 && t5 > 1) { st = 'hot'; bg = '过热' }
    else if (ret <= -3 && ret > -10 && t5 > 0 && ud >= 3) { st = 'buy'; bg = '推荐买入' }
    else if (ret <= -3 && ret > -10 && t5 <= 0) { st = 'watch'; bg = '观望' }
    else if (ret <= -10 && t5 > 0) { st = 'add'; bg = '反弹关注' }
    else if (ret <= -10 && t5 <= 0) { st = 'down'; bg = '下跌中' }
    else if (ret > -3) { st = 'hot'; bg = '高位' }
    else { st = 'watch'; bg = '待定' }
    return { code, cur: c.toFixed(4), retrace: ret.toFixed(2), trend5d: t5.toFixed(2), upDays: ud, vol: vo.toFixed(1), posInRange: pos.toFixed(0), score: s, status: st, badge: bg }
  } catch { return null }
}

async function afs(codes: string[]): Promise<FA[]> {
  const r: FA[] = []
  for (const c of codes) { const x = await af(c); if (x) r.push(x) }
  const o: Record<Status, number> = { buy: 0, add: 1, watch: 2, hot: 3, down: 4 }
  return r.sort((a, b) => (o[a.status] ?? 9) - (o[b.status] ?? 9) || b.score - a.score)
}

async function aas(): Promise<SA[]> {
  const r: SA[] = []
  for (const s of SO) {
    const cs = SM[s]; if (!cs || cs.length === 0) continue
    const fs = await afs(cs); if (fs.length === 0) continue
    const b = fs[0], ar = fs.reduce((a, f) => a + parseFloat(f.retrace), 0) / fs.length
    let re = ''
    if (b.status === 'buy') re = `板块回撤${Math.abs(ar).toFixed(1)}%，龙头企稳，安全边际高`
    else if (b.status === 'add') re = '深跌后反弹，分批关注'
    else if (b.status === 'watch') re = `已回调${Math.abs(parseFloat(b.retrace)).toFixed(0)}%但信号不明`
    else if (b.status === 'hot') re = '接近高点，获利盘重，等回调'
    else re = '趋势偏弱，观望为主'
    r.push({ sector: s, codes: cs, funds: fs, best: b, bestCode: b.code, avgRetrace: ar.toFixed(2), fundCount: cs.length, status: b.status, badge: b.badge, reason: re })
  }
  return r
}

function FundChart({ code, name, onBack }: { code: string; name: string; onBack: () => void }) {
  const cr = useRef<HTMLCanvasElement>(null), cr2 = useRef<any>(null)
  const [d, setD] = useState<{ data: NP[] } | null>(null), [l, setL] = useState(true)

  useEffect(() => {
    setL(true)
    fj<{ data: NP[] }>(`/api/nav?code=${code}&days=120`).then(x => { setD(x); setL(false) }).catch(() => setL(false))
  }, [code])

  useEffect(() => {
    if (!d?.data || d.data.length < 2 || !cr.current) return
    if (cr2.current) cr2.current.destroy()
    async function drawChart() {
      const { Chart, registerables } = await import('chart.js/auto')
      Chart.register(...registerables)
      const ps = d.data!.slice().reverse(), ls = ps.map(p => fd(p.date)), ns = ps.map(p => p.nav), cs = ps.map(p => parseFloat(String(p.change ?? 0)))
      const cx = cr.current!.getContext('2d')!
      const g = cx.createLinearGradient(0, 0, 0, 350)
      g.addColorStop(0, 'rgba(56,189,248,0.25)'); g.addColorStop(1, 'rgba(56,189,248,0.02)')
      cr2.current = new Chart(cx, {
        type: 'line',
        data: {
          labels: ls,
          datasets: [
            { label: '净值', data: ns, borderColor: '#38bdf8', backgroundColor: g, fill: true, tension: 0.3, pointRadius: 0, borderWidth: 2, yAxisID: 'y' },
            { label: '涨跌%', data: cs, backgroundColor: cs.map(v => v >= 0 ? 'rgba(34,197,94,0.35)' : 'rgba(239,68,68,0.35)'), borderColor: cs.map(v => v >= 0 ? '#22c55e' : '#ef4444'), borderWidth: 0.5, type: 'bar', yAxisID: 'y1', order: 1 },
          ],
        },
        options: {
          responsive: true, maintainAspectRatio: false,
          interaction: { mode: 'index', intersect: false },
          plugins: {
            legend: { labels: { color: '#94a3b8', font: { size: 11 }, usePointStyle: true, padding: 16 } },
            tooltip: { padding: 8, backgroundColor: '#1e293b', titleColor: '#e2e8f0', bodyColor: '#94a3b8', borderColor: '#475569', borderWidth: 1 },
          },
          scales: {
            x: { ticks: { color: '#64748b', font: { size: 10 }, maxTicksLimit: 16 }, grid: { color: 'rgba(51,65,85,0.25)' } },
            y: { position: 'left', ticks: { color: '#38bdf8', font: { size: 10 }, callback: (v: any) => Number(v).toFixed(2) }, grid: { color: 'rgba(51,65,85,0.25)' } },
            y1: { position: 'right', ticks: { color: '#94a3b8', font: { size: 10 }, callback: (v: any) => Number(v).toFixed(1) + '%' }, grid: { display: false } },
          },
        },
      })
    }
    drawChart()
    return () => { cr2.current?.destroy() }
  }, [d])

  if (l) return <div className="fd-loading">加载中...</div>
  const all = d?.data?.slice().reverse() ?? [], hi = all.length ? Math.max(...all.map(p => p.nav)).toFixed(4) : '-', lo = all.length ? Math.min(...all.map(p => p.nav)).toFixed(4) : '-', last = all[all.length - 1], st = all[0]?.nav ?? 0, ed = last?.nav ?? 0, tr = st ? ((ed / st - 1) * 100) : 0
  return (
    <div>
      <button className="fd-back-btn" onClick={onBack}>← 返回</button>
      <h2>{name}</h2>
      <div className="fd-chart-box"><canvas ref={cr} height={300} /></div>
      <div className="fd-chart-info">
        <span>净值 <b>{last?.nav?.toFixed(4) ?? '-'}</b></span>
        <span>涨跌 <b style={{ color: pc(last?.change) }}>{fmtPct(last?.change)}</b></span>
        <span>高点 <b>{hi}</b></span>
        <span>低点 <b>{lo}</b></span>
        <span>区间收益 <b style={{ color: pc(tr) }}>{fmtPct(tr)}</b></span>
      </div>
    </div>
  )
}

function SectorsPanel({ sectors, loading, onSectorClick }: { sectors: SA[] | null; loading: boolean; onSectorClick: (s: string) => void }) {
  if (!sectors) return <p className="fd-loading">{loading ? '🔄 分析中...' : '加载中...'}</p>
  const o: Record<Status, number> = { buy: 0, watch: 1, hot: 2, down: 3 }, s = [...sectors].sort((a, b) => (o[a.status] ?? 9) - (o[b.status] ?? 9))
  const sc: Record<Status, string> = { buy: 'fd-sector-card buy', add: 'fd-sector-card buy', watch: 'fd-sector-card watch', hot: 'fd-sector-card hot', down: 'fd-sector-card down' }
  const bc: Record<Status, string> = { buy: 'fd-badge-buy', add: 'fd-badge-buy', watch: 'fd-badge-watch', hot: 'fd-badge-hot', down: 'fd-badge-down' }
  return (
    <div>
      <h2>板块研判（点击查看基金推荐）</h2>
      <div className="fd-sector-grid">
        {s.map(x => (
          <div key={x.sector} className={sc[x.status]} onClick={() => onSectorClick(x.sector)}>
            <div className="fd-sector-hdr">
              <span><span className="fd-sector-name">{x.sector}</span><span className="fd-sector-count">{x.fundCount}只</span></span>
              <span className={'fd-sector-badge ' + bc[x.status]}>{x.badge}</span>
            </div>
            <div className="fd-sector-metrics">
              <span>龙头 <b>{(ALL_FUNDS.find(f => f.code === x.bestCode)?.name ?? x.bestCode).substring(0, 12)}</b></span>
              <span>距高点 <b style={{ color: pc(x.best?.retrace) }}>{fmtPct(x.best?.retrace)}</b></span>
              <span>板块回撤 <b>{Math.abs(parseFloat(x.avgRetrace)).toFixed(1)}%</b></span>
              <span>推荐 <b style={{ color: x.funds.filter(f => f.status === 'buy').length > 0 ? '#22c55e' : '#64748b' }}>{x.funds.filter(f => f.status === 'buy').length}</b></span>
            </div>
            <div className="fd-sector-reason">💡 {x.reason}</div>
          </div>
        ))}
      </div>
    </div>
  )
}

function SectorDetail({ sector, funds, onBack, onSelectFund, loading }: { sector: string; funds: FA[] | null; onBack: () => void; onSelectFund: (c: string) => void; loading: boolean }) {
  const sc: Record<Status, string> = { buy: 'fd-fund-card buy', add: 'fd-fund-card add', watch: 'fd-fund-card watch', hot: 'fd-fund-card hot', down: 'fd-fund-card down' }
  const bc: Record<Status, string> = { buy: 'fd-tag-buy', add: 'fd-tag-add', watch: 'fd-tag-watch', hot: 'fd-tag-hot', down: 'fd-tag-down' }
  const f = funds ?? []
  return (
    <div>
      <button className="fd-back-btn" onClick={onBack}>← 板块列表</button>
      <h2>{sector}板块 · 基金推荐<span style={{ fontSize: '12px', fontWeight: 400, color: '#64748b' }}>{f.length}只</span></h2>
      {loading ? <p className="fd-loading">分析中...</p> : (
        <div className="fd-fund-grid">
          {f.map(x => {
            const i = ALL_FUNDS.find(v => v.code === x.code)
            return (
              <div key={x.code} className={sc[x.status]} onClick={() => onSelectFund(x.code)}>
                <div className="fd-card-hdr">
                  <div>
                    <span className="fd-card-name">{i?.name ?? x.code}</span>
                    <span className="fd-card-code">{x.code}</span>
                    <div style={{ fontSize: '10px', color: '#64748b' }}>{i?.sub ?? ''}</div>
                  </div>
                  <span className={'fd-tag-s ' + bc[x.status]}>{x.badge}</span>
                </div>
                <div className="fd-fund-metrics">
                  <span>净值 <b>{x.cur}</b></span>
                  <span>距高点 <b style={{ color: pc(x.retrace) }}>{fmtPct(x.retrace)}</b></span>
                  <span>近5日 <b style={{ color: pc(x.trend5d) }}>{fmtPct(x.trend5d)}</b></span>
                  <span>↑ <b>{x.upDays}天</b></span>
                </div>
                <div className="fd-card-bar">
                  <div className="fd-card-bar-fill" style={{ width: `${x.posInRange}%`, background: x.score >= 50 ? '#22c55e' : x.score >= 30 ? '#eab308' : '#ef4444' }} />
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

function RealtimePanel({ data, onSelectFund }: { data: Record<string, RI>; onSelectFund: (c: string) => void }) {
  const [sort, setSort] = useState<'code' | 'pct' | 'pctDown'>('pct')
  const items = Object.entries(data)
  let s = items
  if (sort === 'pct') s = [...items].sort((a, b) => (parseFloat(String(b[1].gszzl ?? 0))) - parseFloat(String(a[1].gszzl ?? 0)))
  if (sort === 'pctDown') s = [...items].sort((a, b) => parseFloat(String(a[1].gszzl ?? 0)) - parseFloat(String(b[1].gszzl ?? 0)))
  return (
    <div>
      <h2>基金实时估值</h2>
      <div className="fd-sort-bar">
        <span>排序:</span>
        {(['pct', 'pctDown', 'code'] as const).map(k => (
          <button key={k} className={sort === k ? 'active' : ''} onClick={() => setSort(k)}>{{ pct: '涨幅优先', pctDown: '跌幅优先', code: '默认' }[k]}</button>
        ))}
      </div>
      <div className="fd-cards">
        {s.slice(0, 15).map(([code, v]) => {
          const chg = parseFloat(String(v.gszzl ?? 0)), ca = Math.abs(chg)
          return (
            <div key={code} className="fd-card" onClick={() => onSelectFund(code)}>
              <div className="fd-card-hdr"><span className="fd-card-name">{v.name ?? code}</span><span className="fd-card-code">{code}</span></div>
              <div className="fd-card-val" style={{ color: pc(v.gszzl) }}>{(v.nav ?? 0).toFixed(4)}<span className="fd-card-chg">{fmtPct(v.gszzl)}</span></div>
              <div className="fd-card-sub"><span>估值 {(v.gsz ?? 0).toFixed(4)}</span><span>{v.time ?? ''}</span></div>
              <div className="fd-card-bar"><div className="fd-card-bar-fill" style={{ width: `${Math.min(ca * 2.5, 100)}%`, background: chg >= 0 ? '#22c55e' : '#ef4444' }} /></div>
            </div>
          )
        })}
      </div>
    </div>
  )
}

function USMarketsPanel({ data }: { data: Record<string, UI> }) {
  const e = Object.entries(data)
  if (e.length === 0) return <div><h2>美股行情</h2><p className="fd-loading">加载中...</p></div>
  const idx = ['usIXIC', 'usDJI', 'usINX'], stk = ['usNVDA', 'usTSM', 'usAVGO']
  const Item = ({ code, v, isIdx }: { code: string; v: UI; isIdx: boolean }) => {
    const chg = parseFloat(v.change_pct ?? '0')
    return (
      <div className="fd-us-item">
        <div className={'fd-us-icon ' + (isIdx ? 'idx' : 'stk')}>{isIdx ? 'I' : 'S'}</div>
        <div className="fd-us-info">
          <div className="fd-us-name">{v.name}</div>
          <div className="fd-us-price" style={{ color: pc(v.change_pct) }}>{v.price}<span className="fd-us-chg" style={{ color: pc(v.change_pct), marginLeft: 6 }}>{fmtPct(v.change_pct)}</span></div>
        </div>
      </div>
    )
  }
  return (
    <div>
      <h2>美股行情</h2>
      <div className="fd-us-section"><h3>指数 INDICES</h3><div className="fd-us-row">{idx.map(k => data[k] ? <Item key={k} code={k} v={data[k]} isIdx /> : null)}</div></div>
      <div className="fd-us-section"><h3>关键科技股 TECH</h3><div className="fd-us-row">{stk.map(k => data[k] ? <Item key={k} code={k} v={data[k]} isIdx={false} /> : null)}</div></div>
    </div>
  )
}

function ReportsPanel({ reports }: { reports: Rpt[] }) {
  const [f, setF] = useState('all')
  const ts = [...new Set(reports.map(r => r.type ?? '').filter(Boolean))]
  const fd2 = f === 'all' ? reports : reports.filter(r => (r.type ?? '') === f)
  const tl: Record<string, string> = { daily_nav_update: '净值更新', daily_analysis: '持仓分析', morning_brief: '早间简报', wf_test: '测试', test: '测试' }
  if (reports.length === 0) return <div><h2>分析报告</h2><p className="fd-muted">暂无报告</p></div>
  return (
    <div>
      <h2>分析报告<span style={{ fontSize: '12px', fontWeight: 400, color: '#64748b', marginLeft: 8 }}>{reports.length}条</span></h2>
      <div className="fd-filter-bar">
        <button className={f === 'all' ? 'active' : ''} onClick={() => setF('all')}>全部</button>
        {ts.map(t => <button key={t} className={f === t ? 'active' : ''} onClick={() => setF(t)}>{tl[t] ?? t}</button>)}
      </div>
      <div className="fd-report-list">
        {fd2.map(r => {
          const p = parseC(r.content)
          return (
            <div key={r.id} className="fd-report-item">
              <div className="fd-report-hdr"><span className={`fd-report-type type-${r.type}`}>{tl[r.type] ?? r.type}</span><span className="fd-report-time">{ft(r.time)}</span></div>
              <div className="fd-report-body">
                {(() => {
                  const raw = String(r.content ?? '')
                  if (typeof p === 'object' && p !== null) return <pre>{JSON.stringify(p, null, 2).substring(0, 1200)}</pre>
                  if (raw.includes('\n## ') || raw.startsWith('# ')) {
                    return <div className="fd-markdown-body" dangerouslySetInnerHTML={{ __html: marked.parse(raw) }} />
                  }
                  return <span>{raw.substring(0, 1200)}</span>
                })()}
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}

function WorkflowsPanel() {
  const [wf, setWf] = useState<WI[]>([]), [triggering, setT] = useState<string | null>(null), [msg, setMsg] = useState('')
  const load = useCallback(() => { fj<{ workflows: WI[] }>('/api/n8n/workflows').then(d => setWf(d.workflows ?? [])).catch(() => { }) }, [])
  useEffect(() => { load() }, [load])
  const trig = async (path: string, name: string) => {
    setT(path); setMsg('')
    try { await fj<{ status: string }>(`/api/n8n/trigger?path=${path}`); setMsg(`${name} 已触发 ✓`) }
    catch (e) { setMsg(`触发失败: ${e}`) }
    setT(null); setTimeout(() => { load(); setMsg('') }, 3000)
  }
  const sl: Record<string, string> = { success: '✅ 成功', error: '❌ 失败', waiting: '⏳ 等待', running: '🔄 运行中' }
  return (
    <div>
      <h2>n8n 工作流<button className="fd-back-btn" style={{ marginLeft: 12 }} onClick={load}>🔄 刷新</button></h2>
      {msg && <div style={{ padding: '8px 12px', background: '#1e293b', borderRadius: 6, fontSize: 13, color: '#94a3b8', marginBottom: 10 }}>{msg}</div>}
      <div style={{ marginBottom: 16, padding: 16, background: 'linear-gradient(135deg,#0c4a6e,#052e16)', borderRadius: 10, border: '1px solid #38bdf8' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div>
            <div style={{ fontSize: 15, color: '#e2e8f0', fontWeight: 700 }}>🧠 4智能体协同分析</div>
            <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 4 }}>数据搜索 → 市场分析 → 策略生成 → 风险管理，链式协同输出完整报告</div>
          </div>
          <button className="fd-back-btn" style={{ background: '#0284c7', borderColor: '#0284c7', color: '#fff', fontSize: 13, padding: '8px 18px' }}
            disabled={!!triggering}
            onClick={() => {
              setT('multi-agent'); setMsg('')
              fetch('/api/multi-agent/analyze').then(r => r.json()).then(d => {
                if (d.status === 'done') setMsg(`协同分析完成 ✓ (数据${d.timing?.data}s + 分析${d.timing?.analysis}s + 策略${d.timing?.strategy}s + 风险${d.timing?.risk}s) 报告ID: ${d.report_id}`)
                else setMsg('错误: ' + d.error)
              }).catch(e => setMsg('失败: ' + e))
              setT(null); setTimeout(() => { load(); setMsg('') }, 5000)
            }}>{triggering === 'multi-agent' ? '⏳ 分析中(约40-60秒)...' : '🚀 启动协同分析'}</button>
        </div>
      </div>
      <div className="fd-sector-grid">
        {wf.map(w => (
          <div key={w.id} className="fd-sector-card" style={{ borderColor: w.active ? '#22c55e' : '#64748b', cursor: 'default' }}>
            <div className="fd-sector-hdr"><span className="fd-sector-name">{w.name}</span><span className="fd-sector-badge" style={{ background: w.active ? '#166534' : '#334155', color: w.active ? '#86efac' : '#64748b' }}>{w.active ? '激活' : '未激活'}</span></div>
            <div className="fd-sector-metrics">
              <span>最后运行 <b>{w.last_execution ? ft(w.last_execution) : '从未'}</b></span>
              <span>状态 <b style={{ color: w.last_status === 'success' ? '#22c55e' : '#ef4444' }}>{sl[w.last_status ?? ''] ?? w.last_status ?? '无'}</b></span>
              <span>Webhook <b>{w.webhooks.length > 0 ? '已配置' : '无'}</b></span>
            </div>
            <div style={{ marginTop: 8, display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              {w.webhooks.map(wh => <button key={wh.path} className="fd-wf-trigger" disabled={!!triggering} onClick={() => trig(wh.path, w.name)}>▶ {wh.path.split('/').pop()}</button>)}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

export default function FundPanels() {
  const [tab, setTab] = useState<Tab>('sectors')
  const [reports, setReports] = useState<Rpt[]>([])
  const [rt, setRt] = useState<Record<string, RI>>({})
  const [us, setUs] = useState<Record<string, UI>>({})
  const [sectors, setSectors] = useState<SA[] | null>(null)
  const [selectedSector, setSS] = useState<string | null>(null)
  const [sectorFunds, setSF] = useState<FA[] | null>(null)
  const [selectedFund, setSFund] = useState<string | null>(null)
  const [analyzing, setA] = useState(false)

  useEffect(() => { fj<{ data: Rpt[] }>('/api/reports').then(d => setReports(d.data ?? [])).catch(() => { }) }, [])
  useEffect(() => { if (tab === 'realtime') fj<Record<string, RI>>(`/api/realtime?codes=${RT_CODES}`).then(setRt).catch(() => { }) }, [tab])
  useEffect(() => { if (tab === 'usmarkets') fj<Record<string, UI>>('/api/us_markets').then(setUs).catch(() => { }) }, [tab])
  useEffect(() => {
    if (tab !== 'sectors' || sectors || analyzing) return
    setA(true)
    aas().then(r => { setSectors(r); setA(false) })
  }, [tab, sectors, analyzing])

  const onSC = useCallback(async (sn: string) => {
    setSS(sn); setSF(null); setA(true)
    const fs = await afs(SM[sn] ?? []); setSF(fs); setA(false)
  }, [])

  const tabs: { k: Tab; l: string }[] = [
    { k: 'sectors', l: '板块推荐' },
    { k: 'realtime', l: '基金估值' },
    { k: 'reports', l: '分析报告' },
    { k: 'usmarkets', l: '美股行情' },
    { k: 'workflows', l: '工作流' },
  ]

  if (selectedFund) {
    const i = ALL_FUNDS.find(f => f.code === selectedFund)
    return (
      <div>
        <FundChart code={selectedFund} name={i ? `${i.name} (${i.sub})` : selectedFund} onBack={() => setSFund(null)} />
      </div>
    )
  }

  if (selectedSector) {
    return <SectorDetail sector={selectedSector} funds={sectorFunds} loading={analyzing} onBack={() => setSS(null)} onSelectFund={(c) => setSFund(c)} />
  }

  return (
    <div>
      <h2>📊 基金数据面板</h2>
      <nav>
        {tabs.map(t => <button key={t.k} className={tab === t.k ? 'active' : ''} onClick={() => setTab(t.k)}>{t.l}</button>)}
      </nav>
      {tab === 'sectors' && <SectorsPanel sectors={sectors} loading={analyzing} onSectorClick={onSC} />}
      {tab === 'realtime' && <RealtimePanel data={rt} onSelectFund={setSFund} />}
      {tab === 'reports' && <ReportsPanel reports={reports} />}
      {tab === 'usmarkets' && <USMarketsPanel data={us} />}
      {tab === 'workflows' && <WorkflowsPanel />}
    </div>
  )
}
