import * as THREE from 'three'
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js'

const CAMERA_PRESETS = {
  intro: { pos: [1.9, 1.3, -2.35], target: [0, 0.4, 0] },
  wide: { pos: [1.32, 1.02, -1.68], target: [0, 0.4, 0] },
  body: { pos: [1.25, 0.72, -1.3], target: [0, 0.27, 0.02] },
  seat: { pos: [0.92, 0.92, -1.12], target: [0, 0.44, -0.04] },
  back: { pos: [1.12, 1.12, -1.3], target: [0, 0.6, 0.1] },
  drawers: { pos: [0.94, 0.52, -1.2], target: [0.03, 0.27, -0.22] },
  animation: { pos: [1.22, 0.82, -1.78], target: [0, 0.3, -0.2] },
  front: { pos: [0, 0.5, -2.15], target: [0, 0.42, -0.12] },
}

const TOP_KEYS = [
  [1, 0],
  [24, -0.3],
  [44, -0.3],
  [64, 0],
  [96, 0],
]
const BOTTOM_KEYS = [
  [9, 0],
  [32, -0.3],
  [52, -0.3],
  [72, 0],
  [96, 0],
]

const easeInOutCubic = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2)
const easeOutBack = (t) => {
  const c1 = 1.70158
  const c3 = c1 + 1
  return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2)
}

function sampleKeys(keys, frame) {
  if (frame <= keys[0][0]) return keys[0][1]
  for (let i = 1; i < keys.length; i++) {
    const [f1, v1] = keys[i - 1]
    const [f2, v2] = keys[i]
    if (frame <= f2) {
      const t = (frame - f1) / Math.max(1, f2 - f1)
      return v1 + (v2 - v1) * easeInOutCubic(t)
    }
  }
  return keys[keys.length - 1][1]
}

function canvas2d(size = 256) {
  const c = document.createElement('canvas')
  c.width = size
  c.height = size
  return c
}

function makeFabricTextures() {
  const color = canvas2d()
  const c = color.getContext('2d')
  c.fillStyle = '#e8e1d5'
  c.fillRect(0, 0, 256, 256)
  for (let i = 0; i < 2400; i++) {
    const x = Math.random() * 256
    const y = Math.random() * 256
    const r = 1 + Math.random() * 3.4
    c.beginPath()
    c.arc(x, y, r, 0, Math.PI * 2)
    c.strokeStyle = Math.random() > 0.5 ? 'rgba(180,168,150,0.22)' : 'rgba(255,250,240,0.28)'
    c.lineWidth = 0.7 + Math.random()
    c.stroke()
  }

  const bump = canvas2d()
  const b = bump.getContext('2d')
  b.fillStyle = '#808080'
  b.fillRect(0, 0, 256, 256)
  for (let i = 0; i < 2600; i++) {
    const x = Math.random() * 256
    const y = Math.random() * 256
    b.beginPath()
    b.arc(x, y, 1 + Math.random() * 3, 0, Math.PI * 2)
    b.fillStyle = Math.random() > 0.5 ? 'rgba(200,200,200,0.3)' : 'rgba(90,90,90,0.25)'
    b.fill()
  }

  const map = new THREE.CanvasTexture(color)
  map.colorSpace = THREE.SRGBColorSpace
  map.wrapS = map.wrapT = THREE.RepeatWrapping
  map.repeat.set(3, 3)
  map.anisotropy = 4

  const bumpMap = new THREE.CanvasTexture(bump)
  bumpMap.wrapS = bumpMap.wrapT = THREE.RepeatWrapping
  bumpMap.repeat.set(3, 3)
  bumpMap.anisotropy = 4
  return { map, bumpMap }
}

function makeWoodTextures() {
  const color = canvas2d()
  const c = color.getContext('2d')
  const base = c.createLinearGradient(0, 0, 256, 0)
  base.addColorStop(0, '#4b2f1e')
  base.addColorStop(0.45, '#5f3d27')
  base.addColorStop(1, '#4a2d1c')
  c.fillStyle = base
  c.fillRect(0, 0, 256, 256)
  for (let i = 0; i < 90; i++) {
    const x = Math.random() * 256
    c.beginPath()
    c.moveTo(x, 0)
    for (let y = 0; y <= 256; y += 8) {
      c.lineTo(x + Math.sin((y + i * 31) * 0.035) * (3 + Math.random() * 6), y)
    }
    c.strokeStyle = Math.random() > 0.5 ? 'rgba(28,14,7,0.28)' : 'rgba(150,104,68,0.18)'
    c.lineWidth = 0.6 + Math.random() * 1.5
    c.stroke()
  }
  for (let i = 0; i < 220; i++) {
    c.fillStyle = 'rgba(20,10,5,0.16)'
    c.fillRect(Math.random() * 256, Math.random() * 256, 1, 4 + Math.random() * 18)
  }

  const bump = canvas2d()
  const b = bump.getContext('2d')
  b.fillStyle = '#808080'
  b.fillRect(0, 0, 256, 256)
  for (let i = 0; i < 100; i++) {
    const x = Math.random() * 256
    b.beginPath()
    b.moveTo(x, 0)
    for (let y = 0; y <= 256; y += 8) b.lineTo(x + Math.sin((y + i * 29) * 0.04) * 5, y)
    b.strokeStyle = Math.random() > 0.5 ? 'rgba(115,115,115,0.5)' : 'rgba(175,175,175,0.4)'
    b.lineWidth = 1
    b.stroke()
  }

  const map = new THREE.CanvasTexture(color)
  map.colorSpace = THREE.SRGBColorSpace
  map.wrapS = map.wrapT = THREE.RepeatWrapping
  map.repeat.set(1.6, 1.6)
  map.anisotropy = 4

  const bumpMap = new THREE.CanvasTexture(bump)
  bumpMap.wrapS = bumpMap.wrapT = THREE.RepeatWrapping
  bumpMap.repeat.set(1.6, 1.6)
  bumpMap.anisotropy = 4
  return { map, bumpMap }
}

