import { useState } from 'react'
import { Link, NavLink, useNavigate } from 'react-router-dom'
import { api } from '../api'
import { useApp } from '../store'
import Logo from './Logo'

export default function Layout({ children }) {
  const { t, lang, setLang, theme, toggleTheme, user, setUser, isAdmin, refresh } = useApp()
  const [open, setOpen] = useState(false)
  const nav = useNavigate()
  const links = [
    ['/', t('nav_home'), true], ['/today', t('nav_today')], ['/football', t('nav_football')], ['/basketball', t('nav_basketball')],
    ['/analyses', t('nav_available')], ['/locked', t('nav_locked')],
    ...(user ? [['/account', t('nav_access')], ['/notifications', t('nav_notifications')]] : []),
    ['/settings', t('nav_settings')], ['/contact', t('nav_contact')],
  ]
  const cls = ({ isActive }) => `block rounded-lg px-3 py-2 text-sm font-medium ${isActive ? 'bg-brand text-white' : 'hover:bg-slate-200 dark:hover:bg-navy-700'}`
  const logout = async () => { await api('/auth/logout', { method: 'POST', body: {} }); setUser(null); await refresh(); nav('/') }

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 backdrop-blur dark:border-navy-700 dark:bg-navy-800/90">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-2 px-3 py-2">
          <Link to="/"><Logo /></Link>
          <div className="flex items-center gap-2">
            <button className="btn-ghost" onClick={() => setLang(lang === 'fr' ? 'en' : 'fr')} aria-label={t('language')}>{lang === 'fr' ? 'EN' : 'FR'}</button>
            <button className="btn-ghost" onClick={toggleTheme} aria-label={t('theme')}>{theme === 'dark' ? '☀️' : '🌙'}</button>
            <button className="btn-ghost lg:hidden" onClick={() => setOpen(!open)} aria-label={t('menu')}>☰</button>
          </div>
        </div>
        <nav className={`${open ? 'block' : 'hidden'} border-t border-slate-200 px-3 pb-3 dark:border-navy-700 lg:block`}>
          <div className="mx-auto flex max-w-6xl flex-col gap-1 pt-2 lg:flex-row lg:flex-wrap lg:items-center">
            {links.map(([to, label, end]) => (
              <NavLink key={to} to={to} end={end} className={cls} onClick={() => setOpen(false)}>{label}</NavLink>
            ))}
            <span className="flex-1" />
            {user ? (
              <>
                <NavLink to="/account" className={cls} onClick={() => setOpen(false)}>👤 {t('nav_account')}</NavLink>
                <button className="btn-ghost" onClick={logout}>{t('nav_logout')}</button>
              </>
            ) : (
              <>
                <NavLink to="/login" className={cls} onClick={() => setOpen(false)}>{t('nav_login')}</NavLink>
                <NavLink to="/register" className="btn" onClick={() => setOpen(false)}>{t('nav_register')}</NavLink>
              </>
            )}
            <NavLink to="/admin" className={cls} onClick={() => setOpen(false)}>🛡️ {isAdmin ? t('nav_admin') : ''}</NavLink>
          </div>
        </nav>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-3 py-4">{children}</main>
      <footer className="border-t border-slate-200 px-3 py-4 text-center text-xs opacity-80 dark:border-navy-700">
        <p>{t('disclaimer')}</p>
        <p className="mt-1">
          XPERT CAPITAL © {new Date().getFullYear()} · {t('rights')} ·{' '}
          <a className="underline" href="https://sportscore.com" target="_blank" rel="noopener noreferrer">SportScore</a> ·{' '}
          <a className="underline" href="https://www.api-football.com" target="_blank" rel="noopener noreferrer">API-Football</a> ·{' '}
          <a className="underline" href="https://basketlog-app.com" target="_blank" rel="noopener noreferrer">Basketlog</a>{' '}
          (<a className="underline" href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener noreferrer">CC BY 4.0</a>)
        </p>
      </footer>
    </div>
  )
}
