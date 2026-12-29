/**
 * What the Pi's Whistle reads: 16 kHz mono 16-bit WAV (VOICE.md §5). The browser records in
 * its own format (WebM/Opus in Chrome and Edge); it is decoded and resampled here, so the Pi
 * needs no ffmpeg. 5 seconds come to about 160 kB.
 */

export const SPEECH_RATE = 16_000

/** 16-bit PCM WAV from float samples in [-1, 1]. */
export function encodeWav(samples: Float32Array, rate = SPEECH_RATE): Blob {
  return new Blob([wavBytes(samples, rate)], { type: 'audio/wav' })
}

export function wavBytes(samples: Float32Array, rate = SPEECH_RATE): ArrayBuffer {
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2))
  const text = (at: number, s: string) =>
    [...s].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)))
  text(0, 'RIFF')
  view.setUint32(4, 36 + samples.length * 2, true)
  text(8, 'WAVE')
  text(12, 'fmt ')
  view.setUint32(16, 16, true) // fmt chunk size
  view.setUint16(20, 1, true) // PCM
  view.setUint16(22, 1, true) // mono
  view.setUint32(24, rate, true)
  view.setUint32(28, rate * 2, true) // bytes per second
  view.setUint16(32, 2, true) // bytes per frame
  view.setUint16(34, 16, true) // bits per sample
  text(36, 'data')
  view.setUint32(40, samples.length * 2, true)
  samples.forEach((s, i) => {
    const x = Math.max(-1, Math.min(1, s))
    view.setInt16(44 + i * 2, x < 0 ? x * 0x8000 : x * 0x7fff, true)
  })
  return view.buffer
}

/** A recording in any format the browser can play -> 16 kHz mono samples. */
export async function toSpeechSamples(recording: Blob): Promise<Float32Array> {
  const context = new AudioContext()
  let decoded: AudioBuffer
  try {
    decoded = await context.decodeAudioData(await recording.arrayBuffer())
  } finally {
    void context.close()
  }
  const length = Math.max(1, Math.ceil(decoded.duration * SPEECH_RATE))
  const offline = new OfflineAudioContext(1, length, SPEECH_RATE) // mixes down to mono
  const source = offline.createBufferSource()
  source.buffer = decoded
  source.connect(offline.destination)
  source.start()
  return (await offline.startRendering()).getChannelData(0)
}
