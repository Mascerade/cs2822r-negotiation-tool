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
      <svg className={styles['drop-canvas__icon']} viewBox="0 0 48 48" aria-hidden="true">
        <path
          d="M14 30v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6M24 10v20M16 18l8-8 8 8"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      <p className={styles['drop-canvas__title']}>{busy ? 'Uploading…' : 'Drop everything you have'}</p>
      <p className={styles['drop-canvas__hint']}>
        Briefs, background, news, chats. Whole folders work. PDF, Word, text or Markdown.
      </p>
      <div className={styles['drop-canvas__actions']}>
        <button type="button" className={styles['drop-canvas__pick']} disabled={busy} onClick={() => fileInput.current?.click()}>
          Choose files
        </button>
        <button type="button" className={styles['drop-canvas__pick']} disabled={busy} onClick={() => folderInput.current?.click()}>
          Choose a folder
        </button>
      </div>
      <input
        ref={fileInput}
        type="file"
        multiple
        accept=".pdf,.docx,.txt,.md"
        hidden
        onChange={() => pick(fileInput.current)}
      />
      <input
        ref={folderInput}
        type="file"
        multiple
        hidden
        onChange={() => pick(folderInput.current)}
        {...{ webkitdirectory: '' }}
      />
    </div>
  )
}
