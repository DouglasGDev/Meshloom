export const CHAPTERS = [
  { at: 0, label: 'Brief' },
  { at: 2.9, label: 'Plano' },
  { at: 4.9, label: 'Prep' },
  { at: 6.95, label: 'Blockout' },
  { at: 10.2, label: 'Proporção' },
  { at: 13.4, label: 'Refino' },
  { at: 16.2, label: 'Correção' },
  { at: 21.2, label: 'Gavetas' },
  { at: 24.3, label: 'Materiais' },
  { at: 29.5, label: 'Validação' },
  { at: 33.1, label: 'Animação' },
  { at: 36.7, label: 'Export' },
]

export const PLAN_ITEMS = [
  { id: 'prep', label: 'Preparar cena e câmera' },
  { id: 'blockout', label: 'Blockout de volumes' },
  { id: 'proportions', label: 'Conferir proporções contra a referência' },
  { id: 'refine', label: 'Refinar corpo, assento, braços e pés' },
  { id: 'drawers', label: 'Construir gavetas e puxadores' },
  { id: 'materials', label: 'Materiais PBR' },
  { id: 'validate', label: 'Validar em 3 vistas' },
  { id: 'animate', label: 'Animar abertura das gavetas' },
  { id: 'export', label: 'Exportar GLB + verificar reimportação' },
]

const CORRECTION = 'As gavetas precisam ser mais fundas e com puxador de couro.'
const PARTS = [
  'SN_Leg_FL',
  'SN_Leg_FR',
  'SN_Leg_BL',
  'SN_Leg_BR',
  'SN_Body',
  'SN_Seat',
  'SN_Back',
  'SN_Arm_L',
  'SN_Arm_R',
  'SN_Drawer_Top',
  'SN_Drawer_Bottom',
]

let seq = 0
function tool(events, opts) {
  const toolId = `tc_${String(++seq).padStart(3, '0')}`
  const { at, dur, name, target, args, ms, result, fx = [], rev, focus, progressTotal } = opts
  events.push({
    at, kind: 'toolStart', toolId, name, target, args, ms, dur, focus, progressTotal,
  })
  events.push({
    at: at + dur, kind: 'toolDone', toolId, name, target, args, ms, result, fx, rev,
  })
  return toolId
}

