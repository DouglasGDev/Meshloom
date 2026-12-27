// Toca a mixagem da cena junto com o espelho e corrige quando os dois se afastam.
import { useEffect, useRef } from 'react'

const DRIFT = 0.18

export function audioOffset(frame, info) {
  return (frame - info.frameStart) / info.fps
}

// Só pergunta pelo som quando a cena muda ou no play; se nada mudou, reaproveita o que já tem.
function fetchSound(s) {
  if (s.loading) return s.loading
  s.loading = window.meshloom
    .sceneSound(s.buffer ? s.info?.id : undefined)
    .then(async (result) => {
      if (!result) {
        s.buffer = null
        s.info = { id: '' }
        return
      }
      s.info = result
      s.context = s.context || new AudioContext()
      if (result.bytes) {
        const bytes = result.bytes
        s.buffer = await s.context.decodeAudioData(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength))
      }
      if (s.context.state === 'suspended') s.context.resume()
    })
    .catch(() => {
      s.buffer = null
    })
    .finally(() => {
      setTimeout(() => {
        s.loading = null
      }, 1500)
    })
  return s.loading
}

export function useSceneSound(playback, muted) {
  const ref = useRef({ context: null, buffer: null, info: null, node: null, startedAt: 0, offset: 0, loading: null })
  const playing = Boolean(playback?.playing) && !muted
  const frame = playback?.frame ?? 0
  const rev = playback?.rev ?? 0

  useEffect(() => {
    const s = ref.current
    const halt = () => {
      if (!s.node) return
      try {
        s.node.stop()
      } catch {
        // Já tinha acabado sozinho.
      }
      s.node = null
    }
    if (!playing) {
      halt()
      return undefined
    }
    let alive = true
    const start = () => {
      if (!alive || !s.buffer) return
      const at = audioOffset(frame, s.info)
      const now = s.offset + (s.context.currentTime - s.startedAt)
      if (s.node && Math.abs(now - at) < DRIFT) return
      halt()
      if (at < 0 || at >= s.buffer.duration) return
      const node = s.context.createBufferSource()
      node.buffer = s.buffer
      node.connect(s.context.destination)
      node.start(0, at)
      s.node = node
      s.startedAt = s.context.currentTime
      s.offset = at
    }
    if (s.node) {
      start()
      return () => {
        alive = false
      }
    }
    fetchSound(s).then(start)
    return () => {
      alive = false
    }
  }, [playing, frame])

  // Deixa o som pronto antes do play: mixar e decodificar leva um ou dois segundos.
  useEffect(() => {
    if (playing || !rev) return undefined
    const timer = setTimeout(() => fetchSound(ref.current), 900)
    return () => clearTimeout(timer)
  }, [rev, playing])

  useEffect(
    () => () => {
      const s = ref.current
      if (s.node) s.node.stop()
      if (s.context) s.context.close()
    },
    []
  )
}
