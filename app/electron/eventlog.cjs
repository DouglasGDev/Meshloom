const path = require('node:path')
const crypto = require('node:crypto')

class EventLog {
  constructor(filePath) {
    this.filePath = filePath
    this.db = null
    this.sequences = new Map()
    try {
      const { DatabaseSync } = require('node:sqlite')
      this.db = new DatabaseSync(filePath)
      this.db.exec(`
        PRAGMA journal_mode = WAL;
        CREATE TABLE IF NOT EXISTS sessions (
          id TEXT PRIMARY KEY,
          started_at INTEGER NOT NULL,
          ended_at INTEGER,
          provider TEXT,
          model TEXT,
          blender TEXT
        );
        CREATE TABLE IF NOT EXISTS events (
          session_id TEXT NOT NULL,
          seq INTEGER NOT NULL,
          ts INTEGER NOT NULL,
          type TEXT NOT NULL,
          payload TEXT NOT NULL,
          PRIMARY KEY (session_id, seq)
        );
      `)
      this.insertSession = this.db.prepare(
        'INSERT INTO sessions (id, started_at, provider, model, blender) VALUES (?, ?, ?, ?, ?)'
      )
      this.insertEvent = this.db.prepare(
        'INSERT INTO events (session_id, seq, ts, type, payload) VALUES (?, ?, ?, ?, ?)'
      )
      this.maxSeq = this.db.prepare(
        'SELECT COALESCE(MAX(seq), 0) AS max FROM events WHERE session_id = ?'
      )
      this.latest = this.db.prepare(
        'SELECT * FROM sessions ORDER BY started_at DESC LIMIT 1'
      )
      this.byId = this.db.prepare('SELECT * FROM sessions WHERE id = ?')
      this.sessionEvents = this.db.prepare(
        // Os últimos, na ordem em que aconteceram: conversa longa perde o começo, nunca o fim.
        'SELECT * FROM (SELECT * FROM events WHERE session_id = ? ORDER BY seq DESC LIMIT 4000) ORDER BY seq ASC'
      )
      this.touchSession = this.db.prepare(
        'UPDATE sessions SET ended_at = ?, model = ? WHERE id = ?'
      )
    } catch (error) {
      this.error = String(error && error.message ? error.message : error)
      this.db = null
    }
  }

  get available() {
    return this.db !== null
  }

  startSession({ provider, model, blender }) {
    if (!this.db) return null
    const id = 'ses_' + crypto.randomUUID().replace(/-/g, '').slice(0, 20)
    const now = Date.now()
    this.insertSession.run(id, now, provider || '', model || '', blender || '')
    this.sequences.set(id, 0)
    return { id, startedAt: now, provider, model, blender }
  }

  latestSession() {
    if (!this.db) return null
    const row = this.latest.get()
    if (!row) return null
    this.sequences.set(row.id, this.maxSeq.get(row.id).max)
    return {
      id: row.id,
      startedAt: row.started_at,
      endedAt: row.ended_at,
      provider: row.provider,
      model: row.model,
      blender: row.blender,
    }
  }

  openSession(id) {
    if (!this.db || !id) return null
    const row = this.byId.get(id)
    if (!row) return null
    this.sequences.set(row.id, this.maxSeq.get(row.id).max)
    return { id: row.id, startedAt: row.started_at, provider: row.provider, model: row.model, blender: row.blender }
  }

  append(sessionId, event) {
    if (!this.db || !sessionId) return
    try {
      let seq = this.sequences.get(sessionId) || 0
      seq += 1
      this.sequences.set(sessionId, seq)
      const payload = JSON.stringify(event)
      this.insertEvent.run(sessionId, seq, event.ts || Date.now(), event.type, payload)
    } catch (error) {
      this.error = String(error)
    }
  }

  events(sessionId) {
    if (!this.db) return []
    try {
      return this.sessionEvents
        .all(sessionId)
        .map((row) => {
          try {
            return JSON.parse(row.payload)
          } catch {
            return { type: 'error', ts: row.ts, data: { message: 'Evento corrompido.' } }
          }
        })
    } catch (error) {
      this.error = String(error)
      return []
    }
  }

  endSession(sessionId, model) {
    if (!this.db || !sessionId) return
    try {
      this.touchSession.run(Date.now(), model || '', sessionId)
    } catch {
      // Sessions are advisory metadata; a failed touch does not affect events.
    }
  }

  close() {
    if (this.db) {
      try {
        this.db.close()
      } catch {
        // Already closed.
      }
      this.db = null
    }
  }
}

module.exports = { EventLog, EVENT_DB_PATH: path.join('meshloom.db') }
