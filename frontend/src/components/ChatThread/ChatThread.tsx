import { useEffect, useLayoutEffect, useRef, type ReactNode } from 'react'
import type { StreamingMessage } from '../../api/useRun'
import type { EndReason, NegotiationAction, RoleKey, RoundCost, Run, TranscriptEntry } from '../../api/types'
import { cx } from '../../lib/cx'
import { formatUsd } from '../../lib/format'
import styles from './ChatThread.module.scss'

interface Props {
  run: Run
  streaming: StreamingMessage | null
  closedRounds: number[]
}

interface RoundGroup {
  round: number
  entries: TranscriptEntry[]
}

function groupByRound(transcript: TranscriptEntry[], streamingRound: number | null): RoundGroup[] {
  const groups: RoundGroup[] = []
  for (const entry of transcript) {
    const last = groups[groups.length - 1]
    if (last && last.round === entry.round) last.entries.push(entry)
    else groups.push({ round: entry.round, entries: [entry] })
  }
  if (streamingRound !== null && groups[groups.length - 1]?.round !== streamingRound) {
    groups.push({ round: streamingRound, entries: [] })
  }
  return groups
}

function Paragraphs({ text }: { text: string }) {
  const parts = text.split(/\n{2,}/).filter((p) => p.trim())
  return (
    <>
      {parts.map((p, i) => (
        <p key={i} className={styles['chat-thread__paragraph']}>
          {p}
        </p>
      ))}
    </>
  )
}

function ActionCard({ action, side, names }: { action: NegotiationAction; side: RoleKey; names: Record<RoleKey, string> }) {
  const other = names[side === 'a' ? 'b' : 'a']
  if (!action.valid) {
    const what = action.type === 'accept_deal' ? 'accept' : 'reject'
    return (
      <div className={cx(styles['chat-thread__action'], styles['chat-thread__action--void'])}>
        Tried to {what} a deal, but {other} had no formal proposal on the table.
      </div>
    )
  }
  if (action.type === 'propose_final_deal') {
    return (
      <div className={cx(styles['chat-thread__action'], styles['chat-thread__action--proposal'])}>
        <span className={styles['chat-thread__action-title']}>Final terms tabled</span>
        <p className={styles['chat-thread__terms']}>{action.deal_terms}</p>
      </div>
    )
  }
  const label = {
    accept_deal: `Accepted the terms from ${other}`,
    reject_deal: `Rejected the terms from ${other}`,
    walk_away: 'Walked away from the table',
  }[action.type]
  return (
    <div className={cx(styles['chat-thread__action'], styles[`chat-thread__action--${action.type}`])}>
      <span className={styles['chat-thread__action-title']}>{label}</span>
    </div>
  )
}

function Bubble({
  side,
  name,
  starred,
  children,
  streaming = false,
}: {
  side: RoleKey
  name: string
  starred: boolean
  children: ReactNode
  streaming?: boolean
}) {
  return (
    <article
      className={cx(
        styles['chat-thread__turn'],
        styles[`chat-thread__turn--${side}`],
        starred && styles['chat-thread__turn--starred'],
      )}
      aria-live={streaming ? 'off' : undefined}
    >
      <header className={styles['chat-thread__speaker']}>
        {starred && (
          <span className={styles['chat-thread__star']} aria-label="Your role">
            ★
          </span>
        )}
        {name}
      </header>
      {children}
    </article>
  )
}

const END_TEXT: Record<EndReason, string> = {
  agreement: 'Deal reached',
  walk_away: 'No deal: a side walked away',
  max_rounds: 'No deal: out of rounds',
  stopped: 'Stopped early',
  error: 'The session was interrupted',
}

function RoundCostLine({ cost, names }: { cost: RoundCost; names: Record<RoleKey, string> }) {
  return (
    <p className={styles['chat-thread__round-cost']}>
      <span>Round {cost.round} cost</span>
      <span className={styles['chat-thread__round-cost-part']}>
        {names.a} {formatUsd(cost.a_usd)}
      </span>
      <span className={styles['chat-thread__round-cost-part']}>
        {names.b} {formatUsd(cost.b_usd)}
      </span>
      <span className={styles['chat-thread__round-cost-total']}>{formatUsd(cost.cumulative_usd)} so far</span>
    </p>
  )
}

