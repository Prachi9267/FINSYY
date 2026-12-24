
import { useMemo, useRef, useState } from 'react'
import axios from 'axios'
import {
  Upload, LockKeyhole, ChartNoAxesCombined, Wallet,
  RefreshCw, FileCheck2, Save, CheckCircle2, Trash2,
  Plus, Eye, Undo2
} from 'lucide-react'
import {
  BarChart, Bar, XAxis, YAxis, Tooltip,
  ResponsiveContainer, CartesianGrid, Legend
} from 'recharts'

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'

const money = n =>
  `₹${Number(n || 0).toLocaleString('en-IN', {
    maximumFractionDigits: 2
  })}`

const DEFAULT_CATEGORIES = [
  'Food & Dining', 'Groceries', 'Online Shopping',
  'Travel & Fuel', 'Utilities', 'Health', 'Investments',
  'Rent', 'Education', 'Entertainment', 'Personal Care',
  'Transfers', 'Others'
]

const normalizeCategory = category => {
  const value = String(category || '').trim()
  return !value || ['unclassified', 'other', 'others']
    .includes(value.toLowerCase()) ? 'Others' : value
}

const getMerchantKey = t =>
  t.merchant_key || t.cleaned_narration || t.narration || ''

const getDisplayName = t =>
  t.display_name || t.cleaned_narration || t.narration || 'Unknown merchant'

const getBroadCategory = category => {
  const value = String(category).toLowerCase()
  if (value === 'health') return 'Health'
  if (value === 'utilities') return 'Utilities'
  if (value === 'investments') return 'Investments'
  return 'Expenses'
}

const recalculateAnalysis = data => {
  if (!data) return data
  const transactions = (data.transactions || []).map(t => ({
    ...t, category: normalizeCategory(t.category)
  }))
  const debits = transactions.filter(t => Number(t.amount) < 0)
  const categoryTotals = {}
  debits.forEach(t => {
    categoryTotals[t.category] =
      (categoryTotals[t.category] || 0) + Math.abs(Number(t.amount))
  })
  const broad = { Health: 0, Expenses: 0, Utilities: 0, Investments: 0 }
  Object.entries(categoryTotals).forEach(([category, amount]) => {
    broad[getBroadCategory(category)] += amount
  })
  const highest = debits.reduce((best, t) => {
    const amount = Math.abs(Number(t.amount))
    return amount > best.amount ? { amount, category: t.category } : best
  }, { amount: 0, category: 'N/A' })
  const sorted = Object.entries(categoryTotals).sort((a, b) => b[1] - a[1])
  return {
    ...data, transactions,
    category_totals: categoryTotals,
    broad_category_totals: broad,
    highest_transaction: highest.amount,
    highest_category: highest.category,
    most_expensive_category: sorted[0]?.[0] || 'N/A',
    most_expensive_category_amount: sorted[0]?.[1] || 0
  }
}

const CONDITIONS = {
  category: [
    ['equals', 'Is'],
    ['not_equals', 'Is not']
  ],
  narration: [
    ['contains', 'Contains'], ['not_contains', 'Does not contain'],
    ['starts', 'Starts with'], ['ends', 'Ends with'],
    ['equals', 'Exactly matches']
  ],
  amount: [
    ['equals', 'Equals'], ['gt', 'Greater than'],
    ['lt', 'Less than'], ['gte', 'At least'],
    ['lte', 'At most'], ['between', 'Between']
  ]
}

const newCondition = () => ({
  field: 'category', op: 'equals', value: 'Others', upper: ''
})

const matchesCondition = (t, c) => {
  if (c.field === 'amount') {
    const amount = Math.abs(Number(t.amount))
    const value = Number(c.value)
    switch (c.op) {
      case 'equals': return Math.abs(amount - value) < 0.000001
      case 'gt': return amount > value
      case 'lt': return amount < value
      case 'gte': return amount >= value
      case 'lte': return amount <= value
      case 'between': return amount >= value && amount <= Number(c.upper)
      default: return false
    }
  }
  const actual = String(
    c.field === 'category' ? normalizeCategory(t.category) : t.narration || ''
  ).trim().toLowerCase()
  const value = String(c.value).trim().toLowerCase()
  switch (c.op) {
    case 'equals': return actual === value
    case 'not_equals': return actual !== value
    case 'contains': return actual.includes(value)
    case 'not_contains': return !actual.includes(value)
    case 'starts': return actual.startsWith(value)
    case 'ends': return actual.endsWith(value)
    default: return false
  }
}

