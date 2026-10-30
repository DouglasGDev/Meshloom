import { DURATION, PLAN_ITEMS, TIMELINE } from './timeline.js'

const PACING = {
  instant: { label: 'Instantâneo', speed: 1.35 },
  normal: { label: '1×', speed: 1 },
  cinematic: { label: 'Cinemático', speed: 0.78 },
}

const TOOL_NAMES = [...new Set(TIMELINE.filter((e) => e.kind === 'toolStart').map((e) => e.name))]

const SYSTEM_EXCERPT = `# Meshloom — Senior 3D Modeling & Animation Agent

You are Meshloom, a senior 3D artist and technical director operating Blender live on the user's machine. The user watches your viewport while you work. Turn references and descriptions into clean, well-proportioned, animated 3D assets — and make every step legible.

You are not a chatbot. You are an operator at a desk, narrating your work to the person looking over your shoulder.

Prime directive: legibility over speed. A silent step is a failed step.

Runtime: Blender 4.5.3 · Scene: SN_Chair · Model: cloud-fast · Answer in pt-BR. Pacing: 1×. Safe mode: on.`

export const MATERIAL_LABELS = { boucle: 'bouclé', wood: 'nogueira', leather: 'couro' }

export const MATERIAL_COLORS = { bouclé: '#e8e1d5', nogueira: '#8a5738', couro: '#5c4a40' }

const MATERIAL_TARGETS = {
  boucle: ['SN_Seat', 'SN_Back', 'SN_Arm_L', 'SN_Arm_R'],
  wood: [
    'SN_Body',
    'SN_Leg_FL',
    'SN_Leg_FR',
    'SN_Leg_BL',
    'SN_Leg_BR',
    'SN_Drawer_Top',
    'SN_Drawer_Bottom',
    'SN_Drawer_Top_Front',
    'SN_Drawer_Bottom_Front',
  ],
  leather: ['SN_Handle_Top', 'SN_Handle_Bottom'],
}

const DEEPENING_KINDS = ['deepenBody', 'deepenSeat', 'moveBack', 'deepenDrawers', 'rebevelBody']

const estTokens = (text) => Math.max(1, Math.ceil(String(text).length / 4))

export function stamp(t) {
  const safe = Math.max(0, t)
  const m = Math.floor(safe / 60)
  const s = Math.floor(safe % 60)
  const d = Math.floor((safe % 1) * 10)
  return `${m}:${String(s).padStart(2, '0')}.${d}`
}

export function clock(t) {
  const safe = Math.max(0, Math.round(t))
  const m = Math.floor(safe / 60)
  const s = safe % 60
  return `${m}:${String(s).padStart(2, '0')}`
}

export class DemoEngine {
  constructor(scene) {
    this.scene = scene
    this.listeners = new Set()
    this.version = 0
    this.imageCache = new Map()
    this.chatSeq = 0
    this.feedSeq = 0
    this.uid = 0
    this.state = this.freshState()
    this.nextIndex = 0
    this.now = 0
    this.lastTick = performance.now()
    this.lastEmit = 0
    this.lastAnimEmit = 0
    this.startTimer = null
    this.toastTimer = null
    this.pendingGuidance = null
    this.disposed = false
    this.buildContext()
    this.tick = this.tick.bind(this)
    this.raf = requestAnimationFrame(this.tick)
  }

  freshState() {
    return {
      now: 0,
      duration: DURATION,
      playing: false,
      started: false,
      ended: false,
      paused: false,
      pacing: 'normal',
      status: { code: 'READY', label: 'Preparando palco', tone: 'idle', detail: 'inicializando a cena' },
      rev: 18,
      chat: [],
      feed: [],
      plan: {
        visible: false,
        items: PLAN_ITEMS.map((item) => ({
          ...item,
          status: 'waiting',
          note: '',
          startedAt: null,
          duration: null,
        })),
      },
      tree: null,
      activeTools: [],
      queue: [],
      captures: [],
      checkpoints: [],
      validations: [],
      frames: null,
      final: null,
      anim: { playing: false, frame: 1 },
      stats: { fps: 0, tris: 0 },
      grid: true,
      selected: null,
      camera: 'intro',
      annotation: '',
      mirrorOp: null,
      flash: 0,
      context: { blocks: [], total: 0, digest: '', prompt: '', tools: TOOL_NAMES, lastUser: '' },
      toast: null,
      exportInfo: null,
      exporting: false,
      hasCorrectionMessage: false,
      stage: null,
      branchAt: null,
      dims: { w: 0.74, d: 0.62, h: 0.84 },
      deep: false,
    }
  }

  subscribe(listener) {
    this.listeners.add(listener)
    return () => this.listeners.delete(listener)
  }

