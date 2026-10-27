import { useRef, useState, type DragEvent } from 'react'
import { cx } from '../../lib/cx'
import styles from './DropCanvas.module.scss'

interface Props {
  busy: boolean
  onFiles: (files: File[]) => void
}

/** Read every file inside dropped folders, recursively. */
async function filesFromDrop(items: DataTransferItemList): Promise<File[]> {
  const entries = Array.from(items)
    .map((item) => item.webkitGetAsEntry?.())
    .filter((e): e is FileSystemEntry => !!e)
  const out: File[] = []
  const walk = async (entry: FileSystemEntry): Promise<void> => {
    if (entry.isFile) {
      out.push(await new Promise<File>((res, rej) => (entry as FileSystemFileEntry).file(res, rej)))
      return
    }
    const reader = (entry as FileSystemDirectoryEntry).createReader()
    // readEntries returns results in batches until an empty batch.
    for (;;) {
      const batch = await new Promise<FileSystemEntry[]>((res, rej) => reader.readEntries(res, rej))
      if (batch.length === 0) break
      await Promise.all(batch.map(walk))
    }
  }
  await Promise.all(entries.map(walk))
  return out
}

export function DropCanvas({ busy, onFiles }: Props) {
  const [over, setOver] = useState(false)
  const fileInput = useRef<HTMLInputElement>(null)
  const folderInput = useRef<HTMLInputElement>(null)

  const onDrop = async (e: DragEvent) => {
    e.preventDefault()
    setOver(false)
    if (busy) return
    const files = e.dataTransfer.items?.length ? await filesFromDrop(e.dataTransfer.items) : Array.from(e.dataTransfer.files)
    if (files.length) onFiles(files)
  }

  const pick = (input: HTMLInputElement | null) => {
    if (!input?.files?.length) return
    onFiles(Array.from(input.files))
    input.value = ''
  }

  return (
    <div
      className={cx(styles['drop-canvas'], over && styles['drop-canvas--over'], busy && styles['drop-canvas--busy'])}
      onDragOver={(e) => {
        e.preventDefault()
        setOver(true)
      }}
      onDragLeave={() => setOver(false)}
      onDrop={onDrop}
    >
      <span className={styles['drop-canvas__icon']} aria-hidden="true">
        {busy ? (
          <span className={styles['drop-canvas__spinner']} />
        ) : (
          <svg viewBox="0 0 24 24">
            <path d="M12 16V5M7.5 9.5 12 5l4.5 4.5M5 19h14" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        )}
      </span>
      <p className={styles['drop-canvas__title']}>{busy ? 'Uploading' : 'Drop files or a folder'}</p>
      <p className={styles['drop-canvas__actions']}>
        <button type="button" disabled={busy} onClick={() => fileInput.current?.click()}>
          Browse files
        </button>
        <span aria-hidden="true">·</span>
        <button type="button" disabled={busy} onClick={() => folderInput.current?.click()}>
          Browse folder
        </button>
        {import.meta.env.VITE_MOCK === '1' && (
          <>
            <span aria-hidden="true">·</span>
            <button type="button" disabled={busy} onClick={() => onFiles([])}>
              Use the demo case
            </button>
          </>
        )}
      </p>
      <input ref={fileInput} type="file" multiple accept=".pdf,.docx,.txt,.md" hidden onChange={() => pick(fileInput.current)} />
      <input ref={folderInput} type="file" multiple hidden onChange={() => pick(folderInput.current)} {...{ webkitdirectory: '' }} />
    </div>
  )
}