export function ChatThread({ run, streaming, closedRounds }: Props) {
  const { setup } = run
  const names: Record<RoleKey, string> = { a: setup.roles.a.name, b: setup.roles.b.name }
  const groups = groupByRound(run.transcript, streaming?.round ?? null)
  const endRef = useRef<HTMLDivElement>(null)
  const stickToBottom = useRef(true)

  useEffect(() => {
    const onScroll = () => {
      const distance = document.documentElement.scrollHeight - window.scrollY - window.innerHeight
      stickToBottom.current = distance < 160
    }
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  useLayoutEffect(() => {
    if (stickToBottom.current) endRef.current?.scrollIntoView({ block: 'end' })
  }, [run.transcript.length, streaming?.text, run.end_reason])

  const costFor = (round: number) =>
    closedRounds.includes(round) ? run.cost_summary.by_round.find((r) => r.round === round) : undefined

  // Turn references (T1, T2 ...) match the observer's citations; coach notes don't count.
  const turnNumbers = new Map<TranscriptEntry, number>()
  for (const entry of run.transcript) {
    if (entry.kind === 'message') turnNumbers.set(entry, turnNumbers.size + 1)
  }

  return (
    <div className={styles['chat-thread']}>
      {groups.length === 0 && (
        <p className={styles['chat-thread__waiting']}>{names[setup.opening_role]} is preparing an opening…</p>
      )}

      {groups.map((group) => {
        const cost = costFor(group.round)
        return (
          <section key={group.round} className={styles['chat-thread__round']} aria-label={`Round ${group.round}`}>
            <h3 className={styles['chat-thread__round-title']}>
              Round {group.round} <span className={styles['chat-thread__round-of']}>of {setup.max_rounds}</span>
            </h3>

            {group.entries.map((entry, i) => {
              if (entry.kind === 'coach_note') {
                return (
                  <aside key={`n-${i}`} className={styles['chat-thread__note']}>
                    <span className={styles['chat-thread__note-label']}>Your private note to {names[entry.role]}</span>
                    {entry.text}
                  </aside>
                )
              }
              return (
                <Bubble
                  key={`m-${i}`}
                  side={entry.role}
                  name={names[entry.role]}
                  starred={entry.role === setup.role_of_interest}
                >
                  <div className={styles['chat-thread__bubble']} data-turn={`T${turnNumbers.get(entry)}`}>
                    {entry.text ? <Paragraphs text={entry.text} /> : <p className={styles['chat-thread__silent']}>(no words)</p>}
                  </div>
                  {entry.action && <ActionCard action={entry.action} side={entry.role} names={names} />}
                </Bubble>
              )
            })}

            {streaming && streaming.round === group.round && (
              <Bubble
                side={streaming.role}
                name={names[streaming.role]}
                starred={streaming.role === setup.role_of_interest}
                streaming
              >
                <div
                  className={cx(
                    styles['chat-thread__bubble'],
                    streaming.text && styles['chat-thread__bubble--streaming'],
                  )}
                >
                  {streaming.text ? (
                    <Paragraphs text={streaming.text} />
                  ) : (
                    <span className={styles['chat-thread__typing']} aria-label={`${names[streaming.role]} is typing`}>
                      <span />
                      <span />
                      <span />
                    </span>
                  )}
                </div>
              </Bubble>
            )}

            {cost && <RoundCostLine cost={cost} names={names} />}
          </section>
        )
      })}

      {run.end_reason && (
        <div className={cx(styles['chat-thread__end'], styles[`chat-thread__end--${run.end_reason}`])} role="status">
          <span className={styles['chat-thread__end-title']}>{END_TEXT[run.end_reason]}</span>
          {run.agreement_terms && <p className={styles['chat-thread__terms']}>{run.agreement_terms}</p>}
        </div>
      )}
      <div ref={endRef} />
    </div>
  )
}
