import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { api, setCsrf } from './api'
import { dict } from './i18n'

const Ctx = createContext(null)
export const useApp = () => useContext(Ctx)

const safeGet = (k) => { try { return localStorage.getItem(k) } catch { return null } }
const safeSet = (k, v) => { try { localStorage.setItem(k, v) } catch { /* stockage indisponible */ } }

export function AppProvider({ children }) {
  const [lang, setLangState] = useState(safeGet('xc_lang') || ((navigator.language || 'fr').startsWith('en') ? 'en' : 'fr'))
  const [theme, setThemeState] = useState(safeGet('xc_theme') || (window.matchMedia?.('(prefers-color-scheme: light)').matches ? 'light' : 'dark'))
  const [user, setUser] = useState(null)
  const [settings, setSettings] = useState({})
  const [isAdmin, setIsAdmin] = useState(false)
  const [ready, setReady] = useState(false)

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark')
    document.documentElement.lang = lang
  }, [theme, lang])

  const refresh = useCallback(async () => {
    const b = await api('/bootstrap')
    setCsrf(b.csrf)
    setUser(b.user)
    setSettings(b.settings)
    setIsAdmin(b.admin)
    setReady(true)
  }, [])

  useEffect(() => { refresh().catch(() => setReady(true)) }, [refresh])

  const value = useMemo(() => {
    const t = (key, vars) => {
      let s = dict[lang][key] ?? dict.fr[key] ?? key
      if (vars) Object.entries(vars).forEach(([k, v]) => { s = s.replace(`{${k}}`, v) })
      return s
    }
    const errMsg = (e) => t('err_' + (e?.code || 'server_error'))
    const fmt = (iso, withTime = true) => {
      if (!iso) return '—'
      return new Date(iso).toLocaleString(lang === 'fr' ? 'fr-FR' : 'en-GB', withTime ? { dateStyle: 'medium', timeStyle: 'short' } : { dateStyle: 'medium' })
    }
    const tr = (obj) => (obj && typeof obj === 'object' ? obj[lang] || obj.fr : obj)
    return {
      lang, theme, user, settings, isAdmin, ready, t, errMsg, fmt, tr, refresh, setUser, setIsAdmin, setSettings,
      setLang: (l) => { setLangState(l); safeSet('xc_lang', l) },
      toggleTheme: () => { const n = theme === 'dark' ? 'light' : 'dark'; setThemeState(n); safeSet('xc_theme', n) },
    }
  }, [lang, theme, user, settings, isAdmin, ready, refresh])

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}
