import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, setCsrf } from '../api'
import { Field, Msg } from '../components/ui'
import { useApp } from '../store'

function Box({ title, children }) {
  return (
    <div className="mx-auto mt-6 max-w-md">
      <div className="card"><h1 className="mb-4 text-2xl font-extrabold">{title}</h1>{children}</div>
    </div>
  )
}

export function Login() {
  const { t, errMsg, setUser, refresh } = useApp()
  const nav = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setErr('')
    try {
      const r = await api('/auth/login', { method: 'POST', body: { email, password } })
      setCsrf(r.csrf); setUser(r.user); await refresh(); nav('/account')
    } catch (x) { setErr(errMsg(x)) } finally { setBusy(false) }
  }
  return (
    <Box title={t('login')}>
      <form onSubmit={submit}>
        <Msg>{err}</Msg>
        <Field label={t('email')}><input className="input" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="nom@gmail.com" required /></Field>
        <Field label={t('password')}><input className="input" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required /></Field>
        <button className="btn w-full" disabled={busy}>{t('login')}</button>
      </form>
      <div className="mt-3 flex justify-between text-sm">
        <Link className="underline" to="/forgot">{t('forgot')}</Link>
        <Link className="underline" to="/register">{t('register')}</Link>
      </div>
    </Box>
  )
}

export function Register() {
  const { t, errMsg } = useApp()
  const nav = useNavigate()
  const [step, setStep] = useState(1)
  const [f, setF] = useState({ email: '', password: '', confirm: '' })
  const [code, setCode] = useState('')
  const [err, setErr] = useState('')
  const [ok, setOk] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })

  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setErr('')
    try { await api('/auth/register', { method: 'POST', body: f }); setStep(2); setOk(t('code_sent', { email: f.email })) }
    catch (x) { setErr(errMsg(x)) } finally { setBusy(false) }
  }
  const verify = async (e) => {
    e.preventDefault(); setBusy(true); setErr('')
    try { await api('/auth/verify', { method: 'POST', body: { email: f.email, code } }); nav('/login', { replace: true }) }
    catch (x) { setErr(errMsg(x)) } finally { setBusy(false) }
  }
  const resend = async () => {
    setErr('')
    try { await api('/auth/resend', { method: 'POST', body: { email: f.email } }); setOk(t('code_sent', { email: f.email })) } catch (x) { setErr(errMsg(x)) }
  }

  if (step === 2) {
    return (
      <Box title={t('verify')}>
        <form onSubmit={verify}>
          <Msg kind="ok">{ok}</Msg><Msg>{err}</Msg>
          <Field label={t('code')}><input className="input text-center text-2xl tracking-widest" inputMode="numeric" maxLength={6} pattern="\d{6}" value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))} required /></Field>
          <button className="btn w-full" disabled={busy}>{t('verify')}</button>
        </form>
        <button className="btn-ghost mt-3 w-full" onClick={resend}>{t('resend')}</button>
      </Box>
    )
  }
  return (
    <Box title={t('register')}>
      <form onSubmit={submit}>
        <Msg>{err}</Msg>
        <Field label={t('email')}><input className="input" type="email" autoComplete="email" value={f.email} onChange={set('email')} placeholder="nom@gmail.com" required /></Field>
        <Field label={t('password')}><input className="input" type="password" autoComplete="new-password" minLength={8} value={f.password} onChange={set('password')} required /></Field>
        <Field label={t('confirm')}><input className="input" type="password" autoComplete="new-password" value={f.confirm} onChange={set('confirm')} required /></Field>
        <button className="btn w-full" disabled={busy}>{t('register')}</button>
      </form>
      <p className="mt-3 text-sm"><Link className="underline" to="/login">{t('login')}</Link></p>
    </Box>
  )
}

export function Forgot() {
  const { t, errMsg } = useApp()
  const nav = useNavigate()
  const [step, setStep] = useState(1)
  const [f, setF] = useState({ email: '', code: '', password: '', confirm: '' })
  const [err, setErr] = useState('')
  const [ok, setOk] = useState('')
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const send = async (e) => {
    e.preventDefault(); setErr('')
    try { await api('/auth/forgot', { method: 'POST', body: { email: f.email } }); setOk(t('forgot_sent')); setStep(2) } catch (x) { setErr(errMsg(x)) }
  }
  const reset = async (e) => {
    e.preventDefault(); setErr('')
    try { await api('/auth/reset', { method: 'POST', body: f }); nav('/login', { replace: true }) } catch (x) { setErr(errMsg(x)) }
  }
  return (
    <Box title={t('forgot')}>
      <Msg kind="ok">{ok}</Msg><Msg>{err}</Msg>
      {step === 1 ? (
        <form onSubmit={send}>
          <Field label={t('email')}><input className="input" type="email" value={f.email} onChange={set('email')} required /></Field>
          <button className="btn w-full">{t('send_code')}</button>
        </form>
      ) : (
        <form onSubmit={reset}>
          <Field label={t('code')}><input className="input" inputMode="numeric" maxLength={6} value={f.code} onChange={set('code')} required /></Field>
          <Field label={t('new_password')}><input className="input" type="password" minLength={8} value={f.password} onChange={set('password')} required /></Field>
          <Field label={t('confirm')}><input className="input" type="password" value={f.confirm} onChange={set('confirm')} required /></Field>
          <button className="btn w-full">{t('reset')}</button>
        </form>
      )}
    </Box>
  )
}
