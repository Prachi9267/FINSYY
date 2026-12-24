
import { useMemo, useRef, useState } from 'react'
import axios from 'axios'
import {
  Upload,
  LockKeyhole,
  ChartNoAxesCombined,
  Wallet,
  RefreshCw,
  FileCheck2,
  Save,
  CheckCircle2
} from 'lucide-react'
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  Legend
} from 'recharts'

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'

const money = n =>
  `₹${Number(n || 0).toLocaleString('en-IN', {
    maximumFractionDigits: 2
  })}`

const DEFAULT_CATEGORIES = [
  'Unclassified',
  'Food & Dining',
  'Groceries',
  'Online Shopping',
  'Travel & Fuel',
  'Utilities',
  'Health',
  'Investments',
  'Rent',
  'Education',
  'Entertainment',
  'Personal Care',
  'Transfers',
  'Other'
]

const getMerchantKey = transaction =>
  transaction.merchant_key ||
  transaction.cleaned_narration ||
  transaction.narration ||
  ''

const getDisplayName = transaction =>
  transaction.display_name ||
  transaction.cleaned_narration ||
  transaction.narration ||
  'Unknown merchant'

const getBroadCategory = category => {
  const value = String(category || '').trim().toLowerCase()

  if (value === 'health') return 'Health'
  if (value === 'utilities') return 'Utilities'
  if (value === 'investments') return 'Investments'

  return 'Expenses'
}

const recalculateAnalysis = data => {
  if (!data) return data

  const transactions = data.transactions || []
  const debits = transactions.filter(t => Number(t.amount) < 0)

  const categoryTotals = {}

  debits.forEach(transaction => {
    const category = transaction.category || 'Unclassified'

    categoryTotals[category] =
      (categoryTotals[category] || 0) +
      Math.abs(Number(transaction.amount))
  })

  const broadCategoryTotals = {
    Health: 0,
    Expenses: 0,
    Utilities: 0,
    Investments: 0
  }

  Object.entries(categoryTotals).forEach(([category, amount]) => {
    const broadCategory = getBroadCategory(category)
    broadCategoryTotals[broadCategory] += amount
  })

  const highestTransaction = debits.reduce(
    (highest, transaction) => {
      const amount = Math.abs(Number(transaction.amount))

      return amount > highest.amount
        ? {
          amount,
          category: transaction.category || 'Unclassified'
        }
        : highest
    },
    { amount: 0, category: 'N/A' }
  )

  const sortedCategories = Object.entries(categoryTotals).sort(
    (a, b) => b[1] - a[1]
  )

  return {
    ...data,
    category_totals: categoryTotals,
    broad_category_totals: broadCategoryTotals,
    highest_transaction: highestTransaction.amount,
    highest_category: highestTransaction.category,
    most_expensive_category: sortedCategories[0]?.[0] || 'N/A',
    most_expensive_category_amount: sortedCategories[0]?.[1] || 0
  }
}