  emit() {
    this.version++
    for (const listener of this.listeners) listener()
  }

  start(delay = 0.7) {
    if (this.disposed) return
    this.state.started = true
    this.state.status = { code: 'READY', label: 'Pronto', tone: 'idle', detail: 'a cena está no palco' }
    clearTimeout(this.startTimer)
    this.startTimer = setTimeout(() => {
      if (this.disposed || this.state.playing) return
      this.state.playing = true
      this.state.paused = false
      this.lastTick = performance.now()
      this.emit()
    }, delay * 1000)
    this.emit()
  }

  tick(ts) {
    if (this.disposed) return
    this.raf = requestAnimationFrame(this.tick)
    if (!this.state.playing) {
      this.lastTick = ts
      return
    }
    const dt = Math.min(0.12, Math.max(0, (ts - this.lastTick) / 1000))
    this.lastTick = ts
    this.now = Math.min(DURATION, this.now + dt * PACING[this.state.pacing].speed)
    this.state.now = this.now
    this.applyDue(false)
    this.checkGuidance()
    if (this.now >= DURATION - 1e-4) {
      this.state.playing = false
      this.state.ended = true
      this.state.paused = false
      this.setStatus('READY', 'Sessão concluída', 'done', 'replay no fim · use reiniciar para rever')
      this.emit()
      return
    }
    if (ts - this.lastEmit > 85) {
      this.lastEmit = ts
      this.emit()
    }
  }

  applyDue(instant) {
    while (this.nextIndex < TIMELINE.length && TIMELINE[this.nextIndex].at <= this.now + 0.003) {
      const event = TIMELINE[this.nextIndex]
      this.nextIndex++
      this.applyEvent(event, instant)
    }
  }

  setStatus(code, label, tone, detail = '') {
    this.state.status = { code, label, tone, detail }
  }

  pushChat(item) {
    if (!item.id) item.id = `c${++this.chatSeq}`
    if (item.at == null) item.at = this.state.now
    this.state.chat.push(item)
    return item
  }

  pushFeed(channel, tag, text, at = this.state.now, tone = '') {
    this.state.feed.push({ id: `f${++this.feedSeq}`, channel, tag, text, at, tone })
    if (this.state.feed.length > 500) this.state.feed.shift()
  }

