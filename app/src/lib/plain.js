// O que cada ação da IA quer dizer para quem está olhando.
export const TOOL_LABELS = {
  add_animal: 'Colocar animal',
  add_armature: 'Criar esqueleto',
  add_audio: 'Pôr áudio na cena',
  add_body: 'Criar corpo',
  add_building: 'Criar prédio',
  add_camera: 'Posicionar câmera',
  add_face: 'Criar rosto',
  add_hair: 'Criar cabelo',
  add_human: 'Criar pessoa',
  add_light: 'Acender luz',
  add_modifier: 'Dar acabamento',
  add_module: 'Montar peça pronta',
  add_monster: 'Criar monstro',
  add_motion_sound: 'Sonorizar o movimento',
  add_part: 'Colocar peça do acervo',
  add_primitive: 'Criar forma',
  add_rigid_body: 'Dar peso à peça',
  add_shape: 'Modelar peça',
  add_sound: 'Pôr som',
  add_vehicle: 'Criar veículo',
  analyze_mesh: 'Conferir a malha',
  animate_animal: 'Animar animal',
  animate_monster: 'Animar monstro',
  assign_material: 'Aplicar material',
  bake_physics: 'Calcular a física',
  bind_armature: 'Prender ao esqueleto',
  boolean_op: 'Recortar ou unir peças',
  build_house: 'Construir casa',
  build_layout: 'Montar o cenário',
  capture_viewport: 'Olhar o resultado',
  configure_scene: 'Ajustar a cena',
  control_playback: 'Tocar ou pausar a animação',
  create_material: 'Criar material',
  delete_object: 'Apagar peça',
  download_model: 'Baixar modelo pronto',
  download_texture: 'Baixar textura',
  drive_vehicle: 'Dirigir veículo',
  duplicate_object: 'Repetir peça',
  edit_building: 'Mudar o prédio',
  edit_faces: 'Esculpir detalhes',
  edit_house: 'Mudar a casa',
  edit_human: 'Mudar a pessoa',
  edit_module: 'Mudar a peça',
  edit_monster: 'Mudar o monstro',
  edit_sound: 'Mudar o som',
  edit_vehicle: 'Mudar o veículo',
  export_model: 'Exportar',
  export_video: 'Gravar vídeo',
  orbit_camera: 'Girar a câmera em volta',
  find_model: 'Procurar modelo pronto',
  find_part: 'Procurar no acervo',
  find_sound: 'Procurar som',
  find_texture: 'Procurar textura',
  generate_mesh: 'Transformar foto em 3D',
  generate_voice: 'Gravar voz',
  group_objects: 'Agrupar peças',
  import_model: 'Trazer modelo para a cena',
  inspect_face: 'Conferir o rosto',
  keyframe_object: 'Animar peça',
  lip_sync: 'Sincronizar a fala',
  lip_sync_face: 'Mexer a boca com a fala',
  list_voices: 'Procurar vozes',
  make_low_poly: 'Deixar a peça mais leve',
  make_version: 'Guardar outra versão',
  pose_bone: 'Mudar a pose',
  python_exec: 'Fazer um ajuste especial',
  refine_mesh: 'Limpar a malha',
  render_camera: 'Fotografar a cena',
  scene_digest: 'Conferir a cena',
  set_environment: 'Preparar luz e ambiente',
  set_face_pose: 'Mudar a expressão',
  set_frame: 'Ir para um momento da animação',
  set_light: 'Ajustar a luz',
  set_shading: 'Mudar a vista',
  set_transform: 'Mover ou redimensionar',
  snap_to: 'Encaixar peça',
  update_plan: 'Atualizar o plano',
  use_skill: 'Consultar uma receita',
  uv_unwrap: 'Preparar a superfície',
  wear_item: 'Vestir',
  web_fetch: 'Ler uma página',
  web_search: 'Pesquisar na internet',
}

// Bastidor: o plano tem cartão próprio, e conferir a cena não muda nada nela.
const BACKSTAGE = new Set(['update_plan', 'scene_digest'])

export function isBackstage(tool) {
  return BACKSTAGE.has(tool)
}

export function toolLabel(tool) {
  return TOOL_LABELS[tool] || 'Trabalhar na cena'
}

// SN_Mat_MadeiraClara → Madeira Clara; SN_Mat_Couro_17181A → Couro
export function plainName(name) {
  return String(name ?? '')
    .replace(/^(SN_Mat_.+?)_[0-9A-F]{6}$/, '$1')
    .replace(/^SN_(?:Mat_|Act_|Som_)?/, '')
    .replace(/_/g, ' ')
    .replace(/(\p{Ll})(\p{Lu})/gu, '$1 $2')
    .trim()
}

export function plainText(text) {
  return String(text ?? '').replace(/`?\b(SN_\w+)`?/g, (_all, name) => plainName(name))
}

// De quem é a ação: só o nome da peça ou o que foi procurado, sem coordenada.
export function toolTarget(args) {
  const { name, object, target, armature, objects, query, character } = args || {}
  const list = Array.isArray(objects) ? objects.filter((item) => typeof item === 'string') : []
  const found = [name, object, target, armature, query, character].find((value) => typeof value === 'string' && value && value !== 'none')
  const text = found ? plainName(found) : list.slice(0, 3).map(plainName).join(', ') + (list.length > 3 ? ` e mais ${list.length - 3}` : '')
  return text.length > 60 ? text.slice(0, 60) + '…' : text
}

// opencode/deepseek-v4.1-flash-free → deepseek-v4.1-flash (grátis)
export function modelLabel(model) {
  const short = String(model || '').split('/').pop()
  return short.replace(/[-:]free$/, ' (grátis)')
}
