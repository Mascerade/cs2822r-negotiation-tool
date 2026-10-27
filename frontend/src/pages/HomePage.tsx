import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import { STAGES, type CaseListItem } from '../api/caseTypes'
import { AppShell } from '../components/AppShell/AppShell'
import { DropCanvas } from '../components/DropCanvas/DropCanvas'
import { formatDate } from '../lib/format'
import styles from './HomePage.module.scss'

function progress(c: CaseListItem): string {
  if (c.status === 'error') return 'Needs attention'
  if (c.status === 'analyzing') return 'Reading'
  if (c.stage === 'explore' && c.status !== 'explored' && c.status !== 'ready') return 'Exploring'
  return `Step ${STAGES.indexOf(c.stage) + 1} of 3`
}

export function HomePage() {
  const [cases, setCases] = useState<CaseListItem[]>([])
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const navigate = useNavigate()

  const load = () =>
    api
      .listCases()
      .then(setCases)
      .catch(() => setError("Can't reach the server."))

  useEffect(() => {
    load()
  }, [])

  const upload = async (files: File[]) => {
    setUploading(true)
    setError(null)
    try {
      const created = await api.createCase(files)
      navigate(`/cases/${created.id}`)
    } catch (e) {
      setError((e as Error).message)
      setUploading(false)
    }
  }

  const remove = async (id: string) => {
    try {
      await api.deleteCase(id)
      load()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  return (
    <AppShell>
      <div className={styles.home}>
        <h1 className={styles.home__title}>Prepare to negotiate.</h1>
        <p className={styles.home__lede}>Drop your materials. We'll handle the rest.</p>

        <DropCanvas busy={uploading} onFiles={upload} />
        {error && (
          <p className={styles.home__error} role="alert">
            {error}
          </p>
        )}

        {cases.length > 0 && (
          <ul className={styles.home__list} aria-label="Recent">
            {cases.map((c) => (
              <li key={c.id} className={styles.home__item}>
                <Link to={`/cases/${c.id}`} className={styles.home__link}>
                  <span className={styles['home__item-title']}>{c.title}</span>
                  <span className={styles['home__item-meta']}>
                    {progress(c)} · {formatDate(c.created_at)}
                  </span>
                </Link>
                <button type="button" className={styles.home__delete} aria-label={`Delete ${c.title}`} onClick={() => remove(c.id)}>
                  <svg viewBox="0 0 16 16" aria-hidden="true">
                    <path d="M3 4.5h10M6.5 4.5V3h3v1.5M4.5 4.5l.6 8.5h5.8l.6-8.5" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </AppShell>
  )
}