  applyEvent(ev, instant) {
    switch (ev.kind) {
      case 'session':
        this.state.started = true
        this.pushFeed('system', 'sessão', 'replay iniciado · Blender 4.5.3 simulado · pacing 1×', ev.at)
        break

      case 'user': {
        if (ev.scripted && this.state.hasCorrectionMessage) {
          this.pushFeed('system', 'sessão', 'correção já enviada pelo usuário · evento roteirizado ignorado', ev.at)
          break
        }
        this.pushChat({
          type: 'user',
          text: ev.text,
          image: ev.image,
          attachmentLabel: ev.attachmentLabel,
          at: ev.at,
        })
        this.pushFeed('llm', 'usuário', ev.text, ev.at)
        if (!instant) this.setStatus('THINKING', 'Elaborando próximo passo', 'think', 'lendo o pedido')
        break
      }

      case 'narration':
        this.pushChat({ type: 'narration', text: ev.text, at: ev.at })
        this.pushFeed('llm', 'agente', ev.text, ev.at)
        if (!instant) this.setStatus('THINKING', 'Elaborando próximo passo', 'think', 'narração do agente')
        break

      case 'brief':
        this.pushChat({ type: 'brief', ...ev, at: ev.at })
        this.pushFeed('llm', 'brief', 'brief de referência extraído · editável', ev.at)
        break

      case 'plan':
        this.state.plan.visible = true
        this.pushChat({ type: 'plan', at: ev.at })
        this.pushFeed('scene', 'plano', 'plano de 9 etapas publicado', ev.at)
        break

      case 'stage': {
        const changed = this.state.stage !== ev.key
        this.updatePlanStage(ev.key, ev.at)
        if (changed) {
          const item = this.state.plan.items.find((i) => i.id === ev.key)
          this.pushFeed('scene', 'plano', `etapa ativa: ${item?.label || ev.key}`, ev.at)
        }
        break
      }

      case 'toolStart': {
        const item = this.pushChat({
          type: 'tool',
          toolId: ev.toolId,
          name: ev.name,
          target: ev.target,
          args: ev.args,
          ms: ev.ms,
          status: 'running',
          progress: 0,
          progressTotal: ev.progressTotal || 0,
          at: ev.at,
        })
        this.state.activeTools.push(item)
        this.state.mirrorOp = { name: ev.name, target: ev.target, status: 'running' }
        this.pushFeed('tools', 'tool', `${ev.name} → ${ev.target}`, ev.at)
        if (!instant) this.setStatus('ACTING', `Executando ${ev.name}`, 'act', ev.target)
        break
      }

      case 'toolDone': {
        const card = this.state.chat.find((i) => i.type === 'tool' && i.toolId === ev.toolId)
        if (card) {
          card.status = 'done'
          card.result = ev.result
          card.ms = ev.ms
          card.rev = ev.rev
          card.completedAt = ev.at
        }
        this.state.activeTools = this.state.activeTools.filter((i) => i.toolId !== ev.toolId)
        if (ev.rev) this.state.rev = ev.rev
        if (ev.focus) {
          this.scene.setCamera(ev.focus, { instant })
          this.state.camera = ev.focus
        }
        this.applyFx(ev, instant)
        if (ev.name === 'ensure_collection') this.ensureTree(ev.rev)
        this.pushFeed('tools', 'tool', `✓ ${ev.name} · ${ev.result} · ${ev.ms} ms · rev ${ev.rev}`, ev.at)
        if (!instant) {
          if (ev.name.startsWith('capture_viewport') || ev.name === 'validate_mesh') {
            this.setStatus('VERIFYING', 'Conferindo resultado', 'verify', ev.target)
          } else if (this.state.activeTools.length) {
            const nextTool = this.state.activeTools[0]
            this.setStatus('ACTING', `Executando ${nextTool.name}`, 'act', nextTool.target)
          } else {
            this.setStatus('THINKING', 'Elaborando próximo passo', 'think', 'decidindo o próximo beat')
          }
        }
        this.state.mirrorOp = this.state.activeTools.length
          ? { name: this.state.activeTools[0].name, target: this.state.activeTools[0].target, status: 'running' }
          : null
        break
      }

      case 'part': {
        this.scene.reveal(ev.name, { instant })
        this.addTreeNode({ id: ev.name, name: ev.name, type: 'mesh', parent: 'SN_Chair', rev: 23 })
        const card = this.state.chat.find((i) => i.type === 'tool' && i.toolId === ev.toolId)
        if (card) {
          card.progress = ev.index
          card.progressTotal = ev.total
          card.lastPart = ev.name
        }
        this.state.mirrorOp = { name: 'build_blockout', target: ev.name, status: 'running' }
        this.pushFeed('scene', 'cena', `+ ${ev.name} · ${ev.index}/${ev.total} · rev 23`, ev.at)
        if (!instant) this.setStatus('ACTING', 'Executando build_blockout', 'act', `${ev.index}/${ev.total} · ${ev.name}`)
        break
      }

      case 'capture': {
        const key = `capture:${ev.at}:${ev.label}`
        let img = instant ? this.imageCache.get(key) : null
        if (!img) {
          img = this.scene.snapshot(ev.preset || 'current')
          this.imageCache.set(key, img)
        }
        this.state.captures.push({ at: ev.at, label: ev.label, rev: this.state.rev, img })
        this.pushChat({ type: 'capture', label: ev.label, rev: this.state.rev, img, at: ev.at })
        this.pushFeed('scene', 'captura', `captura “${ev.label}” · rev ${this.state.rev}`, ev.at)
        if (!instant) {
          this.state.flash++
          this.setStatus('VERIFYING', 'Conferindo resultado', 'verify', ev.label)
        }
        break
      }

      case 'checkpoint': {
        const key = `checkpoint:${ev.at}:${ev.label}`
        let img = instant ? this.imageCache.get(key) : null
        if (!img) {
          img = this.scene.snapshot(ev.preset || 'current')
          this.imageCache.set(key, img)
        }
        const beat = { at: ev.at, label: ev.label, rev: ev.rev, preset: ev.preset }
        this.state.checkpoints.push(beat)
        this.pushChat({ type: 'checkpoint', ...beat, img, at: ev.at })
        this.pushFeed('scene', 'checkpoint', `checkpoint “${ev.label}” · rev ${ev.rev}`, ev.at)
        if (!instant) this.setStatus('THINKING', 'Elaborando próximo passo', 'think', `checkpoint salvo · rev ${ev.rev}`)
        break
      }

      case 'validation': {
        const checks = ev.pass
          ? [
              { label: 'manifold', state: 'pass', detail: 'sem bordas abertas' },
              { label: 'normais', state: 'pass', detail: 'consistentes para fora' },
              { label: 'faces degeneradas', state: 'pass', detail: '0 encontradas' },
              { label: 'escala', state: 'pass', detail: '1, 1, 1 aplicada' },
              { label: 'UVs', state: 'pass', detail: 'todas abertas' },
              { label: 'materiais', state: 'pass', detail: '3 slots' },
              { label: 'dimensões', state: 'pass', detail: '0,74 × 0,76 × 0,84 m' },
            ]
          : [
              { label: 'manifold', state: 'pass', detail: 'sem bordas abertas' },
              { label: 'normais', state: 'pass', detail: 'consistentes para fora' },
              { label: 'faces degeneradas', state: 'warn', detail: '1 em SN_Handle_Bottom' },
              { label: 'escala', state: 'pass', detail: '1, 1, 1 aplicada' },
              { label: 'UVs', state: 'warn', detail: '2 objetos sem UV' },
              { label: 'materiais', state: 'pass', detail: '3 slots' },
              { label: 'dimensões', state: 'pass', detail: '0,74 × 0,76 × 0,84 m' },
            ]
        const summary = ev.pass ? 'pass · 15 objetos · 18.420 tris' : '3 avisos · 18.420 tris'
        this.state.validations.push({ pass: ev.pass, at: ev.at, rev: ev.rev, summary })
        this.pushChat({ type: 'validation', pass: ev.pass, checks, summary, rev: ev.rev, at: ev.at })
        this.pushFeed('scene', 'validação', `${ev.pass ? '✓' : '!'} validate_mesh · ${summary}`, ev.at, ev.pass ? '' : 'warn')
        if (!instant) this.setStatus('VERIFYING', 'Conferindo resultado', 'verify', summary)
        break
      }

      case 'frames': {
        const key = `frames:${ev.at}`
        let images = instant ? this.imageCache.get(key) : null
        if (!images) {
          this.scene.setCamera('animation', { instant: true })
          images = this.scene.captureFrames(ev.frames)
          this.imageCache.set(key, images)
        }
        this.state.frames = { images, labels: ev.labels, frames: ev.frames, at: ev.at }
        this.pushChat({ type: 'frames', images, labels: ev.labels, frames: ev.frames, at: ev.at })
        this.state.anim.playing = this.scene.anim.playing
        this.pushFeed('scene', 'animação', '3 frames de conferência · 1 · 24 · 52', ev.at)
        if (!instant) {
          this.state.flash++
          this.setStatus('VERIFYING', 'Conferindo frames', 'verify', ev.labels.join(' · '))
        }
        break
      }

      case 'queue': {
        if (ev.scripted && this.state.hasCorrectionMessage) {
          this.pushFeed('system', 'sessão', 'fila roteirizada já substituída pela orientação do usuário', ev.at)
          break
        }
        const item = { id: ev.id, type: 'queue', text: ev.text, at: ev.at, status: 'waiting', scripted: !!ev.scripted }
        this.state.queue.push(item)
        this.pushChat(item)
        this.pushFeed('llm', 'fila', `orientação na fila: “${ev.text}”`, ev.at)
        break
      }

      case 'queueApplied': {
        const item = this.state.queue.find((q) => q.id === ev.id && q.status !== 'applied')
          || this.state.queue.find((q) => q.status === 'waiting')
        if (item) {
          item.status = 'applied'
          item.appliedAt = ev.at
          this.pushFeed('llm', 'fila', 'orientação injetada no limite do beat', ev.at)
        }
        break
      }

      case 'planNote':
        this.addPlanNote(ev.notes)
        break

      case 'annotation':
        this.state.annotation = ev.text || ''
        this.pushFeed('scene', 'cena', ev.text ? `anotação no espelho: ${ev.text}` : 'anotação removida', ev.at)
        break

      case 'final': {
        const data = {
          objects: this.meshCount(),
          materials: 3,
          action: 'SN_Act_Drawers',
          frames: '1–96 · 30 fps',
          dims: '0,74 × 0,76 × 0,84 m',
          rev: this.state.rev,
        }
        this.state.final = data
        this.pushChat({ type: 'final', ...data, at: ev.at })
        for (const item of this.state.plan.items) {
          if (item.status !== 'done') {
            item.status = 'done'
            item.duration = item.startedAt != null ? Math.max(0.2, ev.at - item.startedAt) : item.duration
          }
        }
        this.setStatus('READY', 'Sessão concluída', 'done', 'GLB disponível no cartão final')
        this.pushFeed('llm', 'agente', 'sessão concluída · 15 objetos · 1 ação exportável', ev.at)
        break
      }

      default:
        break
    }
    this.buildContext()
    if (!instant) this.emit()
  }

