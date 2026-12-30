"""Desfazer e refazer pelo app, um passo por ação da IA ou do painel."""

import re

import bpy

from . import parts, scene, tools

STEPS = 100

# Sem janela só as tools mexem na cena, então a lista daqui acompanha a pilha do Blender.
# Com janela há também o que o usuário faz à mão: quem sabe o que desfazer é o Blender.
_past = {"ready": False, "done": [], "undone": []}


def _push(label):
    try:
        return "FINISHED" in bpy.ops.ed.undo_push(message=f"Meshloom: {label}"[:60])
    except RuntimeError:  # a ação deu certo; ficar sem o ponto de volta não a desfaz
        return False


def begin():
    """Guarda o ponto de partida: sem ele, desfazer a primeira ação não teria para onde voltar."""
    if _past["ready"]:
        return
    if bpy.app.background:
        bpy.context.preferences.edit.undo_steps = STEPS
    _past.update(ready=_push("início"), done=[], undone=[])


def reset():
    """Outro projeto aberto: os passos da cena anterior não valem nele."""
    _past.update(ready=False, done=[], undone=[])


def record(label):
    """Depois da ação, nunca antes: o Blender volta do passo atual para o anterior."""
    label = re.split(r"[.:;]\s", label, maxsplit=1)[0].rstrip(".")[:80]  # o resumo da tool é longo para um botão
    if not _push(label):
        return
    _past["done"] = (_past["done"] + [label])[-(STEPS - 2):]
    _past["undone"] = []


def state():
    """O que cada botão faria agora; vazio quando não há nada."""
    if not bpy.app.background:
        return {"undo": "último passo", "redo": "último passo desfeito"}
    return {key: _past[side][-1] if _past[side] else "" for key, side in (("undo", "done"), ("redo", "undone"))}


def _step(args, operator, source, target, verb, empty):
    tools._reject_unknown(args, set(), "Não recebe nada.")
    if bpy.app.background and not _past[source]:
        raise tools.ToolError("NOTHING_TO_UNDO", empty)
    if scene.is_playing():
        tools.HANDLERS["control_playback"]({"action": "pause"})
    before = {o.name for o in scene.meshloom_objects()}
    frame = bpy.context.scene.frame_current
    tools._drag_reset()
    window = bpy.context.window or scene.find_view3d()[0]
    with bpy.context.temp_override(window=window):
        finished = "FINISHED" in operator()
    # O Blender recarrega a cena inteira: referência guardada antes aponta para memória solta.
    parts.forget()
    if not finished:
        raise tools.ToolError("NOTHING_TO_UNDO", empty)
    label = _past[source].pop() if _past[source] else ""
    if label:
        _past[target].append(label)
    if bpy.context.scene.frame_current != frame:
        bpy.context.scene.frame_set(frame)
    bpy.context.view_layer.update()
    scene.bump()
    after = {o.name for o in scene.meshloom_objects()}
    return {
        "summary": f"{verb}: {label}" if label else f"{verb}.",
        "data": state(),
        "changed": {"added": sorted(after - before), "modified": [], "removed": sorted(before - after)},
    }


def tool_undo(args):
    return _step(args, bpy.ops.ed.undo, "done", "undone", "Desfeito", "Não há nada para desfazer.")


def tool_redo(args):
    return _step(args, bpy.ops.ed.redo, "undone", "done", "Refeito", "Não há nada para refazer.")


# Só os botões do app chamam: sem schema, a IA não vê e não desfaz por conta própria.
HANDLERS = {"undo": tool_undo, "redo": tool_redo}
MUTATING = set()
