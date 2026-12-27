---
name: animar-caminhada
description: Personagem andando ou correndo - ciclo com contato, descida, passagem e subida, pés no chão sem patinar.
metadata:
  gatilhos: "andar, andando, caminhar, caminhando, caminhada, walk, walking, passo, passos, correr, correndo, corrida, marchar, desfilar"
---

# Caminhada

Ciclo de 1 s com quatro poses por passo: contato (pernas abertas, calcanhar toca), descida (corpo mais baixo), passagem (pé sobe ao lado da perna de apoio), subida (corpo mais alto). O outro lado repete meio ciclo depois. Braço vai ao contrário da perna do mesmo lado.

Pessoa do `add_human` já vem pronta: pule este bloco e troque `SN_Rig` por `<nome>_Rig` no script. Boneco estilizado precisa disto antes:

```tools
add_body {"name":"SN_Pessoa","height_m":1.75}
add_armature {"type":"humanoid","object":"SN_Pessoa","name":"SN_Rig","height_m":1.75}
bind_armature {"armature":"SN_Rig","objects":["SN_Pessoa"],"mode":"auto"}
```

O ciclo inteiro num script. Ele mede a malha e assenta o pé no chão em cada pose; mude só as linhas do topo:

```python
import bpy, math
rig = bpy.data.objects["SN_Rig"]
pele = [o for o in bpy.context.scene.objects if o.type == "MESH" and any(m.type == "ARMATURE" and m.object == rig for m in o.modifiers)]
ciclos, amplitude, andar = 4, 1.0, True   # amplitude 0.7 cansado, 1.3 decidido; andar False = no lugar
cena = bpy.context.scene
passo = max(1, round(cena.render.fps / 8))  # 8 poses por segundo
poses = {
    "thigh":     [-24, -20, -4, 12, 24, 14, -18, -30],
    "shin":      [4, 16, 6, 4, 18, 48, 56, 22],
    "foot":      [-12, 4, 0, 4, 20, 22, 4, -8],
    "upper_arm": [22, 16, 0, -14, -22, -16, 0, 14],
    "forearm":   [-14, -12, -16, -24, -32, -28, -20, -16],
}
def gira(nome, f, x=0, y=0, z=0):
    osso = rig.pose.bones[nome]; osso.rotation_mode = "XYZ"
    osso.rotation_euler = [math.radians(v * amplitude) for v in (x, y, z)]
    osso.keyframe_insert("rotation_euler", frame=f)
def ponto_baixo():
    grafo = bpy.context.evaluated_depsgraph_get()
    return min((m.matrix_world @ v.co).z for m in (o.evaluated_get(grafo) for o in pele) for v in m.data.vertices)
quadril = rig.pose.bones["hips"]
for i in range(9):
    f = 1 + i * passo
    cena.frame_set(f)
    for parte, v in poses.items():
        gira(parte + ".L", f, v[i % 8], z=-5 if parte == "upper_arm" else 0)
        gira(parte + ".R", f, v[(i + 4) % 8], z=5 if parte == "upper_arm" else 0)
    onda = math.cos(i * math.pi / 4)
    gira("hips", f, y=5 * onda, z=2 * math.sin(i * math.pi / 4))
    gira("spine", f, x=3, y=-9 * onda)
    gira("head", f, x=-2, y=4 * onda)
    quadril.location = (0, 0, 0)
    bpy.context.view_layer.update()
    quadril.location.y = -ponto_baixo()
    quadril.keyframe_insert("location", frame=f)
rig.animation_data.action.name = "SN_Caminhada"
bag = rig.animation_data.action.layers[0].strips[0].channelbag(rig.animation_data.action_slot)
for fc in bag.fcurves:
    fc.modifiers.new("CYCLES")
fim = 1 + 8 * passo * ciclos
if andar:
    perna = (rig.matrix_world @ rig.pose.bones["thigh.L"].bone.head_local).z
    metros = 4 * perna * math.sin(math.radians(24 * amplitude)) * ciclos
    y0 = rig.location.y
    for f, y in ((1, y0), (fim, y0 - metros)):
        rig.location.y = y
        rig.keyframe_insert("location", index=1, frame=f)
    for fc in bag.fcurves:
        if fc.data_path == "location":
            for k in fc.keyframe_points:
                k.interpolation = "LINEAR"
cena.frame_start, cena.frame_end = 1, fim - 1
cena.frame_set(1)
```

Corrida: `passo` menor (11 poses por segundo), amplitude 1.4, spine x 12 e cotovelos em -80.
Confira de lado (`capture_viewport` view right) nos frames 1, 1+passo×2 e 1+passo×4: abertura, passagem, abertura trocada.
