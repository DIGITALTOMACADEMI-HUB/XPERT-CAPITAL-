import { useApp } from '../store'

export function Contacts({ title }) {
  const { t, settings } = useApp()
  const wa = (settings.whatsapp || '').replace(/\D/g, '')
  const handle = (settings.telegram_contact || '').replace('@', '')
  const rows = [
    [`${t('telegram_channel')} 1`, settings.telegram1, settings.telegram1],
    [`${t('telegram_channel')} 2`, settings.telegram2, settings.telegram2],
    [t('whatsapp'), settings.whatsapp, wa && `https://wa.me/${wa}`],
    [t('telegram_contact'), settings.telegram_contact, handle && `https://t.me/${handle}`],
  ]
  return (
    <div className="card">
      <h2 className="h2">{title}</h2>
      <ul className="space-y-2 text-sm">
        {rows.map(([label, text, href]) => (
          <li key={label} className="flex flex-wrap justify-between gap-2"><b>{label}</b>
            {href ? <a className="break-all text-brand underline" href={href} target="_blank" rel="noopener noreferrer">{text}</a> : '—'}</li>
        ))}
      </ul>
    </div>
  )
}

export function Settings() {
  const { t, lang, setLang, theme, toggleTheme } = useApp()
  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <h1 className="text-2xl font-extrabold">{t('settings')}</h1>
      <div className="card flex flex-wrap items-center justify-between gap-3 text-sm">
        <span><b>{t('language')}</b></span>
        <div className="flex gap-2">
          <button className={lang === 'fr' ? 'btn' : 'btn-ghost'} onClick={() => setLang('fr')}>Français</button>
          <button className={lang === 'en' ? 'btn' : 'btn-ghost'} onClick={() => setLang('en')}>English</button>
        </div>
        <span><b>{t('theme')}</b></span>
        <button className="btn-ghost" onClick={toggleTheme}>{theme === 'dark' ? `☀️ ${t('light')}` : `🌙 ${t('dark')}`}</button>
      </div>
      <Contacts title={t('official_contacts')} />
    </div>
  )
}

export function Contact() {
  const { t } = useApp()
  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <h1 className="text-2xl font-extrabold">{t('contact')}</h1>
      <p className="text-sm">{t('contact_text')}</p>
      <Contacts title={t('official_contacts')} />
    </div>
  )
}