export default function App() {
  const [password, setPassword] = useState(
    sessionStorage.getItem('finsyy_password') || ''
  )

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
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  const [displayNames, setDisplayNames] = useState({})
  const [customModes, setCustomModes] = useState({})
  const [customCategories, setCustomCategories] = useState({})
  const [savedKeys, setSavedKeys] = useState([])
  const [savingMerchant, setSavingMerchant] = useState('')

  const [analysisGenerated, setAnalysisGenerated] = useState(false)

  // Every new upload or analysis gets a new ID.
  // An older request cannot overwrite a newer upload's results.
  const analysisRequestId = useRef(0)

  const api = axios.create({
    baseURL: API,
    headers: { 'X-App-Password': password }
  })

  const clearCurrentAnalysis = () => {
    // Invalidate any analysis request that is still running.
    analysisRequestId.current += 1

    setAnalysis(null)
    setAnalysisGenerated(false)

    setDisplayNames({})
    setCustomModes({})
    setCustomCategories({})

    setPdfPassword('')
    setNeedsPdfPassword(false)

    setMessage('')
    setError('')
    setBusy(false)
  }

  const clearUploadedStatement = () => {
    clearCurrentAnalysis()
    setFile(null)
  }

  const loadHistory = async () => {
    const { data } = await api.get('/monthly-history')
    setHistory(data)

    if (data.length) {
      setMonth1(data[data.length - 1].month)
      setMonth2(
        data.length > 1
          ? data[data.length - 2].month
          : data[data.length - 1].month
      )
    }
  }

  const loadMerchantCategories = async () => {
    try {
      const { data } = await api.get('/merchant-categories')

      setSavedKeys(
        (data.mappings || []).map(mapping => mapping.merchant_key)
      )
    } catch {
      // Category editing remains available if this optional refresh fails.
    }
  }

  const login = async () => {
    setError('')

    try {
      await api.get('/monthly-history')
      sessionStorage.setItem('finsyy_password', password)
      setAuthenticated(true)

      await loadHistory()
      await loadMerchantCategories()
    } catch {
      setError('Password incorrect or the FINSYY server is unavailable.')
    }
  }

  const analyze = async () => {
    // Capture the selected file at the start of this request.
    const selectedFile = file

    if (!selectedFile) {
      setError('Please select a statement before continuing.')
      return
    }

    // A unique ID identifies this particular analysis request.
    const requestId = ++analysisRequestId.current
    const selectedPdfPassword = pdfPassword

    setBusy(true)
    setError('')
    setMessage('')
    setAnalysis(null)
    setDisplayNames({})
    setCustomModes({})
    setCustomCategories({})
    setAnalysisGenerated(false)

    const isPdf = selectedFile.name.toLowerCase().endsWith('.pdf')

    try {
      const body = new FormData()
      body.append('file', selectedFile)

      if (isPdf && selectedPdfPassword) {
        body.append('pdf_password', selectedPdfPassword)
      }

      console.log('FINSYY ANALYSIS REQUEST:', {
        requestId,
        filename: selectedFile.name,
        size: selectedFile.size,
        lastModified: selectedFile.lastModified
      })

      const { data } = await api.post('/analyze', body)

      // Ignore this response if the user has selected another file
      // or started a newer analysis while this request was running.
      if (requestId !== analysisRequestId.current) {
        console.log('Ignoring outdated FINSYY response:', requestId)
        return
      }

      console.log('FINSYY ANALYSIS RESPONSE:', {
        requestId,
        month: data.month,
        transactionCount: data.transactions?.length || 0
      })

      setAnalysis(recalculateAnalysis(data))
      setNeedsPdfPassword(false)

      setMessage(
        `Analysis complete for ${data.month}. Review and edit transaction categories before saving.`
      )
    } catch (e) {
      // Do not show errors from an outdated request.
      if (requestId !== analysisRequestId.current) {
        return
      }

      const detail =
        e.response?.data?.detail || 'Could not analyse this file.'

      if (isPdf && detail.toLowerCase().includes('password')) {
        setNeedsPdfPassword(true)
      }

      setError(detail)
    } finally {
      // Only the latest request is allowed to change the busy state
      // or clear the temporary PDF password.
      if (requestId === analysisRequestId.current) {
        setPdfPassword('')
        setBusy(false)
      }
    }
  }

  const updateTransaction = (index, updates) => {
    setAnalysisGenerated(false)

    setAnalysis(previous => {
      if (!previous) return previous

      const transactions = previous.transactions.map((transaction, i) =>
        i === index
          ? { ...transaction, ...updates }
          : transaction
      )

      return recalculateAnalysis({
        ...previous,
        transactions
      })
    })
  }

  const updateCategory = (index, category) => {
    updateTransaction(index, { category })
  }

  const saveMerchantCategory = async transaction => {
    const merchantKey = getMerchantKey(transaction).trim()
    const category = String(transaction.category || '').trim()

    const displayName = String(
      transaction.display_name ||
      transaction.cleaned_narration ||
      transaction.narration ||
      ''
    ).trim()

    if (!merchantKey) {
      setError('This transaction does not have a valid merchant key.')
      return
    }

    if (!category || category === 'Unclassified') {
      setError('Please assign a category before saving this merchant.')
      return
    }

    if (!displayName) {
      setError('Please enter a merchant or payee name.')
      return
    }

    setSavingMerchant(merchantKey)
    setError('')
    setMessage('')

    try {
      await api.post('/merchant-categories', {
        merchant_key: merchantKey,
        display_name: displayName,
        category
      })

      setSavedKeys(previous =>
        previous.includes(merchantKey)
          ? previous
          : [...previous, merchantKey]
      )

      setMessage(
        `"${displayName}" has been saved as "${category}" for future uploads.`
      )
    } catch (e) {
      setError(
        e.response?.data?.detail ||
        `Could not save the category for ${displayName}.`
      )
    } finally {
      setSavingMerchant('')
    }
  }

  const save = async (overwrite = false) => {
    if (!analysis) return

    if (!analysisGenerated) {
      setError(
        'Please generate the updated analysis before saving monthly data.'
      )
      return
    }

    setBusy(true)
    setError('')

    try {
      const payload = {
        ...analysis,
        transactions: undefined,
        overwrite
      }

      await api.post('/save-month', payload)

      setMessage(
        `Aggregated summary for ${analysis.month} saved. Transaction details were not stored.`
      )

      await loadHistory()
    } catch (e) {
      if (e.response?.status === 409 && !overwrite) {
        if (
          window.confirm(
            `A summary for ${analysis.month} already exists. Replace it with this reviewed summary?`
          )
        ) {
          await save(true)
        } else {
          setMessage('Existing monthly summary was left unchanged.')
        }
      } else {
        setError(
          e.response?.data?.detail || 'Could not save this month.'
        )
      }
    } finally {
      setBusy(false)
    }
  }

  const compare = async () => {
    if (!month1 || !month2) return

    try {
      const { data } = await api.get('/compare', {
        params: { month1, month2 }
      })

      setComparison(data)
    } catch (e) {
      setError(
        e.response?.data?.detail || 'Could not compare these months.'
      )
    }
  }

  const chartData = useMemo(
    () => comparison?.categories || [],
    [comparison]
  )

  const categoryOptions = useMemo(() => {
    const existingCategories = Object.keys(
      analysis?.category_totals || {}
    )

    return [...new Set([
      ...DEFAULT_CATEGORIES,
      ...existingCategories
    ])]
  }, [analysis])

  if (!authenticated) {
    return (
      <main className="login-wrap">
        <section className="login-card">
          <div className="brand-mark">✦</div>
          <h1>FINSYY</h1>

          <p className="tagline">
            Analyze and Improve Your Relationship with Money.
          </p>

          <h2>
            <LockKeyhole size={20} /> Private workspace
          </h2>

          <label>App password</label>

          <input
            type="password"
            value={password}
            onChange={e => setPassword(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && login()}
            placeholder="Enter your FINSYY password"
          />

          <button onClick={login} disabled={!password}>
            Unlock FINSYY
          </button>

          {error && <p className="error">{error}</p>}
        </section>
      </main>
    )
  }

  return (
    <div className="shell">
      <header className="topbar">
        <div>
          <div className="brand">✦ FINSYY</div>
          <div className="tagline">Smart money moves start here.</div>
        </div>

        <div className="privacy">
          <LockKeyhole size={16} />
          Private personal dashboard
        </div>
      </header>

      <nav className="tabs">
        <button
          className={tab === 'analysis' ? 'active' : ''}
          onClick={() => setTab('analysis')}
        >
          <Wallet size={17} /> Monthly Analysis
        </button>

        <button
          className={tab === 'comparison' ? 'active' : ''}
          onClick={() => {
            setTab('comparison')
            loadHistory()
          }}
        >
          <ChartNoAxesCombined size={17} /> Monthly Comparison
        </button>
      </nav>

      {message && <div className="notice">{message}</div>}
      {error && <div className="error notice">{error}</div>}

      {tab === 'analysis' && (
        <section>
          <div className="hero">
            <div>
              <span className="eyebrow">YOUR FINANCES, UNDERSTOOD</span>

              <h1>
                Upload your
                <br />
                <em>bank statement.</em>
              </h1>

              <p>
                Review every category. Understand where your money went.
              </p>
            </div>

            <div className="hero-art">
              <FileCheck2 size={82} />
              <span>
                Monthly clarity
                <br />
                starts here
              </span>
            </div>
          </div>

          <div className="panel upload-panel">
            <div className="section-heading">
              <div>
                <span className="step">01</span>
                <h2>Choose your statement</h2>
              </div>

              <span className="muted">
                Excel · XLS / XLSX · PDF · Max 10 MB
              </span>
            </div>

            <label className="dropzone">
              <Upload size={28} />

              <strong>
                {file
                  ? file.name
                  : 'Choose an Excel or PDF file'}
              </strong>

              <span>One month's statement at a time</span>

              <input
                type="file"
                accept=".xls,.xlsx,.pdf"
                onChange={e => {
                  const input = e.target
                  const selectedFile = input.files?.[0] || null

                  // Reset the native input so the same file can be
                  // selected again later and still trigger onChange.
                  input.value = ''

                  // Invalidate any older request and clear old results.
                  clearCurrentAnalysis()

                  setFile(selectedFile)

                  if (selectedFile) {
                    console.log('FINSYY NEW FILE SELECTED:', {
                      name: selectedFile.name,
                      size: selectedFile.size,
                      lastModified: selectedFile.lastModified
                    })
                  }
                }}
              />
            </label>

            {file && (
              <button
                type="button"
                className="subtle"
                onClick={clearUploadedStatement}
              >
                Clear uploaded statement
              </button>
            )}

            {needsPdfPassword && (
              <div className="pdf-password-field">
                <label htmlFor="pdf-password">
                  <LockKeyhole size={16} />
                  This PDF is password-protected. Enter its password.
                </label>

                <input
                  id="pdf-password"
                  type="password"
                  value={pdfPassword}
                  onChange={e => setPdfPassword(e.target.value)}
                  placeholder="Enter PDF password"
                  autoComplete="off"
                />
              </div>
            )}

            <button
              className="primary"
              onClick={analyze}
              disabled={!file || busy}
            >
              {busy ? 'Working…' : 'Categorize Statement Data'}
            </button>
          </div>

          {analysis && (
            <>
              <div className="section-title">
                <span className="eyebrow">MONTHLY SNAPSHOT</span>

                <h2>
                  Executive financial summary <span>✦</span>
                </h2>

                <p>{analysis.month}</p>
              </div>

              <div className="metric-grid">
                <article className="metric">
                  <span>Highest individual transaction</span>
                  <strong>
                    {money(analysis.highest_transaction)}
                  </strong>
                  <small>{analysis.highest_category}</small>
                </article>

                <article className="metric">
                  <span>Most expensive category</span>
                  <strong>
                    {analysis.most_expensive_category}
                  </strong>
                  <small>
                    {money(analysis.most_expensive_category_amount)} spent
                  </small>
                </article>
              </div>

              <div className="panel">
                <div className="section-heading">
                  <div>
                    <span className="step">02</span>
                    <h2>All spending categories</h2>
                  </div>

                  <span className="muted">
                    Debits only · Updates as you edit
                  </span>
                </div>

                {Object.keys(analysis.category_totals || {}).length ? (
                  <div className="category-list">
                    {Object.entries(analysis.category_totals).map(
                      ([name, amount]) => (
                        <div className="category-row" key={name}>
                          <span>{name}</span>

                          <div className="bar-track">
                            <i
                              style={{
                                width: `${Math.max(
                                  3,
                                  amount /
                                  Math.max(
                                    ...Object.values(
                                      analysis.category_totals
                                    )
                                  ) *
                                  100
                                )}%`
                              }}
                            />
                          </div>

                          <strong>{money(amount)}</strong>
                        </div>
                      )
                    )}
                  </div>
                ) : (
                  <p>No debit transactions were detected.</p>
                )}
              </div>

              <div className="panel">
                <div className="section-heading">
                  <div>
                    <span className="step">03</span>
                    <h2>Broad category summary</h2>
                  </div>

                  <span className="muted">Monthly roll-up</span>
                </div>

                <div className="broad-grid">
                  {['Health', 'Expenses', 'Utilities', 'Investments'].map(
                    category => (
                      <div className="broad-card" key={category}>
                        <span>{category}</span>

                        <strong>
                          {money(
                            analysis.broad_category_totals?.[category] || 0
                          )}
                        </strong>
                      </div>
                    )
                  )}
                </div>
              </div>

              <div className="panel">
                <div className="section-heading">
                  <div>
                    <span className="step">04</span>
                    <h2>Transaction verification</h2>
                  </div>

                  <span className="muted">
                    {analysis.transactions.length} rows for review
                  </span>
                </div>

                <p className="helper">
                  Edit the payee name or category for any transaction.
                  Use "Save for future" to remember the category for the
                  same merchant narration in later uploads. These
                  transaction details are not stored in monthly history.
                </p>

                <div className="table-wrap">
                  <table className="verification-table">
                    <thead>
                      <tr>
                        <th>Date</th>
                        <th>Transaction narration</th>
                        <th>Merchant / payee name</th>
                        <th>Assigned category</th>
                        <th>Amount</th>
                        <th>Future mapping</th>
                      </tr>
                    </thead>

                    <tbody>
                      {analysis.transactions.map((transaction, index) => {
                        const merchantKey = getMerchantKey(transaction)

                        const displayName =
                          displayNames[index] ??
                          getDisplayName(transaction)

                        const isCustom = Boolean(customModes[index])
                        const isSaved = savedKeys.includes(merchantKey)

                        return (
                          <tr key={`${merchantKey}-${index}`}>
                            <td>{transaction.date}</td>

                            <td className="narration">
                              {transaction.narration}
                            </td>

                            <td>
                              <input
                                className="merchant-input"
                                value={displayName}
                                onChange={e => {
                                  const value = e.target.value

                                  setDisplayNames(previous => ({
                                    ...previous,
                                    [index]: value
                                  }))

                                  updateTransaction(index, {
                                    display_name: value
                                  })
                                }}
                                placeholder="Enter merchant name"
                              />
                            </td>

                            <td>
                              <div className="category-editor">
                                <select
                                  value={
                                    isCustom
                                      ? '__custom__'
                                      : transaction.category || 'Unclassified'
                                  }
                                  onChange={e => {
                                    const value = e.target.value

                                    if (value === '__custom__') {
                                      setCustomModes(previous => ({
                                        ...previous,
                                        [index]: true
                                      }))

                                      setCustomCategories(previous => ({
                                        ...previous,
                                        [index]: ''
                                      }))

                                      setAnalysisGenerated(false)
                                    } else {
                                      setCustomModes(previous => ({
                                        ...previous,
                                        [index]: false
                                      }))

                                      updateCategory(index, value)
                                    }
                                  }}
                                >
                                  {categoryOptions.map(category => (
                                    <option
                                      key={category}
                                      value={category}
                                    >
                                      {category}
                                    </option>
                                  ))}

                                  <option value="__custom__">
                                    + Add custom category
                                  </option>
                                </select>

                                {isCustom && (
                                  <input
                                    className="custom-category-input"
                                    value={customCategories[index] || ''}
                                    onChange={e => {
                                      const value = e.target.value

                                      setCustomCategories(previous => ({
                                        ...previous,
                                        [index]: value
                                      }))

                                      updateCategory(
                                        index,
                                        value.trim() || 'Unclassified'
                                      )
                                    }}
                                    placeholder="Type category name"
                                  />
                                )}
                              </div>
                            </td>

                            <td
                              className={
                                transaction.amount < 0
                                  ? 'debit'
                                  : 'credit'
                              }
                            >
                              {money(Math.abs(transaction.amount))}
                              {transaction.amount < 0 ? ' ↓' : ' ↑'}
                            </td>

                            <td>
                              <button
                                className={`mapping-button ${isSaved ? 'mapping-saved' : ''}`}
                                onClick={() =>
                                  saveMerchantCategory({
                                    ...transaction,
                                    display_name: displayName
                                  })
                                }
                                disabled={
                                  savingMerchant === merchantKey ||
                                  !transaction.category ||
                                  transaction.category === 'Unclassified' ||
                                  !displayName.trim()
                                }
                              >
                                {savingMerchant === merchantKey ? (
                                  'Saving…'
                                ) : isSaved ? (
                                  <>
                                    <CheckCircle2 size={14} />
                                    Saved
                                  </>
                                ) : (
                                  <>
                                    <Save size={14} />
                                    Save for future
                                  </>
                                )}
                              </button>
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="panel analysis-action">
                <div>
                  <h2>05. Finalize your analysis</h2>

                  <p className="helper">
                    Generate your final monthly analysis using all your
                    updated transaction classifications before saving.
                  </p>
                </div>

                <button
                  className="primary"
                  onClick={() => {
                    setAnalysis(previous =>
                      recalculateAnalysis(previous)
                    )

                    setAnalysisGenerated(true)

                    setMessage(
                      'Updated analysis generated successfully. You can now save your monthly data.'
                    )

                    setError('')
                  }}
                  disabled={busy}
                >
                  <ChartNoAxesCombined size={17} />
                  Generate Updated Analysis
                </button>

                {analysisGenerated && (
                  <p className="success-text">
                    <CheckCircle2 size={16} />
                    Updated analysis is ready to save.
                  </p>
                )}
              </div>

              <div className="save-row">
                <div>
                  <strong>Reviewed your classifications?</strong>

                  <p>
                    Save only monthly aggregates. Transaction narrations
                    are excluded.
                  </p>
                </div>

                <button
                  className="primary"
                  onClick={() => save(false)}
                  disabled={busy || !analysisGenerated}
                >
                  <Save size={16} />
                  Save {analysis.month} summary
                </button>
              </div>
            </>
          )}
        </section>
      )}

      {tab === 'comparison' && (
        <section>
          <div className="section-title">
            <span className="eyebrow">LOOK BACK, MOVE FORWARD</span>

            <h1>Monthly comparison</h1>

            <p>
              Compare spending category by category across saved months.
            </p>
          </div>

          {history.length < 2 ? (
            <div className="panel empty">
              Save at least two monthly summaries to compare your spending
              here.
            </div>
          ) : (
            <>
              <div className="panel compare-controls">
                <label>
                  First month

                  <select
                    value={month1}
                    onChange={e => setMonth1(e.target.value)}
                  >
                    {history.map(h => (
                      <option key={h.month}>{h.month}</option>
                    ))}
                  </select>
                </label>

                <label>
                  Second month

                  <select
                    value={month2}
                    onChange={e => setMonth2(e.target.value)}
                  >
                    {history.map(h => (
                      <option key={h.month}>{h.month}</option>
                    ))}
                  </select>
                </label>

                <button className="primary" onClick={compare}>
                  Compare months
                </button>
              </div>

              {comparison && (
                <div className="panel chart-panel">
                  <h2>Category-wise spending</h2>

                  <ResponsiveContainer width="100%" height={360}>
                    <BarChart
                      data={chartData}
                      margin={{
                        top: 10,
                        right: 20,
                        left: 10,
                        bottom: 70
                      }}
                    >
                      <CartesianGrid
                        strokeDasharray="3 3"
                        vertical={false}
                      />

                      <XAxis
                        dataKey="category"
                        angle={-30}
                        textAnchor="end"
                        interval={0}
                      />

                      <YAxis />

                      <Tooltip formatter={v => money(v)} />

                      <Legend />

                      <Bar
                        dataKey="month1_amount"
                        name={month1}
                        fill="#ff9a76"
                        radius={[7, 7, 0, 0]}
                      />

                      <Bar
                        dataKey="month2_amount"
                        name={month2}
                        fill="#a9b89a"
                        radius={[7, 7, 0, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>

                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th>Category</th>
                          <th>{month1}</th>
                          <th>{month2}</th>
                          <th>Difference</th>
                        </tr>
                      </thead>

                      <tbody>
                        {chartData.map(row => (
                          <tr key={row.category}>
                            <td>{row.category}</td>
                            <td>{money(row.month1_amount)}</td>
                            <td>{money(row.month2_amount)}</td>

                            <td>
                              {money(
                                row.month2_amount - row.month1_amount
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </>
          )}

          <div className="panel">
            <div className="section-heading">
              <h2>Saved monthly summaries</h2>

              <button className="subtle" onClick={loadHistory}>
                <RefreshCw size={15} /> Refresh
              </button>
            </div>

            {history.length ? (
              <div className="history-list">
                {history.map(h => (
                  <div key={h.month}>
                    <strong>{h.month}</strong>

                    <span>
                      Highest: {money(h.highest_transaction)} ·{' '}
                      {h.highest_category}
                    </span>

                    <span>
                      Largest category: {h.most_expensive_category}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="muted">No monthly summaries saved yet.</p>
            )}
          </div>
        </section>
      )}

      <footer>
        <LockKeyhole size={14} />
        FINSYY stores monthly aggregates and saved merchant-category
        mappings. Uploaded statements and transaction-level details
        are not stored in monthly history.
      </footer>
    </div>
  )
}