  ensureTree(rev) {
    if (this.state.tree) return
    this.state.tree = {
      id: 'Meshloom',
      name: 'Meshloom',
      type: 'collection',
      parent: null,
      children: [],
      materials: [],
      modifiers: [],
      visible: true,
      rev,
    }
    this.state.tree.children.push({
      id: 'SN_Chair',
      name: 'SN_Chair',
      type: 'empty',
      parent: 'Meshloom',
      children: [],
      materials: [],
      modifiers: [],
      visible: true,
      rev,
    })
  }

  findNode(id, node = this.state.tree) {
    if (!node) return null
    if (node.id === id) return node
    for (const child of node.children) {
      const hit = this.findNode(id, child)
      if (hit) return hit
    }
    return null
  }

  addTreeNode(spec) {
    if (!this.state.tree || this.findNode(spec.id)) return
    const parent = this.findNode(spec.parent)
    if (!parent) return
    parent.children.push({
      id: spec.id,
      name: spec.name || spec.id,
      type: spec.type || 'mesh',
      parent: spec.parent,
      children: [],
      materials: [],
      modifiers: [],
      visible: true,
      rev: spec.rev,
      info: '',
    })
  }

  flattenNodes(node = this.state.tree, out = []) {
    if (!node) return out
    out.push(node)
    for (const child of node.children) this.flattenNodes(child, out)
    return out
  }

