import { useApp } from '../store'

export function Msg({ kind = 'error', children }) {
  if (!children) return null
  const c = kind === 'error' ? 'bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-200' : 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-200'
  return <div className={`mb-3 rounded-xl px-3 py-2 text-sm ${c}`} role="alert">{children}</div>
}

export function Field({ label, children }) {
  return (
    <label className="mb-3 block text-sm">
      <span className="mb-1 block font-medium">{label}</span>
      {children}
    </label>
  )
}

export function Spinner() {
  const { t } = useApp()
  return <p className="py-6 text-center opacity-70">{t('loading')}</p>
}

export function Bar({ label, value, color = 'bg-brand' }) {
  const pct = Math.round((value || 0) * 100)
  return (
    <div className="mb-2">
      <div className="mb-1 flex justify-between text-sm"><span>{label}</span><b>{pct}%</b></div>
      <div className="h-2 rounded-full bg-slate-200 dark:bg-navy-700"><div className={`h-2 rounded-full ${color}`} style={{ width: `${pct}%` }} /></div>
    </div>
  )
}

export function StatusBadge({ status }) {
  const { t } = useApp()
  const c = { live: 'bg-red-600 text-white', upcoming: 'bg-sky-600 text-white', finished: 'bg-slate-500 text-white', postponed: 'bg-amber-500 text-white' }[status] || 'bg-slate-400'
  return <span className={`badge ${c}`}>{t(status)}</span>
}
