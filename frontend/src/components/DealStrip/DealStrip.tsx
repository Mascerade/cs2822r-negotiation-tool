import type { DealStrip as DealStripData } from '../../api/caseTypes'
import styles from './DealStrip.module.scss'

interface Props {
  deal: DealStripData
  /** Predicted position to show (interpolated between before and after by the parent). */
  predicted: number
  predictedLabel: string
}

const pct = (v: number) => `${Math.max(0, Math.min(1, v)) * 100}%`

/** Where the deal is likely to land, between your ideal (left) and theirs (right). */
export function DealStrip({ deal, predicted, predictedLabel }: Props) {
  const [lo, hi] = deal.counterpart_band
  return (
    <div className={styles['deal-strip']}>
      <div className={styles['deal-strip__ends']}>
        <span>Your ideal</span>
        <span>Their ideal</span>
      </div>
      <div className={styles['deal-strip__track']}>
        <span className={styles['deal-strip__band']} style={{ left: pct(lo), width: pct(hi - lo) }} title={deal.counterpart_band_label} />
        <span className={styles['deal-strip__walkaway']} style={{ left: pct(deal.user_walkaway) }} title={deal.user_walkaway_label} />
        <span className={styles['deal-strip__dot']} style={{ left: pct(predicted) }} />
      </div>
      <div className={styles['deal-strip__labels']}>
        <span className={styles['deal-strip__label']} style={{ left: pct(Math.min(0.75, Math.max(0.25, predicted))) }}>
          <strong>Likely deal</strong> {predictedLabel}
        </span>
      </div>
      <div className={styles['deal-strip__legend']}>
        <span>
          <i className={styles['deal-strip__key-walk']} /> Your walk-away: {deal.user_walkaway_label}
        </span>
        <span>
          <i className={styles['deal-strip__key-band']} /> Their likely walk-away: {deal.counterpart_band_label}
        </span>
      </div>
    </div>
  )
}