  meshCount() {
    return this.flattenNodes().filter((node) => node.type === 'mesh').length
  }

  addModifier(id, label) {
    const node = this.findNode(id)
    if (node && !node.modifiers.includes(label)) node.modifiers.push(label)
  }

  updateMaterials(which) {
    const label = MATERIAL_LABELS[which]
    const targets = MATERIAL_TARGETS[which] || []
    for (const id of targets) {
      const node = this.findNode(id)
      if (node) node.materials = [label]
    }
  }

  applyFx(ev, instant) {
    for (const [action, arg] of ev.fx || []) {
      switch (action) {
        case 'grid':
          this.scene.setGrid(arg, { instant })
          this.state.grid = !!arg
          break
        case 'focus':
          this.scene.setCamera(arg, { instant })
          this.state.camera = arg
          break
        case 'thinArm':
          this.scene.thinArm(arg, { instant })
          break
        case 'tiltBack':
          this.scene.tiltBack(arg, { instant })
          break
        case 'bevelBody':
          this.scene.bevelBody({ instant })
          this.addModifier('SN_Body', 'Bevel 3 mm · 2 seg')
          break
        case 'bevelSeat':
          this.scene.bevelSeat({ instant })
          this.addModifier('SN_Seat', 'Bevel 8 mm · 3 seg')
          break
        case 'bevelLegs':
          this.scene.bevelLegs({ instant })
          for (const id of ['SN_Leg_FL', 'SN_Leg_FR', 'SN_Leg_BL', 'SN_Leg_BR']) {
            this.addModifier(id, 'Bevel 3 mm')
          }
          break
        case 'deepenBody':
          this.scene.deepenBody({ instant })
          this.state.deep = true
          this.state.dims = { ...this.state.dims, d: 0.76 }
          break
        case 'deepenSeat':
          this.scene.deepenSeat({ instant })
          break
        case 'moveBack':
          this.scene.moveBack({ instant })
          break
        case 'deepenDrawers':
          this.scene.deepenDrawers({ instant })
          break
        case 'rebevelBody':
          this.scene.rebevelBody({ instant })
          this.addModifier('SN_Body', 'Bevel refeito · 3 mm')
          break
        case 'addFront': {
          const cap = arg === 'top' ? 'Top' : 'Bottom'
          this.scene.addFront(arg, { instant })
          this.addTreeNode({
            id: `SN_Drawer_${cap}_Front`,
            parent: `SN_Drawer_${cap}`,
            type: 'mesh',
            rev: ev.rev,
          })
          this.pushFeed('scene', 'cena', `SN_Drawer_${cap}_Front · filha da caixa`, ev.at)
          break
        }
        case 'addHandle': {
          const cap = arg === 'top' ? 'Top' : 'Bottom'
          this.scene.addHandle(arg, { instant })
          this.addTreeNode({
            id: `SN_Handle_${cap}`,
            parent: `SN_Drawer_${cap}_Front`,
            type: 'mesh',
            rev: ev.rev,
          })
          this.pushFeed('scene', 'cena', `SN_Handle_${cap} · filho da frente`, ev.at)
          break
        }
        case 'assign':
          this.scene.assignMaterial(arg, { instant })
          this.updateMaterials(arg)
          break
        case 'adjustSeat':
          this.scene.adjustSeat({ instant })
          break
        case 'highlight':
          if (!instant) this.scene.highlightByName(arg)
          break
        case 'playAnimation':
          this.scene.playAnimation()
          this.state.anim.playing = true
          break
        default:
          break
      }
    }
    if ((ev.fx || []).some(([action]) => DEEPENING_KINDS.includes(action))) {
      this.state.dims = { ...this.state.dims, d: 0.76 }
    }
  }