function buildTimeline() {
  const e = []

  e.push({ at: 0, kind: 'session' })
  e.push({
    at: 0.05,
    kind: 'user',
    id: 'u_prompt',
    text: 'Modela com profundidade e anima a abertura das gavetas.',
    image: '/reference.png',
    attachmentLabel: 'referencia.jpg',
  })
  e.push({ at: 0.2, kind: 'narration', text: 'Poltrona baixa, vista 3/4. Vou ler a referência antes de tocar na cena.' })
  e.push({
    at: 0.8,
    kind: 'brief',
    image: '/reference.png',
    parts: '4 pés · corpo/gaveteiro · assento · encosto · 2 braços · 2 frentes · 2 puxadores',
    materials: 'bouclé creme · nogueira · couro escuro',
    proportions: 'L 0,88 · P 0,74 · assento 0,52 (A = 1,00)',
    dims: '0,74 × 0,62 corpo × 0,84 m · assento 0,44 m',
    uncertainty: 'profundidade das gavetas; inclinação do encosto',
  })

  e.push({
    at: 2.9,
    kind: 'narration',
    text: 'Vejo 0,74 m de largura, dois gavetões sob o assento e puxadores de couro. Vou assumir 0,62 m de profundidade e 0,44 m de altura de assento; começo pelo blockout para você conferir as proporções.',
  })
  e.push({ at: 3.4, kind: 'plan' })

  e.push({ at: 4.9, kind: 'stage', key: 'prep' })
  e.push({ at: 5.0, kind: 'narration', text: 'Vou criar a coleção Meshloom, ajustar a unidade para metros e enquadrar a câmera em 3/4. Nada de geometria ainda.' })
  tool(e, {
    at: 5.2, dur: 0.35, name: 'ensure_collection', target: 'Scene',
    args: { name: 'Meshloom', unit: 'METERS' }, ms: 38,
    result: 'coleção criada · unidade metros', rev: 19,
  })
  tool(e, {
    at: 5.65, dur: 0.35, name: 'set_shading', target: 'Viewport3D',
    args: { mode: 'solid', grid: true }, ms: 21,
    result: 'solid + grid', rev: 20,
    fx: [['grid', true]],
  })
  tool(e, {
    at: 6.1, dur: 0.75, name: 'frame_view', target: 'Camera',
    args: { view: 'iso', margin: 0.15, animated_ms: 300 }, ms: 62,
    result: 'câmera 3/4 · margem 0,15', rev: 21,
    fx: [['focus', 'wide']],
  })

  e.push({ at: 6.95, kind: 'stage', key: 'blockout' })
  e.push({
    at: 7.05,
    kind: 'narration',
    text: 'Vou bloquear os volumes principais em 11 peças: quatro pés, o corpo, o assento, o encosto, dois braços e as duas caixas de gaveta. Cada peça aparece com 120 ms de intervalo para você acompanhar.',
  })
  const blockId = tool(e, {
    at: 7.3, dur: 2.1, name: 'build_blockout', target: 'SN_Chair',
    args: { group: 'SN_Chair', stagger_ms: 120, reveal: 'pop', parts: 11 }, ms: 2400,
    result: '+11 objetos · 2,4 s', rev: 23, progressTotal: 11,
  })
  PARTS.forEach((name, i) => {
    e.push({
      at: 7.45 + i * 0.14,
      kind: 'part',
      toolId: blockId,
      name,
      index: i + 1,
      total: 11,
    })
  })
  e.push({ at: 9.7, kind: 'checkpoint', label: 'Blockout completo', rev: 23, preset: 'wide' })

  e.push({ at: 10.2, kind: 'stage', key: 'proportions' })
  e.push({ at: 10.3, kind: 'narration', text: 'Vou conferir a vista 3/4 contra a foto antes de refinar. Quero comparar largura, profundidade e altura do assento.' })
  tool(e, {
    at: 10.6, dur: 0.45, name: 'capture_viewport', target: 'SN_Chair',
    args: { view: 'iso', width_px: 768, label: 'blockout 3/4' }, ms: 84,
    result: '768 px · 84 ms', rev: 23, focus: 'wide',
  })
  e.push({ at: 11.05, kind: 'capture', label: 'blockout 3/4', preset: 'wide' })

  e.push({
    at: 11.4,
    kind: 'narration',
    text: 'A silhueta está próxima, mas os braços estão 0,01 m grossos demais e o encosto está 2° mais vertical que a foto. Vou ajustar a espessura para 0,06 m e a inclinação para 13°.',
  })
  tool(e, {
    at: 12.0, dur: 0.35, name: 'set_transform', target: 'SN_Arm_L',
    args: { object: 'SN_Arm_L', scale: [0.86, 1, 1], apply_scale: true }, ms: 11,
    result: 'espessura 0,07 → 0,06 m', rev: 24, fx: [['thinArm', 'SN_Arm_L']],
  })
  tool(e, {
    at: 12.45, dur: 0.35, name: 'set_transform', target: 'SN_Arm_R',
    args: { object: 'SN_Arm_R', scale: [0.86, 1, 1], apply_scale: true }, ms: 11,
    result: 'espessura 0,07 → 0,06 m', rev: 25, fx: [['thinArm', 'SN_Arm_R']],
  })
  tool(e, {
    at: 12.9, dur: 0.35, name: 'set_transform', target: 'SN_Back',
    args: { object: 'SN_Back', rotation_deg: [-13, 0, 0] }, ms: 9,
    result: 'inclinação 11° → 13°', rev: 26, fx: [['tiltBack', 13]],
  })

  e.push({ at: 13.4, kind: 'stage', key: 'refine' })
  e.push({
    at: 13.5,
    kind: 'narration',
    text: 'Vou chanfrar as arestas do corpo em 3 mm e do assento em 8 mm, com dois segmentos. Isso pega luz nas bordas e tira o aspecto de caixa. Os pés ficam retos nesta passada; arredondo a base em 3 mm.',
  })
  tool(e, {
    at: 13.8, dur: 0.45, name: 'add_modifier', target: 'SN_Body',
    args: { object: 'SN_Body', type: 'BEVEL', params: { width_m: 0.003, segments: 2, angle_deg: 30 }, apply: true }, ms: 48,
    result: 'BEVEL aplicado · 3 mm', rev: 27, fx: [['bevelBody']],
  })
  tool(e, {
    at: 14.35, dur: 0.5, name: 'add_modifier', target: 'SN_Seat',
    args: { object: 'SN_Seat', type: 'BEVEL', params: { width_m: 0.008, segments: 3 } }, ms: 66,
    result: 'BEVEL + SUBSURF · 8 mm', rev: 28, fx: [['bevelSeat']],
  })
  tool(e, {
    at: 14.95, dur: 0.55, name: 'add_modifier', target: 'SN_Leg_*',
    args: { objects: ['SN_Leg_FL', 'SN_Leg_FR', 'SN_Leg_BL', 'SN_Leg_BR'], width_m: 0.003, segments: 2 }, ms: 72,
    result: '4 pés · base 3 mm', rev: 29, fx: [['bevelLegs']],
  })
  e.push({ at: 15.65, kind: 'checkpoint', label: 'Refino concluído', rev: 29, preset: 'wide' })

  e.push({ at: 16.2, kind: 'stage', key: 'refine' })
  e.push({ at: 16.2, kind: 'user', id: 'u_correction', text: CORRECTION, scripted: true })
  e.push({ at: 16.25, kind: 'queue', id: 'q_correction', text: CORRECTION, scripted: true })
  e.push({ at: 16.8, kind: 'queueApplied', id: 'q_correction' })
  e.push({
    at: 17.0,
    kind: 'narration',
    text: 'Entendido: gavetas mais fundas e puxadores de couro. Vou aumentar a profundidade da gaveta de 0,50 para 0,56 m e do corpo de 0,62 para 0,68 m, sempre estendendo para trás para a frente das gavetas não sair do lugar. Os puxadores ficam para a etapa de materiais. O resto do plano continua.',
  })
  e.push({
    at: 17.0,
    kind: 'planNote',
    notes: { refine: 'gavetas 0,56 m · puxadores de couro', materials: 'couro' },
  })
  e.push({ at: 17.6, kind: 'checkpoint', label: 'Antes de aprofundar', rev: 29, preset: 'wide' })

  e.push({ at: 18.1, kind: 'annotation', text: 'frente fixa · profundidade para trás' })
  e.push({
    at: 18.1,
    kind: 'narration',
    text: 'Primeiro o corpo: vou estender a face traseira em 6 cm, e o assento junto, para o corpo ir de 0,62 para 0,68 m. O encosto acompanha para trás. As gavetas ganham os mesmos 6 cm no fundo, não na frente — assim a frente e os puxadores não saem do lugar. Depois refaço o chanfro do corpo, porque o anterior estava aplicado.',
  })
  tool(e, {
    at: 18.3, dur: 0.6, name: 'edit_faces', target: 'SN_Body',
    args: { object: 'SN_Body', select: { normal: [0, 1, 0], tolerance_deg: 10 }, op: 'extrude', depth_m: 0.06 }, ms: 54,
    result: '+6 cm na face traseira', rev: 30, focus: 'body', fx: [['deepenBody']],
  })
  tool(e, {
    at: 19.0, dur: 0.45, name: 'edit_faces', target: 'SN_Seat',
    args: { object: 'SN_Seat', select: { normal: [0, 1, 0], tolerance_deg: 10 }, op: 'extrude', depth_m: 0.06 }, ms: 41,
    result: '+6 cm no fundo', rev: 31, focus: 'seat', fx: [['deepenSeat']],
  })
  tool(e, {
    at: 19.55, dur: 0.35, name: 'set_transform', target: 'SN_Back',
    args: { object: 'SN_Back', location_m: [0, 0.32, 0.64] }, ms: 8,
    result: 'encosto +6 cm', rev: 32, focus: 'back', fx: [['moveBack']],
  })
  tool(e, {
    at: 20.0, dur: 0.5, name: 'edit_faces', target: 'SN_Drawer_*',
    args: { objects: ['SN_Drawer_Top', 'SN_Drawer_Bottom'], select: { normal: [0, 1, 0] }, op: 'extrude', depth_m: 0.06 }, ms: 47,
    result: '2 caixas · +6 cm no fundo', rev: 33, focus: 'drawers', fx: [['deepenDrawers']],
  })
  tool(e, {
    at: 20.6, dur: 0.35, name: 'add_modifier', target: 'SN_Body',
    args: { object: 'SN_Body', type: 'BEVEL', params: { width_m: 0.003, segments: 2, angle_deg: 30 }, apply: true }, ms: 39,
    result: 'BEVEL refeito · 3 mm', rev: 34, focus: 'body', fx: [['rebevelBody']],
  })

  e.push({ at: 21.05, kind: 'annotation', text: '' })
  e.push({ at: 21.1, kind: 'narration', text: 'Agora as frentes, como filhas das caixas para animarem junto. Cada frente fica 2 mm menor que a abertura, com 4 mm de folga entre elas.' })
  e.push({ at: 21.2, kind: 'stage', key: 'drawers' })
  tool(e, {
    at: 21.3, dur: 0.45, name: 'add_primitive', target: 'SN_Drawer_Top_Front',
    args: { type: 'cube', name: 'SN_Drawer_Top_Front', dimensions_m: [0.296, 0.018, 0.17], parent: 'SN_Drawer_Top' }, ms: 24,
    result: '1 objeto · filho da caixa', rev: 35, focus: 'drawers', fx: [['addFront', 'top']],
  })
  tool(e, {
    at: 21.85, dur: 0.45, name: 'add_primitive', target: 'SN_Drawer_Bottom_Front',
    args: { type: 'cube', name: 'SN_Drawer_Bottom_Front', dimensions_m: [0.296, 0.018, 0.17], parent: 'SN_Drawer_Bottom' }, ms: 24,
    result: '1 objeto · filho da caixa', rev: 36, focus: 'drawers', fx: [['addFront', 'bottom']],
  })
  e.push({
    at: 22.4,
    kind: 'narration',
    text: 'Os puxadores serão tiras de couro de 0,12 × 0,025 × 0,035 m, presas à frente de cada gaveta. Vou criar a alça como um cubo arredondado por bevel e parental à frente.',
  })
  tool(e, {
    at: 22.55, dur: 0.4, name: 'add_primitive', target: 'SN_Handle_Top',
    args: { type: 'cube', name: 'SN_Handle_Top', dimensions_m: [0.12, 0.025, 0.035], parent: 'SN_Drawer_Top_Front' }, ms: 31,
    result: 'alça + bevel 8 mm', rev: 37, focus: 'drawers', fx: [['addHandle', 'top']],
  })
  tool(e, {
    at: 23.05, dur: 0.4, name: 'add_primitive', target: 'SN_Handle_Bottom',
    args: { type: 'cube', name: 'SN_Handle_Bottom', dimensions_m: [0.12, 0.025, 0.035], parent: 'SN_Drawer_Bottom_Front' }, ms: 31,
    result: 'alça + bevel 8 mm', rev: 38, focus: 'drawers', fx: [['addHandle', 'bottom']],
  })
  e.push({
    at: 23.55,
    kind: 'narration',
    text: 'A árvore agora mostra a hierarquia: a gaveta carrega a frente, e a frente carrega o puxador. É isso que faz a animação funcionar depois.',
  })
  e.push({ at: 23.8, kind: 'checkpoint', label: 'Gavetas e puxadores', rev: 38, preset: 'drawers' })

  e.push({ at: 24.3, kind: 'stage', key: 'materials' })
  e.push({
    at: 24.35,
    kind: 'narration',
    text: 'Vou criar três materiais: bouclé creme no assento, encosto e braços; nogueira no corpo, pés e frentes; couro escuro nos puxadores. O bouclé leva um bump de ruído fino para pegar a luz.',
  })
  tool(e, {
    at: 24.55, dur: 0.3, name: 'create_material', target: 'SN_Mat_Boucle',
    args: { name: 'SN_Mat_Boucle', preset: 'fabric', base_color: '#E8E1D5', roughness: 0.88, sheen: 0.5, bump: { type: 'noise', scale: 180, strength: 0.18 } }, ms: 28,
    result: 'PBR + sheen + bump', rev: 44,
  })
  tool(e, {
    at: 24.95, dur: 0.3, name: 'create_material', target: 'SN_Mat_Walnut',
    args: { name: 'SN_Mat_Walnut', preset: 'wood', base_color: '#5A3A26', roughness: 0.45 }, ms: 31,
    result: 'PBR + grão procedural', rev: 45,
  })
  tool(e, {
    at: 25.35, dur: 0.3, name: 'create_material', target: 'SN_Mat_Leather',
    args: { name: 'SN_Mat_Leather', preset: 'leather', base_color: '#2B2320', roughness: 0.55, sheen: 0.2 }, ms: 27,
    result: 'PBR + sheen', rev: 46,
  })
  tool(e, {
    at: 25.75, dur: 0.55, name: 'assign_material', target: 'SN_Seat · SN_Back · SN_Arm_*',
    args: { objects: ['SN_Seat', 'SN_Back', 'SN_Arm_L', 'SN_Arm_R'], material: 'SN_Mat_Boucle' }, ms: 12,
    result: '4 objetos · bouclé creme', rev: 51, focus: 'wide', fx: [['assign', 'boucle'], ['grid', false]],
  })
  tool(e, {
    at: 26.4, dur: 0.55, name: 'assign_material', target: 'SN_Body · SN_Leg_* · SN_Drawer_*',
    args: { objects: ['SN_Body', 'SN_Leg_FL', 'SN_Leg_FR', 'SN_Leg_BL', 'SN_Leg_BR', 'SN_Drawer_Top', 'SN_Drawer_Bottom'], material: 'SN_Mat_Walnut' }, ms: 14,
    result: '9 objetos · nogueira', rev: 56, focus: 'wide', fx: [['assign', 'wood']],
  })
  tool(e, {
    at: 27.05, dur: 0.5, name: 'assign_material', target: 'SN_Handle_*',
    args: { objects: ['SN_Handle_Top', 'SN_Handle_Bottom'], material: 'SN_Mat_Leather' }, ms: 9,
    result: '2 alças · couro escuro', rev: 61, focus: 'drawers', fx: [['assign', 'leather']],
  })
  tool(e, {
    at: 27.65, dur: 0.45, name: 'capture_viewport', target: 'SN_Chair',
    args: { view: 'iso', width_px: 768, label: 'materiais' }, ms: 78,
    result: '768 px · 78 ms', rev: 61, focus: 'wide',
  })
  e.push({ at: 28.1, kind: 'capture', label: 'Materiais aplicados', preset: 'wide' })
  e.push({
    at: 28.25,
    kind: 'narration',
    text: 'O bouclé está legível, mas o assento está muito plano: a foto mostra uma compressão de 1 cm no centro. Vou aumentar a altura do assento para 0,09 m e baixar o centro 0,005 m, mantendo o topo em 0,44 m.',
  })
  tool(e, {
    at: 28.55, dur: 0.45, name: 'set_transform', target: 'SN_Seat',
    args: { object: 'SN_Seat', height_m: 0.09, center_offset_m: -0.005 }, ms: 22,
    result: 'topo 0,44 m preservado', rev: 62, focus: 'seat', fx: [['adjustSeat']],
  })
  e.push({ at: 29.1, kind: 'checkpoint', label: 'Materiais aplicados', rev: 62, preset: 'wide' })

  e.push({ at: 29.5, kind: 'stage', key: 'validate' })
  e.push({
    at: 29.6,
    kind: 'narration',
    text: 'Vou validar a malha e capturar frente e 3/4. Quero conferir manifold, normais, escala, contagem de polígonos e as dimensões externas.',
  })
  tool(e, {
    at: 29.9, dur: 0.8, name: 'validate_mesh', target: 'SN_Chair',
    args: { objects: ['all'], checks: ['manifold', 'normals', 'degenerate', 'scale', 'polycount', 'bbox', 'uv', 'material_slots'], expected_dimensions_m: { object: 'SN_Chair', dims: [0.74, 0.76, 0.84] }, tolerance_m: 0.01 }, ms: 212,
    result: '3 avisos · 18.420 tris', rev: 71, focus: 'wide',
  })
  e.push({ at: 30.7, kind: 'validation', pass: false, rev: 71 })
  e.push({
    at: 31.2,
    kind: 'narration',
    text: 'A validação achou uma face degenerada no puxador de baixo e duas UVs não abertas. Vou dissolver a face e abrir as UVs antes de fechar.',
  })
  tool(e, {
    at: 31.5, dur: 0.6, name: 'edit_faces', target: 'SN_Handle_Bottom',
    args: { object: 'SN_Handle_Bottom', op: 'dissolve_degenerate', plus: 'smart_uv_project' }, ms: 64,
    result: '1 face dissolvida · 2 UVs abertas', rev: 72, focus: 'drawers', fx: [['highlight', 'SN_Handle_Bottom']],
  })
  tool(e, {
    at: 32.2, dur: 0.7, name: 'validate_mesh', target: 'SN_Chair',
    args: { objects: ['all'], checks: ['manifold', 'normals', 'degenerate', 'scale', 'polycount', 'bbox', 'uv', 'material_slots'] }, ms: 198,
    result: 'pass · 15 objetos · 18.420 tris', rev: 74, focus: 'wide',
  })
  e.push({ at: 32.9, kind: 'validation', pass: true, rev: 74 })
  e.push({
    at: 33.0,
    kind: 'narration',
    text: 'Agora a animação. Vou animar a gaveta de cima abrindo 0,30 m em 23 frames, segurando aberta e voltando; a de baixo entra 8 frames depois. 30 fps, frames 1 a 96.',
  })

  e.push({ at: 33.1, kind: 'stage', key: 'animate' })
  tool(e, {
    at: 33.2, dur: 0.45, name: 'keyframe_channel', target: 'SN_Drawer_Top',
    args: { object: 'SN_Drawer_Top', path: 'location', axis: 'y', action: 'SN_Act_Drawers', fps: 30, keys: 4 }, ms: 18,
    result: '4 chaves · BACK na saída', rev: 76,
  })
  tool(e, {
    at: 33.75, dur: 0.45, name: 'keyframe_channel', target: 'SN_Drawer_Bottom',
    args: { object: 'SN_Drawer_Bottom', path: 'location', axis: 'y', action: 'SN_Act_Drawers', fps: 30, keys: 4, offset_frames: 8 }, ms: 17,
    result: '4 chaves · offset 8 frames', rev: 78,
  })
  tool(e, {
    at: 34.3, dur: 0.3, name: 'play_animation', target: 'Viewport3D',
    args: { mode: 'play', start: 1, end: 96, loop: true }, ms: 6,
    result: 'playback no viewport', rev: 78, focus: 'animation', fx: [['playAnimation']],
  })
  e.push({ at: 35.0, kind: 'narration', text: 'Vou conferir três frames: fechado, aberto e meio do retorno.' })
  e.push({
    at: 35.3,
    kind: 'frames',
    frames: [1, 24, 52],
    labels: ['frame 1 · fechado', 'frame 24 · aberto', 'frame 52 · retorno'],
  })

  e.push({
    at: 36.5,
    kind: 'narration',
    text: 'Vou exportar o GLB com a animação das gavetas e deixar o arquivo disponível no cartão final.',
  })
  e.push({ at: 36.7, kind: 'stage', key: 'export' })
  tool(e, {
    at: 36.8, dur: 1.0, name: 'export_asset', target: 'SN_Chair',
    args: { format: 'glb', path: 'exports/SN_Chair.glb', apply_modifiers: true, include_animations: true }, ms: 1840,
    result: 'SN_Chair.glb · 15 objetos · SN_Act_Drawers', rev: 88, focus: 'wide',
  })
  e.push({ at: 38.0, kind: 'final' })

  e.forEach((ev, i) => { ev._seq = i })
  e.sort((a, b) => a.at - b.at || a._seq - b._seq)
  return e
}

export const TIMELINE = buildTimeline()
export const DURATION = Math.max(...TIMELINE.map((e) => e.at)) + 0.4
export const CORRECTION_TEXT = CORRECTION
