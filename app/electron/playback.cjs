'use strict'

// Scrubbing produces one event per pointer move; Blender only ever needs the
// newest frame, so a call in flight swallows the ones that arrive after it.
function createSeekQueue(send) {
  let pending = null
  let running = false

  async function run() {
    running = true
    try {
      while (pending !== null) {
        const frame = pending
        pending = null
        await send(frame)
      }
      return { ok: true }
    } catch (error) {
      pending = null
      return { ok: false, error: String((error && error.message) || error) }
    } finally {
      running = false
    }
  }

  return {
    seek(frame) {
      pending = frame
      if (running) return Promise.resolve({ ok: true, coalesced: true })
      return run()
    },
    get pending() {
      return pending
    },
    get running() {
      return running
    },
  }
}

module.exports = { createSeekQueue }