function makeLeatherTextures() {
  const color = canvas2d()
  const c = color.getContext('2d')
  c.fillStyle = '#2b2320'
  c.fillRect(0, 0, 256, 256)
  for (let i = 0; i < 5200; i++) {
    const x = Math.random() * 256
    const y = Math.random() * 256
    c.fillStyle = Math.random() > 0.5 ? 'rgba(255,255,255,0.035)' : 'rgba(0,0,0,0.09)'
    c.beginPath()
    c.arc(x, y, 0.6 + Math.random() * 1.4, 0, Math.PI * 2)
    c.fill()
  }
  for (let i = 0; i < 40; i++) {
    c.beginPath()
    c.moveTo(Math.random() * 256, Math.random() * 256)
    c.bezierCurveTo(Math.random() * 256, Math.random() * 256, Math.random() * 256, Math.random() * 256, Math.random() * 256, Math.random() * 256)
    c.strokeStyle = 'rgba(10,7,5,0.16)'
    c.lineWidth = 1.2
    c.stroke()
  }

  const bump = canvas2d()
  const b = bump.getContext('2d')
  b.fillStyle = '#808080'
  b.fillRect(0, 0, 256, 256)
  for (let i = 0; i < 6000; i++) {
    const x = Math.random() * 256
    const y = Math.random() * 256
    b.fillStyle = Math.random() > 0.5 ? 'rgba(190,190,190,0.22)' : 'rgba(85,85,85,0.2)'
    b.beginPath()
    b.arc(x, y, 0.7 + Math.random() * 1.3, 0, Math.PI * 2)
    b.fill()
  }

  const map = new THREE.CanvasTexture(color)
  map.colorSpace = THREE.SRGBColorSpace
  map.wrapS = map.wrapT = THREE.RepeatWrapping
  map.repeat.set(2.5, 2.5)
  map.anisotropy = 4

  const bumpMap = new THREE.CanvasTexture(bump)
  bumpMap.wrapS = bumpMap.wrapT = THREE.RepeatWrapping
  bumpMap.repeat.set(2.5, 2.5)
  bumpMap.anisotropy = 4
  return { map, bumpMap }
}

function makeFloorTexture() {
  const c = canvas2d(512)
  const g = c.getContext('2d')
  const grad = g.createRadialGradient(256, 256, 30, 256, 256, 256)
  grad.addColorStop(0, '#31363a')
  grad.addColorStop(0.45, '#22272a')
  grad.addColorStop(0.78, '#171b1e')
  grad.addColorStop(1, '#101315')
  g.fillStyle = grad
  g.fillRect(0, 0, 512, 512)
  for (let i = 0; i < 9000; i++) {
    g.fillStyle = Math.random() > 0.5 ? 'rgba(255,255,255,0.012)' : 'rgba(0,0,0,0.02)'
    g.fillRect(Math.random() * 512, Math.random() * 512, 1, 1)
  }
  const map = new THREE.CanvasTexture(c)
  map.colorSpace = THREE.SRGBColorSpace
  map.anisotropy = 4
  return map
}

function mesh(name, geometry, material, position = [0, 0, 0], rotation = [0, 0, 0]) {
  const m = new THREE.Mesh(geometry, material)
  m.name = name
  m.position.set(...position)
  m.rotation.set(...rotation)
  m.castShadow = true
  m.receiveShadow = true
  m.userData.baseScale = new THREE.Vector3(1, 1, 1)
  return m
}

function group(name, position = [0, 0, 0]) {
  const g = new THREE.Group()
  g.name = name
  g.position.set(...position)
  g.userData.baseScale = new THREE.Vector3(1, 1, 1)
  return g
}

export class ChairScene {
  constructor(container, { onStats, onAnimFrame } = {}) {
    this.container = container
    this.onStats = onStats
    this.onAnimFrame = onAnimFrame
    this.reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    this.tweens = []
    this.highlight = null
    this.disposed = false
    this.anim = { playing: false, frame: 1, startedAt: 0 }
    this.lastFrameEmit = 0
    this.frameCounter = 0
    this.lastStatsAt = 0

    this.init()
  }

