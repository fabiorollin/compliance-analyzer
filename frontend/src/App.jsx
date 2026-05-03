import { useEffect, useState } from 'react'
import { motion } from 'framer-motion'

const SEVERITY_COLORS = {
  info:    { bg: 'bg-slate-500/10',    text: 'text-slate-300',    ring: 'border-slate-500/30' },
  warning: { bg: 'bg-amber-500/10',    text: 'text-amber-200',    ring: 'border-amber-400/30' },
  high:    { bg: 'bg-fuchsia-500/10',  text: 'text-fuchsia-200',  ring: 'border-fuchsia-400/30' },
  low:     { bg: 'bg-emerald-500/10',  text: 'text-emerald-200',  ring: 'border-emerald-400/30' },
  medium:  { bg: 'bg-amber-500/10',    text: 'text-amber-200',    ring: 'border-amber-400/30' },
}

function fmtTime(iso) {
  return new Date(iso).toLocaleString('en-US', {
    month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit'
  })
}

export default function App() {
  const [stats, setStats] = useState(null)
  const [events, setEvents] = useState([])
  const [analysis, setAnalysis] = useState(null)
  const [loading, setLoading] = useState(false)
  const [filter, setFilter] = useState({ severity: '', category: '' })

  // Initial load
  useEffect(() => {
    fetch('/api/stats').then(r => r.json()).then(setStats).catch(console.error)
  }, [])

  // Reload events when filter changes
  useEffect(() => {
    const params = new URLSearchParams()
    if (filter.severity) params.set('severity', filter.severity)
    if (filter.category) params.set('category', filter.category)
    params.set('limit', '50')
    fetch('/api/events?' + params).then(r => r.json()).then(d => setEvents(d.events)).catch(console.error)
  }, [filter])

  async function runAnalysis() {
    setLoading(true)
    setAnalysis(null)
    try {
      const res = await fetch('/api/analyze', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          severity_filter: filter.severity || null,
          category_filter: filter.category || null,
          max_events: 100,
        }),
      })
      setAnalysis(await res.json())
    } catch (e) {
      console.error(e)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen text-slate-200">
      {/* Header */}
      <header className="border-b border-white/10 bg-slate-950/80 backdrop-blur sticky top-0 z-10">
        <div className="mx-auto max-w-7xl px-6 py-5 flex items-center justify-between">
          <div>
            <h1 className="text-lg font-semibold text-white">Compliance Log Analyzer</h1>
            <p className="text-xs text-slate-400 mt-0.5">LLM-powered audit-log review · MiFID II · SOC 2 · SOX 404</p>
          </div>
          <a href="https://fabiorollin.com" className="text-xs text-slate-400 hover:text-white">← back to portfolio</a>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-6 py-10">
        {/* Stats strip */}
        {stats && (
          <motion.div
            initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }}
            className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5 mb-10"
          >
            <Stat label="Total events" value={stats.total_events.toLocaleString()} accent="indigo" />
            <Stat label="Unique users"  value={stats.unique_users}                accent="cyan" />
            <Stat label="High severity" value={stats.by_severity.high}            accent="fuchsia" />
            <Stat label="Warnings"      value={stats.by_severity.warning}         accent="amber" />
            <Stat label="Suspicious IP hits" value={stats.suspicious_ip_hits}     accent="red" />
          </motion.div>
        )}

        {/* Action bar */}
        <div className="mb-8 flex flex-wrap items-center gap-3">
          <button
            onClick={runAnalysis}
            disabled={loading}
            className="rounded-xl bg-indigo-500 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-400 disabled:opacity-50 disabled:cursor-wait transition"
          >
            {loading ? 'Analyzing audit log…' : '✨ Generate AI compliance summary'}
          </button>

          <select
            value={filter.severity}
            onChange={(e) => setFilter({ ...filter, severity: e.target.value })}
            className="rounded-xl border border-white/10 bg-slate-900 px-3 py-2.5 text-sm"
          >
            <option value="">All severities</option>
            <option value="info">Info</option>
            <option value="warning">Warning</option>
            <option value="high">High</option>
          </select>

          <select
            value={filter.category}
            onChange={(e) => setFilter({ ...filter, category: e.target.value })}
            className="rounded-xl border border-white/10 bg-slate-900 px-3 py-2.5 text-sm"
          >
            <option value="">All categories</option>
            <option value="authentication">Authentication</option>
            <option value="privileged-access">Privileged access</option>
            <option value="data-access">Data access</option>
            <option value="compliance-data">Compliance data</option>
            <option value="secrets">Secrets</option>
            <option value="authorization">Authorization</option>
          </select>
        </div>

        {/* Analysis panel */}
        {analysis && <AnalysisPanel analysis={analysis} />}

        {/* Events table */}
        <section className="rounded-2xl border border-white/10 bg-white/5 backdrop-blur">
          <div className="px-5 py-4 border-b border-white/10 flex items-center justify-between">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
              Audit events ({events.length} of {stats?.total_events ?? '…'})
            </h2>
            <span className="text-xs text-slate-500">most recent first</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-900/40 text-left text-xs uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-5 py-3">When</th>
                  <th className="px-5 py-3">Sev</th>
                  <th className="px-5 py-3">Action</th>
                  <th className="px-5 py-3">User</th>
                  <th className="px-5 py-3">Resource</th>
                  <th className="px-5 py-3">Source IP</th>
                  <th className="px-5 py-3">Reason</th>
                </tr>
              </thead>
              <tbody>
                {events.map((e, i) => {
                  const sev = SEVERITY_COLORS[e.severity] ?? SEVERITY_COLORS.info
                  return (
                    <tr key={i} className="border-t border-white/5 hover:bg-white/5">
                      <td className="px-5 py-3 text-xs text-slate-400 whitespace-nowrap">{fmtTime(e.timestamp)}</td>
                      <td className="px-5 py-3">
                        <span className={`inline-flex items-center rounded-md border ${sev.ring} ${sev.bg} ${sev.text} px-2 py-0.5 text-xs font-medium`}>
                          {e.severity}
                        </span>
                      </td>
                      <td className="px-5 py-3 text-slate-200 font-mono text-xs">{e.action}</td>
                      <td className="px-5 py-3">
                        <div className="text-slate-200">{e.user_name}</div>
                        <div className="text-xs text-slate-500">{e.user_team}</div>
                      </td>
                      <td className="px-5 py-3 text-xs text-slate-400 font-mono">{e.resource ?? '—'}</td>
                      <td className="px-5 py-3 text-xs font-mono text-slate-400">{e.source_ip}</td>
                      <td className="px-5 py-3 text-xs text-slate-400 max-w-xs truncate" title={e.reason ?? ''}>{e.reason ?? '—'}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </section>

        <footer className="mt-12 text-center text-xs text-slate-500">
          Built by <a className="text-slate-300 hover:text-white" href="https://fabiorollin.com">Fabio Rollin</a> · React + FastAPI + Anthropic Claude · Mock data, real architecture
        </footer>
      </main>
    </div>
  )
}

function Stat({ label, value, accent }) {
  const accents = {
    indigo:  'border-indigo-400/30 bg-indigo-500/5  text-indigo-200',
    cyan:    'border-cyan-400/30 bg-cyan-500/5      text-cyan-200',
    fuchsia: 'border-fuchsia-400/30 bg-fuchsia-500/5 text-fuchsia-200',
    amber:   'border-amber-400/30 bg-amber-500/5    text-amber-200',
    red:     'border-red-400/30 bg-red-500/5        text-red-200',
  }
  return (
    <div className={`rounded-2xl border ${accents[accent]} p-5 backdrop-blur`}>
      <div className="text-3xl font-semibold tabular-nums">{value}</div>
      <div className="mt-2 text-xs text-slate-300">{label}</div>
    </div>
  )
}

function AnalysisPanel({ analysis }) {
  const sevAccent = (s) => SEVERITY_COLORS[s] ?? SEVERITY_COLORS.info
  return (
    <motion.section
      initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }}
      className="mb-10 rounded-2xl border border-fuchsia-400/30 bg-gradient-to-br from-fuchsia-500/5 via-indigo-500/5 to-slate-900/40 p-6 backdrop-blur"
    >
      <div className="mb-4 flex items-center justify-between flex-wrap gap-2">
        <div>
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-fuchsia-300 mb-1">
            ✨ AI Compliance Summary
          </div>
          <div className="text-xs text-slate-500">
            Generated {new Date(analysis.generated_at).toLocaleString()} · model: <span className="font-mono">{analysis.model}</span> · {analysis.event_count_analyzed} events analyzed
          </div>
        </div>
      </div>

      <p className="text-base leading-7 text-slate-200 mb-6">{analysis.summary}</p>

      <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-3">Key findings</h3>
      <ul className="space-y-2 mb-6">
        {analysis.key_findings.map((f, i) => (
          <li key={i} className="flex gap-3 text-sm text-slate-300">
            <span className="text-fuchsia-400">▸</span>
            <span>{f}</span>
          </li>
        ))}
      </ul>

      <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-3">
        Anomalies flagged for review ({analysis.anomalies.length})
      </h3>
      <div className="space-y-3">
        {analysis.anomalies.map((a, i) => {
          const sev = sevAccent(a.severity)
          return (
            <div key={i} className={`rounded-xl border ${sev.ring} ${sev.bg} p-4`}>
              <div className="flex items-center justify-between mb-2">
                <h4 className="text-sm font-semibold text-white">{a.title}</h4>
                <span className={`inline-flex items-center rounded-md border ${sev.ring} ${sev.bg} ${sev.text} px-2 py-0.5 text-xs font-medium`}>
                  {a.severity}
                </span>
              </div>
              <p className="text-sm text-slate-300 leading-6">{a.description}</p>
            </div>
          )
        })}
      </div>
    </motion.section>
  )
}