  updatePlanStage(key, at) {
    const items = this.state.plan.items
    const idx = items.findIndex((item) => item.id === key)
    if (idx < 0) return
    for (let i = 0; i < idx; i++) {
      const item = items[i]
      if (item.status !== 'done') {
        item.status = 'done'
        item.duration = item.startedAt != null ? Math.max(0.2, at - item.startedAt) : item.duration
      }
    }
    const active = items[idx]
    if (active.status !== 'active' || active.startedAt == null) {
      active.status = 'active'
      active.startedAt = at
    }
    this.state.stage = key
    this.state.plan.activeId = key
  }

  addPlanNote(notes = {}) {
    for (const [key, note] of Object.entries(notes)) {
      const item = this.state.plan.items.find((i) => i.id === key)
      if (item) item.note = note
    }
  }

  scheduleGuidance() {
    const guidance = this.pendingGuidance
    if (!guidance) return
    let applyAt = this.now + 1.1
    for (let i = this.nextIndex; i < TIMELINE.length; i++) {
      const event = TIMELINE[i]
      if (event.at <= this.now + 0.12) continue
      if (['toolDone', 'stage', 'checkpoint', 'capture', 'frames', 'queueApplied', 'final'].includes(event.kind)) {
        applyAt = event.at + 0.05
        break
      }
    }
    guidance.applyAt = Math.min(DURATION - 0.05, applyAt)
  }

  checkGuidance() {
    const guidance = this.pendingGuidance
    if (!guidance || guidance.applyAt == null || this.now < guidance.applyAt) return
    const item = this.state.queue.find((q) => q.id === guidance.queueId)
    if (item) {
      item.status = 'applied'
      item.appliedAt = this.now
    }
    this.pushFeed('llm', 'fila', `orientação aplicada · “${guidance.text}”`, this.now)
    const scriptedAckSoon = guidance.correction && this.now >= 16.7 && this.now <= 17.6
    if (!scriptedAckSoon) {
      const ack = guidance.correction
        ? 'Correção registrada: gavetas mais fundas e puxadores de couro. Vou manter as frentes fixas e aprofundar para trás; o plano segue daqui.'
        : `Anotado: “${guidance.text}”. Vou conservar o que já está correto e atualizar o plano antes do próximo passo.`
      this.pushChat({ type: 'narration', text: ack, at: this.now })
      this.pushFeed('llm', 'agente', ack, this.now)
      if (guidance.correction) this.addPlanNote({ refine: 'gavetas mais fundas · puxadores de couro' })
    }
    this.pendingGuidance = null
    this.buildContext()
    this.emit()
  }

  sendMessage(text) {
    const clean = text.trim()
    if (!clean) return
    if (!this.state.started) return
    if (this.state.ended || this.now >= DURATION) {
      this.toast('A sessão terminou — reinicie o replay para orientar.', 'warn')
      return
    }
    const now = this.now
    const isCorrection = /gaveta/i.test(clean) && /(funda|fundo|profund)/i.test(clean)
    if (isCorrection) this.state.hasCorrectionMessage = true
    this.pushChat({ type: 'user', text: clean, at: now })
    this.pushFeed('llm', 'usuário', clean, now)
    const item = {
      id: `q_manual_${++this.uid}`,
      type: 'queue',
      text: clean,
      at: now,
      status: 'waiting',
      manual: true,
    }
    this.state.queue.push(item)
    this.pushChat(item)
    this.pushFeed('llm', 'fila', `orientação na fila: “${clean}”`, now)
    this.pendingGuidance = { queueId: item.id, text: clean, correction: isCorrection, applyAt: null }
    if (this.state.playing) this.scheduleGuidance()
    this.setStatus('THINKING', 'Orientação recebida', 'think', 'aplicando no próximo limite de beat')
    this.buildContext()
    this.emit()
  }

  play() {
    if (this.state.ended || this.now >= DURATION) {
      this.restart()
      return
    }
    clearTimeout(this.startTimer)
    this.state.started = true
    this.state.playing = true
    this.state.paused = false
    this.lastTick = performance.now()
    if (this.state.status.code === 'PAUSED' || this.state.status.code === 'READY') {
      if (this.state.activeTools.length) {
        this.setStatus('ACTING', `Executando ${this.state.activeTools[0].name}`, 'act', this.state.activeTools[0].target)
      } else {
        this.setStatus('THINKING', 'Elaborando próximo passo', 'think', 'retomando do estado real')
      }
    }
    if (this.pendingGuidance && this.pendingGuidance.applyAt == null) this.scheduleGuidance()
    this.emit()
  }