  init() {
    const width = Math.max(1, this.container.clientWidth)
    const height = Math.max(1, this.container.clientHeight)

    this.renderer = new THREE.WebGLRenderer({
      antialias: true,
      alpha: false,
      powerPreference: 'high-performance',
      preserveDrawingBuffer: true,
    })
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75))
    this.renderer.setSize(width, height, false)
    this.renderer.shadowMap.enabled = true
    this.renderer.shadowMap.type = THREE.PCFShadowMap
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping
    this.renderer.toneMappingExposure = 1.08
    this.renderer.outputColorSpace = THREE.SRGBColorSpace
    this.container.appendChild(this.renderer.domElement)

    this.scene = new THREE.Scene()
    this.scene.background = new THREE.Color(0x0e1113)
    this.scene.fog = new THREE.Fog(0x0e1113, 4.4, 9)

    this.camera = new THREE.PerspectiveCamera(34, width / height, 0.05, 20)
    this.cameraPos = new THREE.Vector3(...CAMERA_PRESETS.intro.pos)
    this.cameraGoalPos = this.cameraPos.clone()
    this.cameraTarget = new THREE.Vector3(...CAMERA_PRESETS.intro.target)
    this.cameraGoalTarget = this.cameraTarget.clone()
    this.camera.position.copy(this.cameraPos)
    this.camera.lookAt(this.cameraTarget)

    this.buildEnvironment()
    this.buildMaterials()
    this.buildFloor()
    this.buildChair()

    this.raycaster = new THREE.Raycaster()
    this.pointer = new THREE.Vector2()

    this.resizeObserver = new ResizeObserver(() => this.resize())
    this.resizeObserver.observe(this.container)

    this.lastRenderAt = performance.now()
    this.animate = this.animate.bind(this)
    this.raf = requestAnimationFrame(this.animate)
  }

  buildEnvironment() {
    const pmrem = new THREE.PMREMGenerator(this.renderer)
    this.scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture
    this.scene.environmentIntensity = 0.4
    pmrem.dispose()

    this.scene.add(new THREE.HemisphereLight(0xdfe8ff, 0x171310, 0.5))

    const key = new THREE.DirectionalLight(0xfff1de, 2.25)
    key.position.set(1.9, 2.7, -2.3)
    key.castShadow = true
    key.shadow.mapSize.set(2048, 2048)
    key.shadow.camera.near = 0.5
    key.shadow.camera.far = 6
    key.shadow.camera.left = -2
    key.shadow.camera.right = 2
    key.shadow.camera.top = 2
    key.shadow.camera.bottom = -2
    key.shadow.bias = -0.0002
    key.shadow.normalBias = 0.02
    key.shadow.radius = 4
    this.scene.add(key)

    const fill = new THREE.DirectionalLight(0xbcd4ff, 0.85)
    fill.position.set(-2.3, 1.5, -0.9)
    this.scene.add(fill)

    const rim = new THREE.DirectionalLight(0xffd8ae, 1.5)
    rim.position.set(0.6, 1.9, 2.5)
    this.scene.add(rim)
  }

  buildMaterials() {
    const fabric = makeFabricTextures()
    const wood = makeWoodTextures()
    const leather = makeLeatherTextures()

    this.mats = {
      clay: new THREE.MeshStandardMaterial({ color: 0x8f9498, roughness: 0.7, metalness: 0.02 }),
      boucle: new THREE.MeshPhysicalMaterial({
        color: 0xffffff,
        map: fabric.map,
        bumpMap: fabric.bumpMap,
        bumpScale: 0.0026,
        roughness: 0.92,
        metalness: 0,
        sheen: 0.7,
        sheenRoughness: 0.9,
        sheenColor: new THREE.Color(0xfff1dd),
      }),
      wood: new THREE.MeshStandardMaterial({
        color: 0xffffff,
        map: wood.map,
        bumpMap: wood.bumpMap,
        bumpScale: 0.0016,
        roughness: 0.43,
        metalness: 0.02,
      }),
      leather: new THREE.MeshPhysicalMaterial({
        color: 0xffffff,
        map: leather.map,
        bumpMap: leather.bumpMap,
        bumpScale: 0.0016,
        roughness: 0.58,
        metalness: 0,
        sheen: 0.25,
        sheenColor: new THREE.Color(0x9a6b4f),
        clearcoat: 0.14,
        clearcoatRoughness: 0.5,
      }),
      bronze: new THREE.MeshStandardMaterial({ color: 0x8a5f38, metalness: 0.75, roughness: 0.32 }),
      recess: new THREE.MeshStandardMaterial({ color: 0x0b0a09, roughness: 0.95 }),
    }
  }

  buildFloor() {
    const floorMap = makeFloorTexture()
    const floor = new THREE.Mesh(
      new THREE.CircleGeometry(3.4, 96),
      new THREE.MeshStandardMaterial({ map: floorMap, roughness: 0.95, metalness: 0 }),
    )
    floor.name = 'StudioFloor'
    floor.rotation.x = -Math.PI / 2
    floor.receiveShadow = true
    this.scene.add(floor)

    this.grid = new THREE.GridHelper(5.2, 44, 0x343b41, 0x242a2f)
    this.grid.position.y = 0.002
    this.grid.material.transparent = true
    this.grid.material.opacity = 0.6
    this.grid.material.depthWrite = false
    this.scene.add(this.grid)

    this.axes = new THREE.AxesHelper(0.16)
    this.axes.position.set(0, 0.004, 0)
    this.axes.material.depthTest = false
    this.axes.material.transparent = true
    this.axes.material.opacity = 0.85
    this.scene.add(this.axes)
  }

  buildChair() {
    this.root = group('SN_Chair')
    this.scene.add(this.root)
    this.revealables = {}
    this.woodMeshes = []
    this.boucleMeshes = []
    this.leatherMeshes = []
    this.rivetMeshes = []
    this.ringMeshes = []

    const legData = [
      ['SN_Leg_FL', 0.24, -0.2],
      ['SN_Leg_FR', -0.24, -0.2],
      ['SN_Leg_BL', 0.24, 0.2],
      ['SN_Leg_BR', -0.24, 0.2],
    ]
    this.legs = {}
    for (const [name, x, z] of legData) {
      const g = group(name, [x, 0.06, z])
      g.visible = false
      const leg = mesh(name, new THREE.CylinderGeometry(0.0235, 0.026, 0.12, 32), this.mats.clay)
      g.add(leg)
      const ring = mesh(
        `${name}_Ring`,
        new THREE.TorusGeometry(0.0246, 0.0016, 8, 36),
        this.mats.clay,
        [0, -0.059, 0],
        [Math.PI / 2, 0, 0],
      )
      ring.visible = false
      g.add(ring)
      this.root.add(g)
      this.legs[name] = { group: g, mesh: leg, ring }
      this.revealables[name] = g
      this.woodMeshes.push(leg, ring)
      this.ringMeshes.push(ring)
    }

    this.bodyGroup = group('SN_Body', [0, 0.2395, -0.31])
    this.bodyGroup.visible = false
    this.bodyMesh = mesh('SN_Body_Mesh', new THREE.BoxGeometry(0.6, 0.24, 0.62), this.mats.clay, [0, 0, 0.31])
    this.bodyGroup.add(this.bodyMesh)
    this.root.add(this.bodyGroup)
    this.revealables.SN_Body = this.bodyGroup
    this.woodMeshes.push(this.bodyMesh)
    this.body = { group: this.bodyGroup, mesh: this.bodyMesh, depth: 0.62, beveled: false }

    this.seatGroup = group('SN_Seat', [0, 0.4005, -0.31])
    this.seatGroup.visible = false
    this.seatMesh = mesh('SN_Seat_Mesh', new THREE.BoxGeometry(0.6, 0.08, 0.62), this.mats.clay, [0, 0, 0.31])
    this.seatGroup.add(this.seatMesh)
    this.root.add(this.seatGroup)
    this.revealables.SN_Seat = this.seatGroup
    this.boucleMeshes.push(this.seatMesh)
    this.seat = { group: this.seatGroup, mesh: this.seatMesh, depth: 0.62, beveled: false }

    this.backMesh = mesh(
      'SN_Back',
      new RoundedBoxGeometry(0.6, 0.4, 0.1, 4, 0.018),
      this.mats.clay,
      [0, 0.64, 0.26],
      [THREE.MathUtils.degToRad(11), 0, 0],
    )
    this.backMesh.visible = false
    this.root.add(this.backMesh)
    this.revealables.SN_Back = this.backMesh
    this.boucleMeshes.push(this.backMesh)

    this.armMeshes = {}
    for (const [name, x] of [
      ['SN_Arm_L', 0.335],
      ['SN_Arm_R', -0.335],
    ]) {
      const arm = mesh(
        name,
        new RoundedBoxGeometry(0.07, 0.2, 0.62, 4, 0.012),
        this.mats.clay,
        [x, 0.54, 0],
      )
      arm.visible = false
      this.root.add(arm)
      this.revealables[name] = arm
      this.armMeshes[name] = arm
      this.boucleMeshes.push(arm)
    }

    this.drawers = {}
    this.makeDrawer('top', 0.15)
    this.makeDrawer('bottom', -0.15)
  }

  makeDrawer(which, x) {
    const isTop = which === 'top'
    const name = isTop ? 'SN_Drawer_Top' : 'SN_Drawer_Bottom'
    const g = group(name, [x, 0.235, -0.31])
    g.visible = false

    const boxMesh = mesh(`${name}_Box`, new THREE.BoxGeometry(0.27, 0.16, 0.5), this.mats.clay, [0, 0, 0.25])
    g.add(boxMesh)

    const recess = mesh(
      `${name}_Recess`,
      new THREE.BoxGeometry(0.3, 0.18, 0.002),
      this.mats.recess,
      [0, 0, -0.0015],
    )
    recess.castShadow = false
    recess.visible = false
    g.add(recess)

    const front = mesh(
      `${name}_Front`,
      new RoundedBoxGeometry(0.296, 0.17, 0.018, 2, 0.002),
      this.mats.clay,
      [0, 0, -0.009],
    )
    front.visible = false
    g.add(front)

    const handleGroup = group(isTop ? 'SN_Handle_Top' : 'SN_Handle_Bottom', [0, 0.055, -0.025])
    handleGroup.visible = false
    const strap = mesh(
      isTop ? 'SN_Handle_Top_Strap' : 'SN_Handle_Bottom_Strap',
      new RoundedBoxGeometry(0.12, 0.035, 0.025, 3, 0.008),
      this.mats.clay,
    )
    handleGroup.add(strap)
    for (const rx of [-0.045, 0.045]) {
      const rivet = mesh(
        `${handleGroup.name}_Rivet_${rx > 0 ? 'A' : 'B'}`,
        new THREE.CylinderGeometry(0.0042, 0.0042, 0.004, 16),
        this.mats.clay,
        [rx, 0, -0.0135],
        [Math.PI / 2, 0, 0],
      )
      rivet.castShadow = false
      handleGroup.add(rivet)
      this.rivetMeshes.push(rivet)
    }
    g.add(handleGroup)

    this.root.add(g)
    this.revealables[name] = g
    this.revealables[`${name}_Front`] = front
    this.revealables[handleGroup.name] = handleGroup

    this.woodMeshes.push(boxMesh, front)
    this.leatherMeshes.push(strap)

    this.drawers[which] = {
      group: g,
      box: boxMesh,
      front,
      recess,
      handle: handleGroup,
      depth: 0.5,
      baseZ: -0.31,
    }
  }

  resize() {
    const w = Math.max(1, this.container.clientWidth)
    const h = Math.max(1, this.container.clientHeight)
    this.renderer.setSize(w, h, false)
    this.camera.aspect = w / h
    this.camera.updateProjectionMatrix()
  }

  animate() {
    if (this.disposed) return
    this.raf = requestAnimationFrame(this.animate)
    const now = performance.now()
    const dt = Math.min(0.05, (now - this.lastRenderAt) / 1000)
    this.lastRenderAt = now

    this.updateTweens(now)
    this.updateCamera(dt)
    this.updateHighlight(now)
    this.updateDrawerAnimation(now)

    this.renderer.render(this.scene, this.camera)

    this.frameCounter++
    if (now - this.lastStatsAt > 500) {
      const fps = Math.round((this.frameCounter * 1000) / (now - this.lastStatsAt))
      this.lastStatsAt = now
      this.frameCounter = 0
      this.onStats?.({ fps, tris: this.renderer.info.render.triangles })
    }
  }

  updateCamera(dt) {
    const k = 1 - Math.exp(-6.5 * dt)
    this.camera.position.lerp(this.cameraGoalPos, k)
    this.cameraTarget.lerp(this.cameraGoalTarget, k)
    this.camera.lookAt(this.cameraTarget)
  }

  updateTweens(now) {
    if (!this.tweens.length) return
    const remaining = []
    for (const tw of this.tweens) {
      const t = Math.min(1, (now - tw.start) / tw.duration)
      tw.onUpdate(tw.ease(t))
      if (t < 1) remaining.push(tw)
      else tw.onComplete?.()
    }
    this.tweens = remaining
  }

  tween(duration, onUpdate, { ease = easeInOutCubic, onComplete } = {}) {
    if (this.reducedMotion || duration <= 0) {
      onUpdate(1)
      onComplete?.()
      return
    }
    this.tweens.push({
      start: performance.now(),
      duration: duration * 1000,
      onUpdate,
      ease,
      onComplete,
    })
  }

  setCamera(preset, { instant = false } = {}) {
    const p = CAMERA_PRESETS[preset]
    if (!p) return
    this.cameraGoalPos.set(...p.pos)
    this.cameraGoalTarget.set(...p.target)
    if (instant || this.reducedMotion) {
      this.camera.position.copy(this.cameraGoalPos)
      this.cameraTarget.copy(this.cameraGoalTarget)
      this.camera.lookAt(this.cameraTarget)
    }
  }

  pop(object, instant) {
    object.visible = true
    if (!object.userData.baseScale) object.userData.baseScale = object.scale.clone()
    const base = object.userData.baseScale
    if (instant || this.reducedMotion) {
      object.scale.copy(base)
      return
    }
    object.scale.set(base.x * 0.001, base.y * 0.001, base.z * 0.001)
    this.tween(
      0.32,
      (t) => {
        const k = Math.max(0.001, easeOutBack(t))
        object.scale.set(base.x * k, base.y * k, base.z * k)
      },
      { ease: (t) => t, onComplete: () => object.scale.copy(base) },
    )
  }

  reveal(name, { instant = false } = {}) {
    const object = this.revealables[name]
    if (!object) return
    object.visible = true
    if (name.endsWith('_Front')) {
      const which = name.includes('Top') ? 'top' : 'bottom'
      this.drawers[which].recess.visible = true
    }
    this.pop(object, instant)
    if (!instant) this.highlightObject(object, 1.5)
  }

  highlightObject(object, seconds = 1.6) {
    if (!object) return
    this.clearHighlight()
    const box = new THREE.BoxHelper(object, 0xc9f27a)
    box.material.transparent = true
    box.material.opacity = 0.85
    box.material.depthTest = false
    box.material.toneMapped = false
    box.renderOrder = 999
    this.scene.add(box)
    this.highlight = { box, object, until: performance.now() + seconds * 1000 }
  }

  clearHighlight() {
    if (!this.highlight) return
    this.scene.remove(this.highlight.box)
    this.highlight.box.geometry.dispose()
    this.highlight.box.material.dispose()
    this.highlight = null
  }

  updateHighlight(now) {
    if (!this.highlight) return
    if (now > this.highlight.until) {
      this.clearHighlight()
      return
    }
    this.highlight.box.setFromObject(this.highlight.object)
    this.highlight.box.material.opacity = 0.55 + Math.sin(now * 0.008) * 0.3
  }

  setGrid(visible, { instant = false } = {}) {
    const target = visible ? 0.6 : 0
    if (instant || this.reducedMotion) {
      this.grid.material.opacity = target
      this.grid.visible = visible
      return
    }
    this.grid.visible = true
    const from = this.grid.material.opacity
    this.tween(
      0.6,
      (t) => {
        this.grid.material.opacity = from + (target - from) * t
      },
      { onComplete: () => { this.grid.visible = visible } },
    )
  }

  setAxes(visible) {
    if (this.axes) this.axes.visible = visible
  }

  thinArm(name, { instant = false } = {}) {
    const arm = this.armMeshes[name]
    if (!arm) return
    const sign = name === 'SN_Arm_L' ? 1 : -1
    if (instant || this.reducedMotion) {
      arm.scale.x = 0.86
      arm.position.x = sign * 0.33
      return
    }
    this.tween(0.4, (t) => {
      arm.scale.x = 1 - 0.14 * t
      arm.position.x = sign * (0.335 - 0.005 * t)
    })
    this.highlightObject(arm, 1.2)
  }

  tiltBack(degrees, { instant = false } = {}) {
    const target = THREE.MathUtils.degToRad(degrees)
    const from = this.backMesh.rotation.x
    if (instant || this.reducedMotion) {
      this.backMesh.rotation.x = target
      return
    }
    this.tween(0.45, (t) => { this.backMesh.rotation.x = from + (target - from) * t })
    this.highlightObject(this.backMesh, 1.2)
  }

  setBodyDepth(depth) {
    this.body.depth = depth
    this.bodyMesh.scale.z = depth / 0.62
    this.bodyMesh.position.z = depth / 2
  }

  setSeatDepth(depth) {
    this.seat.depth = depth
    this.seatMesh.scale.z = depth / 0.62
    this.seatMesh.position.z = depth / 2
  }

  setDrawerDepth(which, depth) {
    const d = this.drawers[which]
    d.depth = depth
    d.box.scale.z = depth / 0.5
    d.box.position.z = depth / 2
  }

  deepenBody({ instant = false } = {}) {
    const from = this.body.depth
    if (instant || this.reducedMotion) {
      this.setBodyDepth(0.68)
      return
    }
    this.tween(0.62, (t) => this.setBodyDepth(from + (0.68 - from) * t))
    this.highlightObject(this.bodyGroup, 1.4)
  }

  deepenSeat({ instant = false } = {}) {
    const from = this.seat.depth
    if (instant || this.reducedMotion) {
      this.setSeatDepth(0.68)
      return
    }
    this.tween(0.5, (t) => this.setSeatDepth(from + (0.68 - from) * t))
    this.highlightObject(this.seatGroup, 1.2)
  }

  deepenDrawers({ instant = false } = {}) {
    if (instant || this.reducedMotion) {
      this.setDrawerDepth('top', 0.56)
      this.setDrawerDepth('bottom', 0.56)
      return
    }
    const from = this.drawers.top.depth
    this.tween(0.5, (t) => {
      const d = from + (0.56 - from) * t
      this.setDrawerDepth('top', d)
      this.setDrawerDepth('bottom', d)
    })
    this.highlightObject(this.drawers.top.group, 1.2)
  }

  moveBack({ instant = false } = {}) {
    const from = this.backMesh.position.z
    if (instant || this.reducedMotion) {
      this.backMesh.position.z = 0.32
      return
    }
    this.tween(0.45, (t) => { this.backMesh.position.z = from + (0.32 - from) * t })
    this.highlightObject(this.backMesh, 1.2)
  }

  bevelBody({ instant = false } = {}) {
    this.setBodyGeometry(this.body.depth, 0.003)
    this.body.beveled = true
    if (!instant) this.highlightObject(this.bodyGroup, 1.4)
  }

  rebevelBody({ instant = false } = {}) {
    this.body.depth = 0.68
    this.setBodyGeometry(0.68, 0.003)
    this.body.beveled = true
    if (!instant) this.highlightObject(this.bodyGroup, 1.4)
  }

  setBodyGeometry(depth, radius) {
    this.bodyMesh.geometry.dispose()
    this.bodyMesh.geometry = new RoundedBoxGeometry(0.6, 0.24, depth, 2, radius)
    this.bodyMesh.scale.z = 1
    this.bodyMesh.position.z = depth / 2
  }

  bevelSeat({ instant = false } = {}) {
    this.seatMesh.geometry.dispose()
    this.seatMesh.geometry = new RoundedBoxGeometry(0.6, 0.08, this.seat.depth, 3, 0.012)
    this.seatMesh.scale.z = 1
    this.seatMesh.position.z = this.seat.depth / 2
    this.seat.beveled = true
    if (!instant) this.highlightObject(this.seatGroup, 1.3)
  }

  bevelLegs({ instant = false } = {}) {
    for (const name of Object.keys(this.legs)) {
      const leg = this.legs[name]
      leg.ring.visible = true
    }
    if (!instant) {
      for (const name of Object.keys(this.legs)) this.highlightObject(this.legs[name].group, 0.7)
    }
  }

  addFront(which, { instant = false } = {}) {
    const d = this.drawers[which]
    d.front.visible = true
    d.recess.visible = true
    this.pop(d.front, instant)
    if (!instant) this.highlightObject(d.front, 1.3)
  }

  addHandle(which, { instant = false } = {}) {
    const d = this.drawers[which]
    d.handle.visible = true
    this.pop(d.handle, instant)
    if (!instant) this.highlightObject(d.handle, 1.3)
  }

  assignMaterial(which, { instant = false } = {}) {
    if (which === 'boucle') {
      for (const m of this.boucleMeshes) m.material = this.mats.boucle
    } else if (which === 'wood') {
      for (const m of this.woodMeshes) m.material = this.mats.wood
    } else if (which === 'leather') {
      for (const m of this.leatherMeshes) m.material = this.mats.leather
      for (const m of this.rivetMeshes) m.material = this.mats.bronze
    }
    if (!instant && which === 'boucle') this.highlightObject(this.seatGroup, 1.2)
  }

  adjustSeat({ instant = false } = {}) {
    const fromY = this.seatMesh.position.y
    const fromS = this.seatMesh.scale.y
    if (instant || this.reducedMotion) {
      this.seatMesh.position.y = -0.005
      this.seatMesh.scale.y = 1.125
      return
    }
    this.tween(0.4, (t) => {
      this.seatMesh.position.y = fromY + (-0.005 - fromY) * t
      this.seatMesh.scale.y = fromS + (1.125 - fromS) * t
    })
    this.highlightObject(this.seatGroup, 1.2)
  }

  setFrame(frame) {
    this.anim.frame = Math.max(1, Math.min(96, frame))
    const top = sampleKeys(TOP_KEYS, this.anim.frame)
    const bottom = sampleKeys(BOTTOM_KEYS, this.anim.frame)
    this.drawers.top.group.position.z = this.drawers.top.baseZ + top
    this.drawers.bottom.group.position.z = this.drawers.bottom.baseZ + bottom
    const now = performance.now()
    if (now - this.lastFrameEmit > 80) {
      this.lastFrameEmit = now
      this.onAnimFrame?.(this.anim.frame)
    }
  }

  playAnimation() {
    this.anim.playing = true
    this.anim.startedAt = performance.now() - ((this.anim.frame - 1) / 30) * 1000
  }

  pauseAnimation() {
    this.anim.playing = false
  }

  updateDrawerAnimation(now) {
    if (!this.anim.playing) return
    const elapsed = (now - this.anim.startedAt) / 1000
    let frame = 1 + elapsed * 30
    if (frame > 96) {
      frame = 1
      this.anim.startedAt = now
    }
    this.setFrame(frame)
  }

  reset() {
    this.tweens = []
    this.clearHighlight()
    this.anim.playing = false
    this.anim.frame = 1

    for (const object of Object.values(this.revealables)) {
      object.visible = false
      object.userData.baseScale = object.userData.baseScale || new THREE.Vector3(1, 1, 1)
      object.scale.copy(object.userData.baseScale)
    }

    this.body.depth = 0.62
    this.body.beveled = false
    this.bodyMesh.geometry.dispose()
    this.bodyMesh.geometry = new THREE.BoxGeometry(0.6, 0.24, 0.62)
    this.bodyMesh.scale.set(1, 1, 1)
    this.bodyMesh.position.set(0, 0, 0.31)
    this.bodyMesh.material = this.mats.clay

    this.seat.depth = 0.62
    this.seat.beveled = false
    this.seatMesh.geometry.dispose()
    this.seatMesh.geometry = new THREE.BoxGeometry(0.6, 0.08, 0.62)
    this.seatMesh.scale.set(1, 1, 1)
    this.seatMesh.position.set(0, 0, 0.31)
    this.seatMesh.material = this.mats.clay

    this.backMesh.position.set(0, 0.64, 0.26)
    this.backMesh.rotation.x = THREE.MathUtils.degToRad(11)
    this.backMesh.material = this.mats.clay

    for (const arm of Object.values(this.armMeshes)) {
      const sign = arm.name === 'SN_Arm_L' ? 1 : -1
      arm.position.set(sign * 0.335, 0.54, 0)
      arm.scale.set(1, 1, 1)
      arm.material = this.mats.clay
    }

    for (const leg of Object.values(this.legs)) {
      leg.ring.visible = false
      leg.mesh.material = this.mats.clay
      leg.ring.material = this.mats.clay
    }

    for (const d of Object.values(this.drawers)) {
      d.depth = 0.5
      d.box.geometry.dispose()
      d.box.geometry = new THREE.BoxGeometry(0.27, 0.16, 0.5)
      d.box.scale.set(1, 1, 1)
      d.box.position.set(0, 0, 0.25)
      d.box.material = this.mats.clay
      d.front.material = this.mats.clay
      d.recess.visible = false
      d.handle.visible = false
      d.handle.scale.set(1, 1, 1)
      d.group.position.set(d.group.position.x, 0.235, d.baseZ)
    }

    for (const strap of this.leatherMeshes) strap.material = this.mats.clay
    for (const rivet of this.rivetMeshes) rivet.material = this.mats.clay

    this.grid.material.opacity = 0.6
    this.grid.visible = true
    this.setAxes(true)
    this.setCamera('intro', { instant: true })
    this.setFrame(1)
  }

  snapshot(preset = 'current') {
    const savedPos = this.camera.position.clone()
    const savedQuat = this.camera.quaternion.clone()
    const savedTarget = this.cameraTarget.clone()
    const savedAspect = this.camera.aspect
    const savedSize = this.renderer.getSize(new THREE.Vector2())
    const savedRatio = this.renderer.getPixelRatio()
    if (preset !== 'current') {
      const p = CAMERA_PRESETS[preset]
      if (p) {
        this.camera.position.set(...p.pos)
        this.cameraTarget.set(...p.target)
        this.camera.lookAt(this.cameraTarget)
      }
    }
    this.renderer.setPixelRatio(1)
    this.renderer.setSize(640, 360, false)
    this.camera.aspect = 640 / 360
    this.camera.updateProjectionMatrix()
    this.renderer.render(this.scene, this.camera)
    const canvas = document.createElement('canvas')
    canvas.width = 640
    canvas.height = 360
    canvas.getContext('2d').drawImage(this.renderer.domElement, 0, 0, 640, 360)
    const data = canvas.toDataURL('image/jpeg', 0.84)

    this.renderer.setPixelRatio(savedRatio)
    this.renderer.setSize(savedSize.x, savedSize.y, false)
    this.camera.aspect = savedAspect
    this.camera.updateProjectionMatrix()
    if (preset !== 'current') {
      this.camera.position.copy(savedPos)
      this.camera.quaternion.copy(savedQuat)
      this.cameraTarget.copy(savedTarget)
      this.camera.lookAt(this.cameraTarget)
    }
    this.renderer.render(this.scene, this.camera)
    return data
  }

  captureFrames(frames) {
    const wasPlaying = this.anim.playing
    const previous = this.anim.frame
    this.pauseAnimation()
    const images = frames.map((frame) => {
      this.setFrame(frame)
      return this.snapshot('current')
    })
    this.setFrame(previous)
    if (wasPlaying) this.playAnimation()
    return images
  }

  buildAnimationClip() {
    const topFrames = [1, 24, 44, 64, 96]
    const bottomFrames = [1, 9, 32, 52, 72, 96]
    const topTimes = topFrames.map((f) => (f - 1) / 30)
    const bottomTimes = bottomFrames.map((f) => (f - 1) / 30)
    const topValues = topFrames.flatMap((f) => [0.15, 0.235, -0.31 + sampleKeys(TOP_KEYS, f)])
    const bottomValues = bottomFrames.flatMap((f) => [-0.15, 0.235, -0.31 + sampleKeys(BOTTOM_KEYS, f)])
    const topTrack = new THREE.VectorKeyframeTrack('SN_Drawer_Top.position', topTimes, topValues)
    const bottomTrack = new THREE.VectorKeyframeTrack('SN_Drawer_Bottom.position', bottomTimes, bottomValues)
    const clip = new THREE.AnimationClip('SN_Act_Drawers', 95 / 30, [topTrack, bottomTrack])
    clip.resetDuration()
    return clip
  }

  async exportGLB() {
    const previousFrame = this.anim.frame
    const wasPlaying = this.anim.playing
    this.pauseAnimation()
    this.setFrame(1)
    const clip = this.buildAnimationClip()
    const exporter = new GLTFExporter()
    const glb = await new Promise((resolve, reject) => {
      exporter.parse(
        this.root,
        resolve,
        reject,
        { binary: true, animations: [clip], onlyVisible: true, truncateDrawRange: true },
      )
    })
    this.setFrame(previousFrame)
    if (wasPlaying) this.playAnimation()
    return new Blob([glb], { type: 'model/gltf-binary' })
  }

  highlightByName(name) {
    const object = this.revealables[name]
    if (object) this.highlightObject(object, 1.8)
  }

  dispose() {
    this.disposed = true
    cancelAnimationFrame(this.raf)
    this.resizeObserver?.disconnect()
    this.clearHighlight()
    this.scene.traverse((obj) => {
      if (obj.geometry) obj.geometry.dispose()
      if (obj.material) {
        const materials = Array.isArray(obj.material) ? obj.material : [obj.material]
        for (const m of materials) {
          for (const key of Object.keys(m)) {
            const value = m[key]
            if (value && value.isTexture) value.dispose()
          }
          m.dispose()
        }
      }
    })
    this.renderer.dispose()
    this.renderer.domElement.remove()
  }
}

export { CAMERA_PRESETS, sampleKeys, TOP_KEYS, BOTTOM_KEYS }
