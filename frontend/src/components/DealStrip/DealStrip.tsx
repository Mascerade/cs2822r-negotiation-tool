import type { DealStrip as DealStripData } from '../../api/caseTypes'
import styles from './DealStrip.module.scss'

interface Props {
  deal: DealStripData
  /** Predicted position to show (interpolated between before and after by the parent). */
  predicted: number
  predictedLabel: string
}

const pct = (v: number) => `${Math.max(0, Math.min(1, v)) * 100}%`

/** Where a deal is likely to land, between your ideal (left) and theirs (right). */
export function DealStrip({ deal, predicted, predictedLabel }: Props) {
  const [lo, hi] = deal.counterpart_band
  return (
    <div className={styles['deal-strip']}>
      <span className={styles['deal-strip__end']}>You</span>
      <div className={styles['deal-strip__track']}>
        <span className={styles['deal-strip__band']} style={{ left: pct(lo), width: pct(hi - lo) }} title={`Their likely walk-away: ${deal.counterpart_band_label}`} />
        <span className={styles['deal-strip__walkaway']} style={{ left: pct(deal.user_walkaway) }} title={`Your walk-away: ${deal.user_walkaway_label}`} />
        <span className={styles['deal-strip__dot']} style={{ left: pct(predicted) }} />
        <span className={styles['deal-strip__label']} style={{ left: pct(Math.min(0.8, Math.max(0.2, predicted))) }}>
          {predictedLabel}
        </span>
      </div>
      <span className={styles['deal-strip__end']}>Them</span>
    </div>
  )
}