  pause() {
    clearTimeout(this.startTimer)
    if (!this.state.started || this.state.ended) return
    this.state.playing = false
    this.state.paused = true
    this.setStatus('PAUSED', 'Replay pausado', 'pause', 'a cena continua navegável')
    this.emit()
  }

  togglePlay() {
    if (this.state.playing) this.pause()
    else this.play()
  }

  setPacing(mode) {
    if (!PACING[mode]) return
    this.state.pacing = mode
    this.emit()
  }

  setAnimFrame(frame) {
    this.scene.pauseAnimation()
    this.scene.setFrame(frame)
    this.state.anim.playing = false
    this.state.anim.frame = Math.max(1, Math.min(96, Math.round(frame)))
    this.emit()
  }

  toggleAnim() {
    if (this.scene.anim.playing) this.scene.pauseAnimation()
    else this.scene.playAnimation()
    this.state.anim.playing = this.scene.anim.playing
    this.emit()
  }

  setCameraPreset(preset) {
    this.scene.setCamera(preset)
    this.state.camera = preset
    this.emit()
  }

  toggleGrid() {
    const next = !this.state.grid
    this.scene.setGrid(next)
    this.state.grid = next
    this.emit()
  }

  highlightObject(name) {
    this.scene.highlightByName(name)
    this.state.selected = name
    this.emit()
  }

  onStats(stats) {
    this.state.stats = stats
    this.emit()
  }

  onAnimFrame(frame) {
    this.state.anim.frame = Math.round(frame)
    this.state.anim.playing = this.scene.anim.playing
    const ts = performance.now()
    if (ts - this.lastAnimEmit > 110) {
      this.lastAnimEmit = ts
      this.emit()
    }
  }

  seek(target) {
    clearTimeout(this.startTimer)
    const t = Math.max(0, Math.min(DURATION, target))
    const pacing = this.state.pacing
    const stats = this.state.stats
    this.scene.reset()
    this.state = this.freshState()
    this.state.pacing = pacing
    this.state.stats = stats
    this.state.started = true
    this.state.now = t
    this.now = t
    this.nextIndex = 0
    this.chatSeq = 0
    this.feedSeq = 0
    this.pendingGuidance = null
    this.applyDue(true)
    this.state.now = t
    this.state.playing = false
    this.state.ended = t >= DURATION - 0.03
    this.state.paused = !this.state.ended
    this.state.started = true
    if (this.state.ended) {
      this.setStatus('READY', 'Sessão concluída', 'done', 'replay no fim · use reiniciar para rever')
    } else {
      this.setStatus('PAUSED', 'Replay pausado', 'pause', 'histórico reconstruído a partir do event log')
    }
    this.lastTick = performance.now()
    this.emit()
  }

  restart() {
    this.seek(0)
    this.state.pacing = this.state.pacing || 'normal'
    this.play()
    this.toast('Replay reiniciado · cena zerada', 'info')
  }

  revertTo(beat) {
    this.seek(beat.at)
    this.pushChat({
      type: 'note',
      text: `Revertido para “${beat.label}” · rev ${beat.rev}. A cena foi reconstruída a partir do event log.`,
      at: beat.at,
    })
    this.pushFeed('scene', 'snapshot', `revertido para “${beat.label}”`, beat.at)
    this.state.playing = false
    this.state.paused = true
    this.setStatus('PAUSED', 'Replay pausado', 'pause', `estado restaurado · rev ${beat.rev}`)
    this.toast(`Revertido para “${beat.label}” · rev ${beat.rev}`, 'info')
    this.emit()
  }

  branchFrom(beat) {
    this.seek(beat.at)
    this.state.branchAt = beat
    this.pushChat({
      type: 'note',
      text: `Ramo aberto em “${beat.label}” · rev ${beat.rev}. Envie uma nova instrução para divergir; o histórico anterior está preservado no event log.`,
      at: beat.at,
    })
    this.pushFeed('scene', 'branch', `ramo aberto em “${beat.label}”`, beat.at)
    this.state.playing = false
    this.state.paused = true
    this.setStatus('PAUSED', 'Ramo aberto', 'pause', `beat “${beat.label}”`)
    this.toast('Ramo aberto · o próximo envio continua deste beat', 'info')
    this.emit()
  }

