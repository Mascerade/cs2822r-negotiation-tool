import { useEffect, useMemo } from 'react'
import type { CaseDocument } from '../../api/caseTypes'
import { Sheet } from '../Sheet/Sheet'
import styles from './DocumentSheet.module.scss'

interface Props {
  doc: CaseDocument
  quote?: string | null
  ownerLabel: string
  onClose: () => void
}

/** Find the quote in the text, tolerating case and whitespace differences. */
function locate(text: string, quote: string): [number, number] | null {
  const norm = (s: string) => s.toLowerCase().replace(/[‘’]/g, "'").replace(/[“”]/g, '"')
  const hay = norm(text)
  const words = norm(quote).split(/\s+/).filter(Boolean)
  for (const n of [words.length, Math.min(8, words.length), Math.min(5, words.length)]) {
    if (n === 0) break
    const pattern = words
      .slice(0, n)
      .map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
      .join('\\s+')
    const match = new RegExp(pattern).exec(hay)
    if (match) return [match.index, match.index + match[0].length]
  }
  return null
}

export function DocumentSheet({ doc, quote, ownerLabel, onClose }: Props) {
  const span = useMemo(() => (quote ? locate(doc.text, quote) : null), [doc.text, quote])

  useEffect(() => {
    document.getElementById('doc-sheet-mark')?.scrollIntoView({ block: 'center' })
  }, [span])

  return (
    <Sheet title={doc.filename.replace(/\.(docx|pdf|txt|md)$/i, '')} subtitle={`${ownerLabel} · ${doc.word_count.toLocaleString()} words`} onClose={onClose}>
      {quote && !span && <p className={styles['document-sheet__missing']}>Quote not found in this document.</p>}
      <div className={styles['document-sheet__text']}>
        {span ? (
          <>
            {doc.text.slice(0, span[0])}
            <mark id="doc-sheet-mark" className={styles['document-sheet__mark']}>
              {doc.text.slice(span[0], span[1])}
            </mark>
            {doc.text.slice(span[1])}
          </>
        ) : (
          doc.text
        )}
      </div>
    </Sheet>
  )
}
