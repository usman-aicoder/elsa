import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAskOpen } from '../ask'
import AskWidget from '../components/chat/AskWidget'
import { encodeWav, toSpeechSamples, wavBytes } from './wav'

// Decoding needs a real browser; the WAV maker itself runs for real.
vi.mock('./wav', async (original) => ({
  ...(await original<typeof import('./wav')>()),
  toSpeechSamples: vi.fn(async () => new Float32Array(16_000)),
}))

class FakeRecorder {
  static last: FakeRecorder | null = null
  state: RecordingState = 'inactive'
  mimeType = 'audio/webm'
  ondataavailable: ((e: { data: Blob }) => void) | null = null
  onstop: (() => void) | null = null
  stream: MediaStream
  constructor(stream: MediaStream) {
    this.stream = stream
    FakeRecorder.last = this
  }
  start() {
    this.state = 'recording'
  }
  stop() {
    this.state = 'inactive'
    this.ondataavailable?.({ data: new Blob(['sound']) })
    this.onstop?.()
  }
}

const trackStop = vi.fn()
const getUserMedia = vi.fn(async () => ({ getTracks: () => [{ stop: trackStop }] }))
const calls: { url: string; body?: BodyInit | null; type?: string }[] = []

function serve(transcribe: () => Response) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      const headers = (init?.headers ?? {}) as Record<string, string>
      calls.push({ url, body: init?.body, type: headers['Content-Type'] })
      if (url === '/api/voice/transcribe') return transcribe()
      if (url === '/api/food/wish') return new Response('null')
      return new Response('Answer from Qwen.')
    }),
  )
}
const heard = (text: string) => () => new Response(JSON.stringify({ text, seconds: 2, ms: 640 }))

function secure(value: boolean) {
  Object.defineProperty(window, 'isSecureContext', { value, configurable: true })
}

function openAsk() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <AskWidget />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  fireEvent.click(screen.getByRole('button', { name: 'Ask Elsa' }))
}

async function speak() {
  fireEvent.click(screen.getByRole('button', { name: 'Speak' }))
  await screen.findByRole('button', { name: 'Stop recording' })
}

beforeEach(() => {
  calls.length = 0
  localStorage.clear()
  act(() => setAskOpen(false))
  secure(true)
  vi.stubGlobal('MediaRecorder', FakeRecorder)
  Object.defineProperty(navigator, 'mediaDevices', {
    value: { getUserMedia },
    configurable: true,
  })
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
  getUserMedia.mockClear()
  trackStop.mockClear()
})

describe('encodeWav', () => {
  it('writes 16 kHz mono 16-bit PCM', () => {
    const view = new DataView(wavBytes(new Float32Array([0, 0.5, -1, 2])))
    const text = (at: number) =>
      String.fromCharCode(...new Uint8Array(view.buffer.slice(at, at + 4)))
    expect(encodeWav(new Float32Array(4)).type).toBe('audio/wav')
    expect(text(0)).toBe('RIFF')
    expect(text(8)).toBe('WAVE')
    expect(view.getUint16(20, true)).toBe(1) // PCM
    expect(view.getUint16(22, true)).toBe(1) // mono
    expect(view.getUint32(24, true)).toBe(16_000)
    expect(view.getUint16(34, true)).toBe(16)
    expect(view.getUint32(40, true)).toBe(8)
    expect([0, 1, 2, 3].map((i) => view.getInt16(44 + i * 2, true))).toEqual([
      0, 16383, -32768, 32767,
    ])
  })
})

