import { useEffect, useState } from 'react'
import { api } from '../api'
import MatchCard from '../components/MatchCard'
import { Spinner } from '../components/ui'
import { useApp } from '../store'

export default function Analyses() {
  const { t } = useApp()
  const [data, setData] = useState(null)
  useEffect(() => { api('/matches').then((d) => setData(d.matches.filter((m) => m.analyzed))).catch(() => setData([])) }, [])
  return (
    <div>
      <h1 className="mb-3 text-2xl font-extrabold">{t('available_title')}</h1>
      {!data && <Spinner />}
      {data && data.length === 0 && <p className="py-8 text-center opacity-70">{t('no_available')}</p>}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{data?.map((m) => <MatchCard key={m.id} m={m} />)}</div>
    </div>
  )
}
