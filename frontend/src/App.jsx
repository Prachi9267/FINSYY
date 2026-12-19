import { useMemo, useState } from 'react'
import axios from 'axios'
import { Upload, LockKeyhole, ChartNoAxesCombined, Wallet, RefreshCw, FileCheck2 } from 'lucide-react'
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Legend } from 'recharts'

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'
const money = n => `₹${Number(n || 0).toLocaleString('en-IN', { maximumFractionDigits: 2 })}`

export default function App() {
  const [password, setPassword] = useState(sessionStorage.getItem('finsyy_password') || '')
  const [authenticated, setAuthenticated] = useState(false)
  const [file, setFile] = useState(null)
  const [analysis, setAnalysis] = useState(null)
  const [history, setHistory] = useState([])
  const [tab, setTab] = useState('analysis')
  const [month1, setMonth1] = useState('')
  const [month2, setMonth2] = useState('')
  const [comparison, setComparison] = useState(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  const api = axios.create({ baseURL: API, headers: { 'X-App-Password': password } })
  const loadHistory = async () => {
    const { data } = await api.get('/monthly-history')
    setHistory(data)
    if (data.length) {
      setMonth1(data[data.length - 1].month)
      setMonth2(data.length > 1 ? data[data.length - 2].month : data[data.length - 1].month)
    }
  }
  const login = async () => {
    setError('')
    try {
      await api.get('/monthly-history')
      sessionStorage.setItem('finsyy_password', password)
      setAuthenticated(true)
      await loadHistory()
    } catch { setError('Password incorrect or the FINSYY server is unavailable.') }
  }
  const analyze = async () => {
    if (!file) return
    setBusy(true); setError(''); setMessage(''); setAnalysis(null)
    try {
      const body = new FormData(); body.append('file', file)
      const { data } = await api.post('/analyze', body)
      setAnalysis(data)
      setMessage(`Analysis complete for ${data.month}. Review the category totals and transaction classifications before saving.`)
    } catch (e) { setError(e.response?.data?.detail || 'Could not analyse this file.') }
    finally { setBusy(false) }
  }
  const save = async (overwrite = false) => {
    if (!analysis) return
    setBusy(true); setError('')
    try {
      const payload = { ...analysis, transactions: undefined, overwrite }
      await api.post('/save-month', payload)
      setMessage(`Aggregated summary for ${analysis.month} saved. Transaction details were not stored.`)
      await loadHistory()
    } catch (e) {
      if (e.response?.status === 409 && !overwrite) {
        if (window.confirm(`A summary for ${analysis.month} already exists. Replace it with this reviewed summary?`)) await save(true)
        else setMessage('Existing monthly summary was left unchanged.')
      } else setError(e.response?.data?.detail || 'Could not save this month.')
    } finally { setBusy(false) }
  }
  const compare = async () => {
    if (!month1 || !month2) return
    try { const { data } = await api.get('/compare', { params: { month1, month2 } }); setComparison(data) }
    catch (e) { setError(e.response?.data?.detail || 'Could not compare these months.') }
  }
  const chartData = useMemo(() => comparison?.categories || [], [comparison])

  if (!authenticated) return <main className="login-wrap">
    <section className="login-card">
      <div className="brand-mark">✦</div><h1>FINSYY</h1>
      <p className="tagline">Analyze and Improve Your Relationship with Money.</p>
      <h2><LockKeyhole size={20}/> Private workspace</h2>
      <label>App password</label>
      <input type="password" value={password} onChange={e => setPassword(e.target.value)} onKeyDown={e => e.key === 'Enter' && login()} placeholder="Enter your FINSYY password"/>
      <button onClick={login} disabled={!password}>Unlock FINSYY</button>
      {error && <p className="error">{error}</p>}
    </section>
  </main>

  return <div className="shell">
    <header className="topbar">
      <div><div className="brand">✦ FINSYY</div><div className="tagline">Smart money moves start here.</div></div>
      <div className="privacy"><LockKeyhole size={16}/> Private personal dashboard</div>
    </header>
    <nav className="tabs">
      <button className={tab === 'analysis' ? 'active' : ''} onClick={() => setTab('analysis')}><Wallet size={17}/> Monthly Analysis</button>
      <button className={tab === 'comparison' ? 'active' : ''} onClick={() => {setTab('comparison'); loadHistory()}}><ChartNoAxesCombined size={17}/> Monthly Comparison</button>
    </nav>

    {message && <div className="notice">{message}</div>}
    {error && <div className="error notice">{error}</div>}

    {tab === 'analysis' && <section>
      <div className="hero">
        <div><span className="eyebrow">YOUR FINANCES, UNDERSTOOD</span><h1>Upload your<br/><em>bank statement.</em></h1><p>Review every category. Understand where your money went.</p></div>
        <div className="hero-art"><FileCheck2 size={82}/><span>Monthly clarity<br/>starts here</span></div>
      </div>
      <div className="panel upload-panel">
        <div className="section-heading"><div><span className="step">01</span><h2>Choose your statement</h2></div><span className="muted">Excel · XLS / XLSX · Max 10 MB</span></div>
        <label className="dropzone"><Upload size={28}/><strong>{file ? file.name : 'Choose an Excel file'}</strong><span>One month's statement at a time</span><input type="file" accept=".xls,.xlsx" onChange={e => setFile(e.target.files?.[0] || null)}/></label>
        <button className="primary" onClick={analyze} disabled={!file || busy}>{busy ? 'Working…' : 'Categorize Statement Data'}</button>
      </div>

      {analysis && <>
        <div className="section-title"><span className="eyebrow">MONTHLY SNAPSHOT</span><h2>Executive financial summary <span>✦</span></h2><p>{analysis.month}</p></div>
        <div className="metric-grid">
          <article className="metric"><span>Highest individual transaction</span><strong>{money(analysis.highest_transaction)}</strong><small>{analysis.highest_category}</small></article>
          <article className="metric"><span>Most expensive category</span><strong>{analysis.most_expensive_category}</strong><small>{money(analysis.most_expensive_category_amount)} spent</small></article>
        </div>
        <div className="panel">
          <div className="section-heading"><div><span className="step">02</span><h2>All spending categories</h2></div><span className="muted">Debits only</span></div>
          {Object.keys(analysis.category_totals).length ? <div className="category-list">
            {Object.entries(analysis.category_totals).map(([name, amount]) => <div className="category-row" key={name}><span>{name}</span><div className="bar-track"><i style={{width: `${Math.max(3, amount / Math.max(...Object.values(analysis.category_totals) ) * 100)}%`}}/></div><strong>{money(amount)}</strong></div>)}
          </div> : <p>No debit transactions were detected.</p>}
        </div>
        <div className="panel">
          <div className="section-heading"><div><span className="step">03</span><h2>Broad category summary</h2></div><span className="muted">Monthly roll-up</span></div>
          <div className="broad-grid">{['Health','Expenses','Utilities','Investments'].map(c => <div className="broad-card" key={c}><span>{c}</span><strong>{money(analysis.broad_category_totals[c] || 0)}</strong></div>)}</div>
        </div>
        <div className="panel">
          <div className="section-heading"><div><span className="step">04</span><h2>Transaction verification</h2></div><span className="muted">{analysis.transactions.length} rows for review only</span></div>
          <p className="helper">Check which narration was assigned to each category. These transaction details are shown only for this analysis session and are not saved in monthly history.</p>
          <div className="table-wrap"><table><thead><tr><th>Date</th><th>Transaction narration</th><th>Assigned category</th><th>Amount</th></tr></thead><tbody>
            {analysis.transactions.map((t, i) => <tr key={i}><td>{t.date}</td><td className="narration">{t.narration}</td><td><span className="pill">{t.category}</span></td><td className={t.amount < 0 ? 'debit' : 'credit'}>{money(Math.abs(t.amount))}{t.amount < 0 ? ' ↓' : ' ↑'}</td></tr>)}
          </tbody></table></div>
        </div>
        <div className="save-row"><div><strong>Reviewed your classifications?</strong><p>Save only monthly aggregates. Transaction narrations are excluded.</p></div><button className="primary" onClick={() => save(false)} disabled={busy}>Save {analysis.month} summary</button></div>
      </>}
    </section>}

    {tab === 'comparison' && <section>
      <div className="section-title"><span className="eyebrow">LOOK BACK, MOVE FORWARD</span><h1>Monthly comparison</h1><p>Compare spending category by category across saved months.</p></div>
      {history.length < 2 ? <div className="panel empty">Save at least two monthly summaries to compare your spending here.</div> : <>
        <div className="panel compare-controls"><label>First month<select value={month1} onChange={e => setMonth1(e.target.value)}>{history.map(h => <option key={h.month}>{h.month}</option>)}</select></label><label>Second month<select value={month2} onChange={e => setMonth2(e.target.value)}>{history.map(h => <option key={h.month}>{h.month}</option>)}</select></label><button className="primary" onClick={compare}>Compare months</button></div>
        {comparison && <div className="panel chart-panel"><h2>Category-wise spending</h2><ResponsiveContainer width="100%" height={360}><BarChart data={chartData} margin={{top: 10,right: 20,left: 10,bottom: 70}}><CartesianGrid strokeDasharray="3 3" vertical={false}/><XAxis dataKey="category" angle={-30} textAnchor="end" interval={0}/><YAxis/><Tooltip formatter={v => money(v)}/><Legend/><Bar dataKey="month1_amount" name={month1} fill="#ff9a76" radius={[7,7,0,0]}/><Bar dataKey="month2_amount" name={month2} fill="#a9b89a" radius={[7,7,0,0]}/></BarChart></ResponsiveContainer>
          <div className="table-wrap"><table><thead><tr><th>Category</th><th>{month1}</th><th>{month2}</th><th>Difference</th></tr></thead><tbody>{chartData.map(r => <tr key={r.category}><td>{r.category}</td><td>{money(r.month1_amount)}</td><td>{money(r.month2_amount)}</td><td>{money(r.month2_amount-r.month1_amount)}</td></tr>)}</tbody></table></div>
        </div>}
      </>}
      <div className="panel"><div className="section-heading"><h2>Saved monthly summaries</h2><button className="subtle" onClick={loadHistory}><RefreshCw size={15}/> Refresh</button></div>
        {history.length ? <div className="history-list">{history.map(h => <div key={h.month}><strong>{h.month}</strong><span>Highest: {money(h.highest_transaction)} · {h.highest_category}</span><span>Largest category: {h.most_expensive_category}</span></div>)}</div> : <p className="muted">No monthly summaries saved yet.</p>}
      </div>
    </section>}
    <footer><LockKeyhole size={14}/> FINSYY stores monthly aggregates only. Uploaded statements and transaction-level details are not stored in the historical database.</footer>
  </div>
}