describe('voice in the Ask bubble', () => {
  it('types what was heard into the box and sends nothing until Ask', async () => {
    serve(heard('Remind me tomorrow at 9 to call Sara'))
    openAsk()
    await speak()
    expect(screen.getByRole('status')).toHaveTextContent('Listening… 15 s left')
    fireEvent.click(screen.getByRole('button', { name: 'Stop recording' }))

    await waitFor(() =>
      expect(screen.getByLabelText('Question')).toHaveValue('Remind me tomorrow at 9 to call Sara'),
    )
    expect(screen.getByRole('status')).toHaveTextContent('Check the text, correct it if needed')
    expect(trackStop).toHaveBeenCalled() // the microphone is released
    expect(calls.map((c) => c.url)).toEqual(['/api/voice/transcribe'])
    expect(calls[0].type).toBe('audio/wav')
    expect(calls[0].body).toBeInstanceOf(Blob)
    expect(vi.mocked(toSpeechSamples)).toHaveBeenCalled()

    // I correct a word, then send it myself.
    fireEvent.change(screen.getByLabelText('Question'), {
      target: { value: 'Remind me tomorrow at 9 to call Sarah' },
    })
    expect(screen.queryByRole('status')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Ask' }))
    expect(await screen.findByText('Remind me tomorrow at 9 to call Sarah')).toBeInTheDocument()
  })

  it('adds to text that is already typed', async () => {
    serve(heard('on Friday'))
    openAsk()
    fireEvent.change(screen.getByLabelText('Question'), { target: { value: 'What is on  ' } })
    await speak()
    fireEvent.click(screen.getByRole('button', { name: 'Stop recording' }))
    await waitFor(() =>
      expect(screen.getByLabelText('Question')).toHaveValue('What is on on Friday'),
    )
  })

  it('Esc stops listening without sending or closing the chat', async () => {
    serve(heard('never sent'))
    openAsk()
    await speak()
    fireEvent.keyDown(screen.getByRole('dialog', { name: 'Ask Elsa' }), { key: 'Escape' })
    await screen.findByRole('button', { name: 'Speak' })
    expect(screen.getByRole('dialog', { name: 'Ask Elsa' })).toBeInTheDocument()
    expect(calls).toEqual([])
    expect(screen.getByLabelText('Question')).toHaveValue('')
  })

  it('stops by itself after 15 seconds', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    serve(heard('long story'))
    openAsk()
    await speak()
    await act(async () => {
      vi.advanceTimersByTime(15_500)
    })
    await waitFor(() => expect(screen.getByLabelText('Question')).toHaveValue('long story'))
  })

  it('says why when the microphone is blocked', async () => {
    getUserMedia.mockRejectedValueOnce(new DOMException('denied', 'NotAllowedError'))
    serve(heard(''))
    openAsk()
    fireEvent.click(screen.getByRole('button', { name: 'Speak' }))
    expect(await screen.findByRole('status')).toHaveTextContent('The microphone is blocked')
  })

  it('shows the Pi’s reason when voice is not ready, and silence as not heard', async () => {
    serve(
      () =>
        new Response(
          JSON.stringify({ detail: "Voice isn't ready on the Pi (Whistle is loading)." }),
          {
            status: 503,
          },
        ),
    )
    openAsk()
    await speak()
    fireEvent.click(screen.getByRole('button', { name: 'Stop recording' }))
    expect(await screen.findByText(/Voice isn't ready on the Pi/)).toBeInTheDocument()

    serve(heard(''))
    await speak()
    fireEvent.click(screen.getByRole('button', { name: 'Stop recording' }))
    expect(await screen.findByText(/I didn't hear anything/)).toBeInTheDocument()
  })

  it('on an http page, explains the Edge setting instead of recording', async () => {
    secure(false)
    serve(heard(''))
    openAsk()
    fireEvent.click(screen.getByRole('button', { name: 'Speak' }))
    expect(screen.getByRole('status')).toHaveTextContent(
      'edge://flags/#unsafely-treat-insecure-origin-as-secure',
    )
    expect(getUserMedia).not.toHaveBeenCalled()
  })

  it('has no mic button when the browser cannot record at all', () => {
    Object.defineProperty(navigator, 'mediaDevices', { value: undefined, configurable: true })
    openAsk()
    expect(screen.queryByRole('button', { name: 'Speak' })).toBeNull()
  })
})
