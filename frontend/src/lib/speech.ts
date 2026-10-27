import { useCallback, useEffect, useRef, useState } from 'react'

// Minimal typing for the Web Speech API (not in the TS DOM lib).
interface SpeechRecognitionResultLike {
  0: { transcript: string }
  isFinal: boolean
}
interface SpeechRecognitionLike {
  continuous: boolean
  interimResults: boolean
  lang: string
  onresult: ((e: { resultIndex: number; results: ArrayLike<SpeechRecognitionResultLike> }) => void) | null
  onend: (() => void) | null
  onerror: (() => void) | null
  start: () => void
  stop: () => void
}
type Ctor = new () => SpeechRecognitionLike

function recognitionCtor(): Ctor | null {
  const w = window as unknown as { SpeechRecognition?: Ctor; webkitSpeechRecognition?: Ctor }
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null
}

/** Dictation through the browser's speech recognition. `supported` is false where it doesn't exist. */
export function useDictation(onText: (text: string) => void) {
  const [listening, setListening] = useState(false)
  const recognition = useRef<SpeechRecognitionLike | null>(null)
  const supported = recognitionCtor() !== null
  const callback = useRef(onText)
  useEffect(() => {
    callback.current = onText
  }, [onText])

  useEffect(() => () => recognition.current?.stop(), [])

  const toggle = useCallback(() => {
    if (listening) {
      recognition.current?.stop()
      return
    }
    const Recognition = recognitionCtor()
    if (!Recognition) return
    const r = new Recognition()
    r.continuous = true
    r.interimResults = false
    r.lang = navigator.language || 'en-US'
    r.onresult = (e) => {
      for (let i = e.resultIndex; i < e.results.length; i++) {
        if (e.results[i].isFinal) callback.current(e.results[i][0].transcript.trim())
      }
    }
    r.onend = () => setListening(false)
    r.onerror = () => setListening(false)
    recognition.current = r
    r.start()
    setListening(true)
  }, [listening])

  return { supported, listening, toggle }
}
