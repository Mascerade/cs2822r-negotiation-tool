import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import type { CaseListItem } from '../api/caseTypes'
import { AppShell } from '../components/AppShell/AppShell'
import { DropCanvas } from '../components/DropCanvas/DropCanvas'
import { formatDate } from '../lib/format'
import styles from './HomePage.module.scss'

const STATUS: Record<CaseListItem['status'], string> = {
  analyzing: 'Reading',
  ready: 'Ready to explore',
  designing: 'Exploring',
  simulating: 'Exploring',
  synthesizing: 'Exploring',
  explored: 'Ready',
  error: 'Needs attention',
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
      .catch(() => setError("Couldn't reach the backend. Is it running on port 8000?"))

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
      <div className={styles['home']}>
        <header className={styles['home__hero']}>
          <h1 className={styles['home__title']}>Prepare for your negotiation.</h1>
          <p className={styles['home__lede']}>
            Drop in your materials. We'll play it out many ways, teach you what matters, and let you test your own
            moves.
          </p>
        </header>

        <DropCanvas busy={uploading} onFiles={upload} />
        {error && (
          <p className={styles['home__error']} role="alert">
            {error}
          </p>
        )}

        {cases.length > 0 && (
          <section className={styles['home__recent']} aria-labelledby="recent-title">
            <h2 id="recent-title" className={styles['home__recent-title']}>
              Recent
            </h2>
            <ul className={styles['home__list']}>
              {cases.map((c) => (
                <li key={c.id} className={styles['home__item']}>
                  <Link to={`/cases/${c.id}`} className={styles['home__link']}>
                    <span className={styles['home__item-title']}>{c.title}</span>
                    <span className={styles['home__item-meta']}>
                      {c.user_name && c.counterpart_name ? `${c.user_name} and ${c.counterpart_name} · ` : ''}
                      {formatDate(c.created_at)}
                    </span>
                  </Link>
                  <span className={styles['home__status']}>{STATUS[c.status]}</span>
                  <button
                    type="button"
                    className={styles['home__delete']}
                    aria-label={`Delete ${c.title}`}
                    onClick={() => remove(c.id)}
                  >
                    Delete
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </AppShell>
  )
}