  async exportGLB() {
    if (this.state.exporting) return
    this.state.exporting = true
    this.emit()
    try {
      const blob = await this.scene.exportGLB()
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = 'SN_Chair_prototype.glb'
      document.body.appendChild(anchor)
      anchor.click()
      anchor.remove()
      setTimeout(() => URL.revokeObjectURL(url), 5000)
      const kb = blob.size / 1024
      const size = kb > 1024 ? `${(kb / 1024).toFixed(2)} MB` : `${Math.round(kb)} KB`
      this.state.exportInfo = {
        name: 'SN_Chair_prototype.glb',
        size,
        bytes: blob.size,
        at: new Date().toLocaleTimeString('pt-BR'),
      }
      this.pushChat({
        type: 'note',
        text: `GLB real gerado neste protótipo · ${size} · ${this.meshCount()} objetos visíveis · animação SN_Act_Drawers.`,
        at: this.state.now,
      })
      this.pushFeed('scene', 'export', `GLB gerado · ${size}`, this.state.now)
      this.toast(`GLB gerado · ${size}`, 'ok')
    } catch (error) {
      console.error(error)
      this.toast(`Falha ao gerar GLB: ${error?.message || error}`, 'error')
    } finally {
      this.state.exporting = false
      this.emit()
    }
  }

  toast(text, tone = 'info') {
    clearTimeout(this.toastTimer)
    const id = ++this.uid
    this.state.toast = { id, text, tone }
    this.toastTimer = setTimeout(() => {
      if (this.state.toast?.id === id) {
        this.state.toast = null
        this.emit()
      }
    }, 3800)
    this.emit()
  }

  buildDigest() {
    if (!this.state.tree) {
      return `scene: sem coleção Meshloom\nrev: ${this.state.rev}`
    }
    const nodes = this.flattenNodes()
    const meshes = nodes.filter((node) => node.type === 'mesh')
    const counts = {}
    for (const node of meshes) {
      for (const material of node.materials) counts[material] = (counts[material] || 0) + 1
    }
    const materialLine = ['bouclé', 'nogueira', 'couro']
      .map((label) => `${label}(${counts[label] || 0})`)
      .join(' · ')
    const mods = meshes
      .filter((node) => node.modifiers.length)
      .slice(0, 4)
      .map((node) => `${node.name} [${node.modifiers.join(', ')}]`)
    const dims = `0,74 × ${this.state.deep ? '0,76' : '0,62'} × 0,84 m`
    return [
      'collection: Meshloom',
      'root: SN_Chair (empty)',
      `objects: ${meshes.length} visíveis`,
      `materials: ${materialLine}`,
      `modifiers: ${mods.length ? mods.join('; ') : '—'}`,
      `dimensions: ${dims}`,
      `animation: ${this.state.frames ? 'SN_Act_Drawers · 96f @ 30 fps' : '—'}`,
      `rev: ${this.state.rev}`,
    ].join('\n')
  }

  buildContext() {
    const digest = this.buildDigest()
    const history = this.state.chat
      .filter((item) => ['user', 'narration', 'tool', 'capture', 'checkpoint', 'validation'].includes(item.type))
      .slice(-8)
      .map((item) => {
        if (item.type === 'user') return `user: ${item.text}`
        if (item.type === 'narration') return `assistant: ${item.text.slice(0, 140)}`
        if (item.type === 'tool') return `tool: ${item.name} → ${item.result || 'executando'}`
        return `${item.type}: ${item.label || item.summary || ''}`
      })
      .join('\n')
    const toolsText = `${TOOL_NAMES.length} tools ativas no turno: ${TOOL_NAMES.join(', ')}`
    const blocks = [
      { key: 'system', label: 'sistema', text: SYSTEM_EXCERPT, tokens: estTokens(SYSTEM_EXCERPT) },
      { key: 'tools', label: 'tools', text: toolsText, tokens: estTokens(toolsText) },
      { key: 'digest', label: 'digest da cena', text: digest, tokens: estTokens(digest) },
      { key: 'history', label: 'histórico', text: history || '—', tokens: estTokens(history || '—') },
    ]
    const total = blocks.reduce((sum, block) => sum + block.tokens, 0)
    const lastUser = [...this.state.chat].reverse().find((item) => item.type === 'user')?.text || '—'
    const prompt = `system: ${SYSTEM_EXCERPT.split('\n')[0]} + prime directive…\ntools: ${TOOL_NAMES.length} schemas\nuser: ${lastUser}\n\n[scene_digest]\n${digest}`
    this.state.context = { blocks, total, digest, prompt, tools: TOOL_NAMES, lastUser, cache: '—' }
  }

  findBeat(label) {
    return this.state.checkpoints.find((beat) => beat.label === label) || null
  }

  dispose() {
    this.disposed = true
    cancelAnimationFrame(this.raf)
    clearTimeout(this.startTimer)
    clearTimeout(this.toastTimer)
    this.listeners.clear()
  }
}
