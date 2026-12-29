import { useCallback, useEffect, useRef, useState } from 'react'
import { postAudio, type Transcript } from '../api/client'
import { encodeWav, SPEECH_RATE, toSpeechSamples } from './wav'

/** A recording stops by itself after this many seconds (VOICE.md §5). */
export const MAX_SECONDS = 15
const MIN_SAMPLES = 0.3 * SPEECH_RATE

export type VoiceState = 'idle' | 'starting' | 'recording' | 'working'

/**
 * Can this page use the microphone? Browsers allow it only on https pages and localhost:
 * 'insecure' is the Pi's http address without the browser setting in VOICE.md §8.
 */
export function voiceSupport(): 'ok' | 'insecure' | 'none' {
  if (window.isSecureContext === false) return 'insecure'
  return typeof navigator.mediaDevices?.getUserMedia === 'function' &&
    typeof MediaRecorder !== 'undefined'
    ? 'ok'
    : 'none'
}

export const INSECURE_HELP =
  'This browser only allows the microphone on secure pages. In Edge open ' +
  'edge://flags/#unsafely-treat-insecure-origin-as-secure (Chrome: chrome://flags/…), add ' +
  `${window.location.origin}, choose Enabled and restart the browser.`

function micError(err: unknown): string {
  const name = err instanceof DOMException ? err.name : ''
  if (name === 'NotAllowedError' || name === 'SecurityError')
    return 'The microphone is blocked. Allow it with the icon in the address bar, then try again.'
  if (name === 'NotFoundError') return 'No microphone was found on this computer.'
  if (name === 'NotReadableError') return 'The microphone is in use by another app.'
  return 'The microphone could not be started.'
}

function serverError(err: unknown): string {
  const message = err instanceof Error ? err.message : ''
  if (message === 'Not Found') return 'Voice needs the latest Elsa on the Pi (git pull, restart).'
  return message || 'The Pi could not write it down.'
}

/**
 * Record from the microphone, then have Whistle on the Pi write down what was said.
 * The text goes to `onText` (typed into the box, never sent); problems go to `onError`.
 */
export function useVoice({
  onText,
  onError,
}: {
  onText: (text: string) => void
  onError: (message: string) => void
}) {
  const [state, setState] = useState<VoiceState>('idle')
  const [secondsLeft, setSecondsLeft] = useState(MAX_SECONDS)
  const recorder = useRef<MediaRecorder | null>(null)
  const timer = useRef<number | undefined>(undefined)
  const cancelled = useRef(false)
  const mounted = useRef(true)
  const handlers = useRef({ onText, onError })
  handlers.current = { onText, onError }

  const release = useCallback(() => {
    window.clearInterval(timer.current)
    recorder.current?.stream.getTracks().forEach((t) => t.stop())
    recorder.current = null
  }, [])

  const stop = useCallback(() => {
    if (recorder.current?.state === 'recording') recorder.current.stop()
  }, [])

  const cancel = useCallback(() => {
    cancelled.current = true
    stop()
  }, [stop])

  async function transcribe(recording: Blob) {
    try {
      const samples = await toSpeechSamples(recording)
      if (samples.length < MIN_SAMPLES) {
        handlers.current.onError('That was too short. Tap the mic and speak, then tap it again.')
        return
      }
      const result = await postAudio<Transcript>('/api/voice/transcribe', encodeWav(samples))
      if (!mounted.current) return
      if (result.text) handlers.current.onText(result.text)
      else handlers.current.onError("I didn't hear anything. Try again a little closer.")
    } catch (err) {
      if (mounted.current)
        handlers.current.onError(
          err instanceof DOMException ? 'The recording could not be read.' : serverError(err),
        )
    } finally {
      if (mounted.current) setState('idle')
    }
  }

  const start = useCallback(async () => {
    if (recorder.current) return
    cancelled.current = false
    setState('starting')
    let stream: MediaStream
    try {
      // The browser's call-style noise suppression and echo cancellation made Whistle mishear
      // ("to morrow at night" for "tomorrow at 9" in the laptop test), so they are off.
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: false, noiseSuppression: false },
      })
    } catch (err) {
      setState('idle')
      handlers.current.onError(micError(err))
      return
    }
    if (!mounted.current) {
      stream.getTracks().forEach((t) => t.stop())
      return
    }
    const chunks: Blob[] = []
    const rec = new MediaRecorder(stream)
    recorder.current = rec
    rec.ondataavailable = (e) => e.data.size > 0 && chunks.push(e.data)
    rec.onstop = () => {
      release()
      if (cancelled.current || !mounted.current) {
        if (mounted.current) setState('idle')
        return
      }
      setState('working')
      void transcribe(new Blob(chunks, { type: rec.mimeType }))
    }
    const began = Date.now()
    setSecondsLeft(MAX_SECONDS)
    timer.current = window.setInterval(() => {
      const left = MAX_SECONDS - Math.floor((Date.now() - began) / 1000)
      setSecondsLeft(Math.max(0, left))
      if (left <= 0 && rec.state === 'recording') rec.stop()
    }, 250)
    rec.start()
    setState('recording')
  }, [release])

  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
      cancelled.current = true
      if (recorder.current?.state === 'recording') recorder.current.stop()
      release()
    }
  }, [release])

  return { state, secondsLeft, start, stop, cancel }
}