const validCondition = c =>
  String(c.value).trim() !== '' &&
  (c.field !== 'amount' ||
    (Number.isFinite(Number(c.value)) &&
      (c.op !== 'between' ||
        (String(c.upper).trim() !== '' &&
          Number.isFinite(Number(c.upper)) &&
          Number(c.upper) >= Number(c.value)))))

function CustomRules({ analysis, categories, onApply, onUndo, undoAvailable }) {
  const [conditions, setConditions] = useState([newCondition()])
  const [logic, setLogic] = useState('all')
  const [scope, setScope] = useState('all')
  const [target, setTarget] = useState('Travel & Fuel')
  const [preview, setPreview] = useState(null)
  const [selected, setSelected] = useState({})
  const [notice, setNotice] = useState('')

  const invalidate = () => {
    setPreview(null)
    setNotice('')
  }
  const updateCondition = (index, patch) => {
    setConditions(old => old.map((c, i) => i === index ? { ...c, ...patch } : c))
    invalidate()
  }
  const previewRule = () => {
    if (!conditions.every(validCondition)) {
      setNotice('Complete all conditions with valid values first.')
      setPreview(null)
      return
    }
    const rows = analysis.transactions.flatMap((t, index) => {
      if (scope === 'others' && normalizeCategory(t.category) !== 'Others') return []
      const results = conditions.map(c => matchesCondition(t, c))
      const matches = logic === 'all' ? results.every(Boolean) : results.some(Boolean)
      if (!matches || normalizeCategory(t.category) === target) return []
      return [{ index, narration: t.narration, amount: t.amount, category: t.category }]
    })
    setPreview({ rows, target })
    setSelected(Object.fromEntries(rows.map(r => [r.index, true])))
    setNotice(rows.length ? '' : 'No transactions need changing for this rule.')
  }
  const apply = () => {
    if (!preview) return
    const rows = preview.rows.filter(r => selected[r.index])
    if (!rows.length) return
    onApply(rows.map(r => ({
      index: r.index, from: r.category, to: preview.target
    })))
    setPreview(null)
    setNotice(`Applied to ${rows.length} transaction(s). You can undo this change.`)
  }
  const count = preview?.rows.filter(r => selected[r.index]).length || 0

  return (
    <div className="panel rules-panel">
      <div className="section-heading">
        <div><span className="step">03</span><h2>Custom classification rules</h2></div>
        <span className="muted">This analysis only</span>
      </div>
      <p className="helper">
        Build a rule, preview its matches, then choose which changes to apply.
        Rules are not saved for future uploads.
      </p>
      <div className="rule-controls">
        <label>Match conditions
          <select value={logic} onChange={e => { setLogic(e.target.value); invalidate() }}>
            <option value="all">All conditions (AND)</option>
            <option value="any">Any condition (OR)</option>
          </select>
        </label>
        <label>Apply to
          <select value={scope} onChange={e => { setScope(e.target.value); invalidate() }}>
            <option value="all">All matching categories</option>
            <option value="others">Only Others</option>
          </select>
        </label>
      </div>
      {conditions.map((c, index) => (
        <div className="rule-condition" key={index}>
          <select aria-label="Condition field" value={c.field}
            onChange={e => {
              const field = e.target.value
              updateCondition(index, {
                field, op: CONDITIONS[field][0][0],
                value: field === 'category' ? 'Others' : '', upper: ''
              })
            }}>
            <option value="category">Current category</option>
            <option value="narration">Narration</option>
            <option value="amount">Amount (absolute)</option>
          </select>
          <select aria-label="Condition operator" value={c.op}
            onChange={e => updateCondition(index, { op: e.target.value })}>
            {CONDITIONS[c.field].map(([value, label]) =>
              <option key={value} value={value}>{label}</option>)}
          </select>
          {c.field === 'category' ? (
            <select aria-label="Current category" value={c.value}
              onChange={e => updateCondition(index, { value: e.target.value })}>
              {categories.map(cat => <option key={cat}>{cat}</option>)}
            </select>
          ) : (
            <input aria-label="Condition value"
              type={c.field === 'amount' ? 'number' : 'text'}
              step="any" min={c.field === 'amount' ? 0 : undefined}
              placeholder={c.field === 'amount' ? 'Amount in ₹' : 'Text to match'}
              value={c.value}
              onChange={e => updateCondition(index, { value: e.target.value })} />
          )}
          {c.op === 'between' && (
            <input type="number" step="any" placeholder="Maximum"
              aria-label="Maximum amount" value={c.upper}
              onChange={e => updateCondition(index, { upper: e.target.value })} />
          )}
          {conditions.length > 1 && (
            <button className="delete-button" type="button" onClick={() => {
              setConditions(old => old.filter((_, i) => i !== index))
              invalidate()
            }}><Trash2 size={14} /> Remove</button>
          )}
        </div>
      ))}
      <button className="subtle" type="button" onClick={() => {
        setConditions(old => [...old, { field: 'narration', op: 'contains', value: '', upper: '' }])
        invalidate()
      }}><Plus size={15} /> Add condition</button>
      <div className="rule-controls">
        <label>Change category to
          <select value={target} onChange={e => { setTarget(e.target.value); invalidate() }}>
            {categories.map(cat => <option key={cat}>{cat}</option>)}
          </select>
        </label>
      </div>
      <div className="rule-actions">
        <button className="primary" onClick={previewRule}><Eye size={16} /> Preview matches</button>
        <button className="subtle" disabled={!undoAvailable} onClick={() => {
          onUndo()
          setPreview(null)
          setNotice('Last rule application undone.')
        }}><Undo2 size={16} /> Undo last rule</button>
      </div>
      {notice && <p className="helper">{notice}</p>}
      {preview && preview.rows.length > 0 && (
        <div className="rule-preview">
          <h3>Preview: {preview.rows.length} matching transactions</h3>
          <p className="helper">Uncheck any row you want to leave unchanged.</p>
          <label className="rule-check">
            <input type="checkbox" checked={count === preview.rows.length}
              onChange={e => setSelected(Object.fromEntries(
                preview.rows.map(r => [r.index, e.target.checked])
              ))} /> Select all
          </label>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Apply</th><th>Narration</th><th>Amount</th>
                <th>Current</th><th>New</th></tr></thead>
              <tbody>{preview.rows.map(r => (
                <tr key={r.index}>
                  <td><input type="checkbox" aria-label={`Select transaction ${r.index + 1}`}
                    checked={Boolean(selected[r.index])}
                    onChange={e => setSelected(old => ({ ...old, [r.index]: e.target.checked }))} /></td>
                  <td className="narration">{r.narration}</td>
                  <td>{money(Math.abs(r.amount))}</td>
                  <td>{r.category}</td><td>{preview.target}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
          <button className="primary" disabled={!count} onClick={apply}>
            Apply to {count} transaction(s)
          </button>
        </div>
      )}
    </div>
  )
}

export default function App() {
  const [password, setPassword] = useState(sessionStorage.getItem('finsyy_password') || '')
  const [authenticated, setAuthenticated] = useState(false)
  const [file, setFile] = useState(null)
  const [pdfPassword, setPdfPassword] = useState('')
  const [needsPdfPassword, setNeedsPdfPassword] = useState(false)
  const [analysis, setAnalysis] = useState(null)
  const [history, setHistory] = useState([])
  const [tab, setTab] = useState('analysis')
  const [month1, setMonth1] = useState('')
  const [month2, setMonth2] = useState('')
  const [comparison, setComparison] = useState(null)
  const [busy, setBusy] = useState(false)
  const [deletingMonth, setDeletingMonth] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [displayNames, setDisplayNames] = useState({})
  const [customModes, setCustomModes] = useState({})
  const [customCategories, setCustomCategories] = useState({})
  const [savedKeys, setSavedKeys] = useState([])
  const [savingMerchant, setSavingMerchant] = useState('')
  const [analysisGenerated, setAnalysisGenerated] = useState(false)
  const [ruleHistory, setRuleHistory] = useState([])
  const [analysisVersion, setAnalysisVersion] = useState(0)
  const analysisRequestId = useRef(0)

  const api = axios.create({ baseURL: API, headers: { 'X-App-Password': password } })
  const clearCurrentAnalysis = () => {
    analysisRequestId.current += 1
    setAnalysis(null)
    setAnalysisGenerated(false)
    setRuleHistory([])
    setAnalysisVersion(v => v + 1)
    setDisplayNames({})
    setCustomModes({})
    setCustomCategories({})
    setPdfPassword('')
    setNeedsPdfPassword(false)
    setMessage('')
    setError('')
    setBusy(false)
  }
  const loadHistory = async () => {
    const { data } = await api.get('/monthly-history')
    setHistory(data)
    setMonth1(data.at(-1)?.month || '')
    setMonth2(data.at(-2)?.month || data.at(-1)?.month || '')
  }
  const loadMerchantCategories = async () => {
    try {
      const { data } = await api.get('/merchant-categories')
      setSavedKeys((data.mappings || []).map(m => m.merchant_key))
    } catch { /* Optional refresh */ }
  }
  const login = async () => {
    setError('')
    try {
      await loadHistory()
      sessionStorage.setItem('finsyy_password', password)
      setAuthenticated(true)
      await loadMerchantCategories()
    } catch { setError('Password incorrect or the server is unavailable.') }
  }
  const analyze = async () => {
    if (!file) return
    const id = ++analysisRequestId.current
    setBusy(true)
    setError('')
    setMessage('')
    setAnalysis(null)
    setAnalysisGenerated(false)
    setRuleHistory([])
    setAnalysisVersion(v => v + 1)
    setDisplayNames({})
    setCustomModes({})
    setCustomCategories({})
    const isPdf = file.name.toLowerCase().endsWith('.pdf')
    try {
      const body = new FormData()
      body.append('file', file)
      if (isPdf && pdfPassword) body.append('pdf_password', pdfPassword)
      const { data } = await api.post('/analyze', body)
      if (id !== analysisRequestId.current) return
      setAnalysis(recalculateAnalysis(data))
      setNeedsPdfPassword(false)
      setMessage(`Analysis complete for ${data.month}. Review your transactions.`)
    } catch (e) {
      if (id !== analysisRequestId.current) return
      const detail = e.response?.data?.detail || 'Could not analyse this file.'
      if (isPdf && String(detail).toLowerCase().includes('password')) setNeedsPdfPassword(true)
      setError(String(detail))
    } finally {
      if (id === analysisRequestId.current) {
        setPdfPassword('')
        setBusy(false)
      }
    }
  }
  const updateTransaction = (index, updates) => {
    setAnalysisGenerated(false)
    setAnalysis(old => old && recalculateAnalysis({
      ...old, transactions: old.transactions.map((t, i) =>
        i === index ? { ...t, ...updates } : t)
    }))
  }
  const applyRule = changes => {
    const byIndex = new Map(changes.map(c => [c.index, c]))
    setAnalysis(old => recalculateAnalysis({
      ...old, transactions: old.transactions.map((t, i) =>
        byIndex.has(i) ? { ...t, category: byIndex.get(i).to } : t)
    }))
    setRuleHistory(old => [...old, changes])
    setCustomModes(old => {
      const next = { ...old }
      changes.forEach(c => { next[c.index] = false })
      return next
    })
    setAnalysisGenerated(false)
    setError('')
    setMessage(`Updated ${changes.length} transaction(s).`)
  }
  const undoRule = () => {
    const changes = ruleHistory.at(-1)
    if (!changes) return
    const byIndex = new Map(changes.map(c => [c.index, c]))
    setAnalysis(old => recalculateAnalysis({
      ...old, transactions: old.transactions.map((t, i) => {
        const change = byIndex.get(i)
        return change && t.category === change.to ? { ...t, category: change.from } : t
      })
    }))
    setRuleHistory(old => old.slice(0, -1))
    setAnalysisGenerated(false)
    setMessage('Last rule application undone. Subsequent different category edits are preserved.')
  }
  const saveMerchantCategory = async t => {
    const key = getMerchantKey(t).trim()
    const category = normalizeCategory(t.category)
    const name = getDisplayName(t).trim()
    if (!key || !name || category === 'Others') {
      setError('Enter a merchant name and a non-Others category.')
      return
    }
    setSavingMerchant(key)
    setError('')
    try {
      await api.post('/merchant-categories', {
        merchant_key: key, display_name: name, category
      })
      setSavedKeys(old => [...new Set([...old, key])])
      setMessage(`Saved ${name} as ${category} for future uploads.`)
    } catch (e) { setError(e.response?.data?.detail || 'Could not save merchant category.') }
    finally { setSavingMerchant('') }
  }
  const save = async (overwrite = false) => {
    if (!analysis || !analysisGenerated) return
    setBusy(true)
    setError('')
    try {
      const { transactions, ...summary } = analysis
      await api.post('/save-month', { ...summary, overwrite })
      setMessage(`Aggregated summary for ${analysis.month} saved.`)
      await loadHistory()
    } catch (e) {
      if (e.response?.status === 409 && !overwrite) {
        if (window.confirm(`Replace the existing summary for ${analysis.month}?`)) await save(true)
        else setMessage('Existing summary left unchanged.')
      } else setError(e.response?.data?.detail || 'Could not save this month.')
    } finally { setBusy(false) }
  }
  const deleteSavedMonth = async month => {
    if (!window.confirm(`Delete the summary for ${month}? Merchant mappings will be preserved.`)) return
    setDeletingMonth(month)
    setError('')
    try {
      await api.delete(`/month/${encodeURIComponent(month)}`)
      setComparison(null)
      await loadHistory()
      setMessage(`Deleted summary for ${month}.`)
    } catch (e) { setError(e.response?.data?.detail || 'Could not delete summary.') }
    finally { setDeletingMonth('') }
  }
  const compare = async () => {
    try {
      const { data } = await api.get('/compare', { params: { month1, month2 } })
      setComparison(data)
    } catch (e) { setError(e.response?.data?.detail || 'Could not compare months.') }
  }
  const categoryOptions = useMemo(() => [...new Set([
    ...DEFAULT_CATEGORIES,
    ...Object.keys(analysis?.category_totals || {}).map(normalizeCategory),
    ...(analysis?.transactions || []).map(t => normalizeCategory(t.category))
  ])], [analysis])
  const chartData = comparison?.categories || []

  if (!authenticated) return (
    <main className="login-wrap"><section className="login-card">
      <div className="brand-mark">✦</div><h1>FINSYY</h1>
      <p className="tagline">Analyze and Improve Your Relationship with Money.</p>
      <h2><LockKeyhole size={20} /> Private workspace</h2>
      <label>App password</label>
      <input type="password" value={password} onChange={e => setPassword(e.target.value)}
        onKeyDown={e => e.key === 'Enter' && login()} placeholder="Enter your FINSYY password" />
      <button onClick={login} disabled={!password}>Unlock FINSYY</button>
      {error && <p className="error">{error}</p>}
    </section></main>
  )

  return (
    <div className="shell">
      <header className="topbar">
        <div><div className="brand">✦ FINSYY</div>
          <div className="tagline">Smart money moves start here.</div></div>
        <div className="privacy"><LockKeyhole size={16} /> Private personal dashboard</div>
      </header>
      <nav className="tabs">
        <button className={tab === 'analysis' ? 'active' : ''} onClick={() => setTab('analysis')}>
          <Wallet size={17} /> Monthly Analysis
        </button>
        <button className={tab === 'comparison' ? 'active' : ''} onClick={() => {
          setTab('comparison'); loadHistory()
        }}><ChartNoAxesCombined size={17} /> Monthly Comparison</button>
      </nav>
      {message && <div className="notice">{message}</div>}
      {error && <div className="error notice">{error}</div>}
      {tab === 'analysis' && (
        <section>
          <div className="hero">
            <div><span className="eyebrow">YOUR FINANCES, UNDERSTOOD</span>
              <h1>Upload your<br /><em>bank statement.</em></h1>
              <p>Review every category. Understand where your money went.</p></div>
            <div className="hero-art"><FileCheck2 size={82} /><span>Monthly clarity<br />starts here</span></div>
          </div>
          <div className="panel upload-panel">
            <div className="section-heading"><div><span className="step">01</span><h2>Choose your statement</h2></div>
              <span className="muted">Excel · XLS / XLSX · PDF · Max 10 MB</span></div>
            <label className="dropzone"><Upload size={28} />
              <strong>{file ? file.name : 'Choose an Excel or PDF file'}</strong>
              <span>One month's statement at a time</span>
              <input type="file" accept=".xls,.xlsx,.pdf" onChange={e => {
                const selected = e.target.files?.[0] || null
                e.target.value = ''
                clearCurrentAnalysis(); setFile(selected)
              }} />
            </label>
            {file && <button className="subtle" onClick={() => {
              clearCurrentAnalysis(); setFile(null)
            }}>Clear uploaded statement</button>}
            {needsPdfPassword && <div className="pdf-password-field">
              <label htmlFor="pdf-password"><LockKeyhole size={16} /> PDF password</label>
              <input id="pdf-password" type="password" autoComplete="off"
                value={pdfPassword} onChange={e => setPdfPassword(e.target.value)} />
            </div>}
            <button className="primary" onClick={analyze} disabled={!file || busy}>
              {busy ? 'Working…' : 'Categorize Statement Data'}
            </button>
          </div>
          {analysis && <>
            <div className="section-title"><span className="eyebrow">MONTHLY SNAPSHOT</span>
              <h2>Executive financial summary <span>✦</span></h2><p>{analysis.month}</p></div>
            <div className="metric-grid">
              <article className="metric"><span>Highest individual transaction</span>
                <strong>{money(analysis.highest_transaction)}</strong><small>{analysis.highest_category}</small></article>
              <article className="metric"><span>Most expensive category</span>
                <strong>{analysis.most_expensive_category}</strong>
                <small>{money(analysis.most_expensive_category_amount)} spent</small></article>
            </div>
            <div className="panel">
              <div className="section-heading"><div><span className="step">02</span><h2>All spending categories</h2></div>
                <span className="muted">Debits only · Updates as you edit</span></div>
              <div className="category-list">
                {Object.entries(analysis.category_totals).map(([name, amount]) => (
                  <div className="category-row" key={name}><span>{name}</span>
                    <div className="bar-track"><i style={{
                      width: `${Math.max(3,
                        amount / Math.max(1, ...Object.values(analysis.category_totals)) * 100)}%`
                    }} /></div>
                    <strong>{money(amount)}</strong></div>
                ))}
              </div>
              {!Object.keys(analysis.category_totals).length && <p>No debit transactions detected.</p>}
            </div>
            <CustomRules key={analysisVersion} analysis={analysis} categories={categoryOptions}
              onApply={applyRule} onUndo={undoRule} undoAvailable={ruleHistory.length > 0} />
            <div className="panel">
              <div className="section-heading"><div><span className="step">04</span><h2>Transaction verification</h2></div>
                <span className="muted">{analysis.transactions.length} rows for review</span></div>
              <p className="helper">Edit any payee or category. Save for future only when you want a permanent merchant mapping.</p>
              <div className="table-wrap"><table className="verification-table">
                <thead><tr><th>Date</th><th>Transaction narration</th><th>Merchant / payee name</th>
                  <th>Assigned category</th><th>Amount</th><th>Future mapping</th></tr></thead>
                <tbody>{analysis.transactions.map((t, index) => {
                  const key = getMerchantKey(t)
                  const name = displayNames[index] ?? getDisplayName(t)
                  const category = normalizeCategory(t.category)
                  return <tr key={index}>
                    <td>{t.date}</td><td className="narration">{t.narration}</td>
                    <td><input className="merchant-input" value={name} onChange={e => {
                      const value = e.target.value
                      setDisplayNames(old => ({ ...old, [index]: value }))
                      updateTransaction(index, { display_name: value })
                    }} /></td>
                    <td><div className="category-editor">
                      <select value={customModes[index] ? '__custom__' : category} onChange={e => {
                        const value = e.target.value
                        setCustomModes(old => ({ ...old, [index]: value === '__custom__' }))
                        if (value === '__custom__') {
                          setCustomCategories(old => ({ ...old, [index]: '' }))
                          setAnalysisGenerated(false)
                        } else updateTransaction(index, { category: value })
                      }}>
                        {categoryOptions.map(cat => <option key={cat}>{cat}</option>)}
                        <option value="__custom__">+ Add custom category</option>
                      </select>
                      {customModes[index] && <input className="custom-category-input"
                        placeholder="Type category name" value={customCategories[index] || ''}
                        onChange={e => {
                          const value = e.target.value
                          setCustomCategories(old => ({ ...old, [index]: value }))
                          updateTransaction(index, { category: value.trim() || 'Others' })
                        }} />}
                    </div></td>
                    <td className={t.amount < 0 ? 'debit' : 'credit'}>
                      {money(Math.abs(t.amount))} {t.amount < 0 ? '↓' : '↑'}</td>
                    <td><button className={`mapping-button ${savedKeys.includes(key) ? 'mapping-saved' : ''}`}
                      disabled={savingMerchant === key || category === 'Others' || !name.trim()}
                      onClick={() => saveMerchantCategory({ ...t, display_name: name })}>
                      {savingMerchant === key ? 'Saving…' : savedKeys.includes(key) ?
                        <><CheckCircle2 size={14} /> Saved</> : <><Save size={14} /> Save for future</>}
                    </button></td>
                  </tr>
                })}</tbody>
              </table></div>
            </div>
            <div className="panel analysis-action">
              <h2>05. Finalize your analysis</h2>
              <p className="helper">Generate the updated analysis before saving your monthly summary.</p>
              <button className="primary" disabled={busy} onClick={() => {
                setAnalysis(old => recalculateAnalysis(old))
                setAnalysisGenerated(true)
                setMessage('Updated analysis generated successfully.')
                setError('')
              }}><ChartNoAxesCombined size={17} /> Generate Updated Analysis</button>
              {analysisGenerated && <p className="success-text"><CheckCircle2 size={16} /> Ready to save.</p>}
            </div>
            <div className="save-row">
              <div><strong>Reviewed your classifications?</strong>
                <p>Save only monthly aggregates. Transaction narrations are excluded.</p></div>
              <button className="primary" disabled={busy || !analysisGenerated} onClick={() => save()}>
                <Save size={16} /> Save {analysis.month} summary
              </button>
            </div>
          </>}
        </section>
      )}
      {tab === 'comparison' && <section>
        <div className="section-title"><span className="eyebrow">LOOK BACK, MOVE FORWARD</span>
          <h1>Monthly comparison</h1><p>Compare spending across saved months.</p></div>
        {history.length < 2 ? <div className="panel empty">Save at least two monthly summaries to compare.</div> : <>
          <div className="panel compare-controls">
            <label>First month<select value={month1} onChange={e => { setMonth1(e.target.value); setComparison(null) }}>
              {history.map(h => <option key={h.month}>{h.month}</option>)}</select></label>
            <label>Second month<select value={month2} onChange={e => { setMonth2(e.target.value); setComparison(null) }}>
              {history.map(h => <option key={h.month}>{h.month}</option>)}</select></label>
            <button className="primary" disabled={!month1 || !month2} onClick={compare}>Compare months</button>
          </div>
          {comparison && <div className="panel chart-panel"><h2>Category-wise spending</h2>
            <ResponsiveContainer width="100%" height={360}>
              <BarChart data={chartData} margin={{ top: 10, right: 20, left: 10, bottom: 70 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="category" angle={-30} textAnchor="end" interval={0} />
                <YAxis /><Tooltip formatter={v => money(v)} /><Legend />
                <Bar dataKey="month1_amount" name={month1} fill="#ff9a76" radius={[7, 7, 0, 0]} />
                <Bar dataKey="month2_amount" name={month2} fill="#a9b89a" radius={[7, 7, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
            <div className="table-wrap"><table><thead><tr><th>Category</th><th>{month1}</th><th>{month2}</th><th>Difference</th></tr></thead>
              <tbody>{chartData.map(row => <tr key={row.category}>
                <td>{normalizeCategory(row.category)}</td><td>{money(row.month1_amount)}</td>
                <td>{money(row.month2_amount)}</td><td>{money(row.month2_amount - row.month1_amount)}</td>
              </tr>)}</tbody></table></div>
          </div>}
        </>}
        <div className="panel">
          <div className="section-heading"><h2>Saved monthly summaries</h2>
            <button className="subtle" onClick={loadHistory}><RefreshCw size={15} /> Refresh</button></div>
          <div className="history-list">{history.map(h => <div className="history-entry" key={h.month}>
            <div className="history-details"><strong>{h.month}</strong>
              <span>Highest: {money(h.highest_transaction)} · {normalizeCategory(h.highest_category)}</span>
              <span>Largest category: {normalizeCategory(h.most_expensive_category)}</span></div>
            <button className="delete-button" disabled={Boolean(deletingMonth)} onClick={() => deleteSavedMonth(h.month)}>
              <Trash2 size={15} /> {deletingMonth === h.month ? 'Deleting…' : 'Delete'}</button>
          </div>)}</div>
          {!history.length && <p className="muted">No monthly summaries saved yet.</p>}
        </div>
      </section>}
      <footer><LockKeyhole size={14} /> FINSYY stores monthly aggregates and saved merchant mappings.
        Uploaded statements and transaction-level details are not stored in monthly history.</footer>
    </div>
  )
}
