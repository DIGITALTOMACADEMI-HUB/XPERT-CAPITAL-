import { Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import { Spinner } from './components/ui'
import Account from './pages/Account'
import Admin from './pages/Admin'
import Analyses from './pages/Analyses'
import Analysis from './pages/Analysis'
import { Forgot, Login, Register } from './pages/Auth'
import Matches from './pages/Matches'
import Notifications from './pages/Notifications'
import { Contact, Settings } from './pages/Settings'
import { useApp } from './store'

export default function App() {
  const { ready, t } = useApp()
  if (!ready) return <div className="p-10"><Spinner /></div>
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Matches title={t('nav_home')} />} />
        <Route path="/today" element={<Matches title={t('nav_today')} />} />
        <Route path="/football" element={<Matches key="f" sport="football" title={t('nav_football')} />} />
        <Route path="/basketball" element={<Matches key="b" sport="basketball" title={t('nav_basketball')} />} />
        <Route path="/analyses" element={<Analyses />} />
        <Route path="/locked" element={<Matches key="l" onlyLocked title={t('nav_locked')} />} />
        <Route path="/match/:id" element={<Analysis />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/forgot" element={<Forgot />} />
        <Route path="/account" element={<Account />} />
        <Route path="/notifications" element={<Notifications />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="/contact" element={<Contact />} />
        <Route path="/admin" element={<Admin />} />
        <Route path="*" element={<Matches title={t('nav_home')} />} />
      </Routes>
    </Layout>
  )
}
