const API = '/api'

async function get(path: string) {
  const r = await fetch(`${API}${path}`)
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}`)
  return r.json()
}

async function post(path: string, body: any = {}) {
  const r = await fetch(`${API}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}`)
  return r.json()
}

export interface Status {
  initialized: boolean
  initial_capital: number
  cash: number
  total_invested: number
  position_value: number
  total_assets: number
  total_pnl: number
  return_rate: number
}

export interface Position {
  fund_code: string
  fund_name: string
  shares: number
  avg_cost: number
  current_value: number
  total_invested: number
  pnl: number
  pnl_pct: number
  buy_date: string
  days_held: number
}

export interface Trade {
  id: number
  fund_code: string
  fund_name: string
  action: string
  amount: number
  shares: number
  price: number
  reason: string
  decision_id: number
  created_at: string
}

export interface Decision {
  id: number
  status: string
  sector_report: string
  score_report: string
  risk_report: string
  pm_reasoning: string
  final_actions: any[]
  created_at: string
}

export interface EquityRecord {
  date: string
  total_assets: number
  cash: number
  position_value: number
  daily_pnl: number
  cumulative_pnl: number
  return_rate: number
}

export async function getStatus(): Promise<Status> { return get('/status') }
export async function getPositions(): Promise<{ positions: Position[], cash: number }> { return get('/positions') }
export async function getTrades(limit = 100): Promise<{ trades: Trade[] }> { return get(`/trades?limit=${limit}`) }
export async function getDecisions(limit = 50): Promise<{ decisions: Decision[] }> { return get(`/decisions?limit=${limit}`) }
export async function getEquity(): Promise<{ records: EquityRecord[] }> { return get('/equity') }
export async function getFunds(): Promise<any> { return get('/funds') }
export async function initSim(capital: number, codes: string[]) { return post('/init', { capital, fund_pool: codes }) }
export async function runAnalysis() { return post('/analyze') }
export async function resetSim(capital: number) { return post('/reset', { capital }) }
export async function updatePool(codes: string[]) { return post('/pool', { codes }) }
