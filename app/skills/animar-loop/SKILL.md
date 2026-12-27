---
name: animar-loop
description: Movimento contínuo que emenda sem tranco - giro de vitrine, flutuar, pêndulo, hélice, respirar.
metadata:
  gatilhos: "loop, girar, girando, giro, rotação contínua, turntable, vitrine, flutuar, flutuando, pêndulo, balançar, balançando, hélice, ventilador, contínuo, infinito, repetir, rodando"
---

# Loop sem emenda

- O primeiro e o último quadro não podem ser iguais NA FAIXA: chave no frame N+1 igual à do 1, e `frame_end` em N. Com a repetida dentro, a animação dá um soluço.
- Giro constante é LINEAR (BEZIER freia a cada volta). Vai e vem é BEZIER com 3 chaves: início, meio, início.
- Dois movimentos com períodos diferentes, um divisor do outro, dão vida: flutua em 96 frames e inclina em 48.
- Vitrine: 4 a 6 s por volta. Flutuar: 2 a 3 s, amplitude de 3 a 6% da altura. Ventilador: 0,3 s.
- Pêndulo gira num ponto fora do centro: use o osso da `animar-dobradica` com ângulos +A, -A, +A.

Peça que flutua e gira, em 96 frames:

```tools
create_material {"name":"SN_Mat_Cristal","base_color":"#3FA7A0","preset":"custom","roughness":0.12,"coat":1}
add_shape {"kind":"lathe","name":"SN_Cristal","material":"SN_Mat_Cristal","segments":6,"profile":[[0,0],[0.09,0.12],[0.09,0.2],[0,0.3]],"location_m":[0,0,0.35]}
keyframe_object {"object":"SN_Cristal","action_name":"SN_Cristal_Loop","interpolation":"BEZIER","keys":[{"frame":1,"location_m":[0,0,0.35]},{"frame":49,"location_m":[0,0,0.41]},{"frame":97,"location_m":[0,0,0.35]}]}
```

```python
# O giro na mesma ação, linear, sem mexer na curva macia da altura.
import bpy, math
ob = bpy.data.objects["SN_Cristal"]
for f, graus in ((1, 0), (97, 360)):
    ob.rotation_euler.z = math.radians(graus)
    ob.keyframe_insert("rotation_euler", index=2, frame=f)
bag = ob.animation_data.action.layers[0].strips[0].channelbag(ob.animation_data.action_slot)
for fc in bag.fcurves:
    if fc.data_path == "rotation_euler":
        for k in fc.keyframe_points:
            k.interpolation = "LINEAR"
    if not fc.modifiers:
        fc.modifiers.new("CYCLES")
```

```tools
set_frame {"frame":1,"frame_start":1,"frame_end":96}
```

Confira: capture os frames 1 e 96; têm que ser quase iguais, com um passo de diferença. Para deixar rodando, `control_playback` play com `loop` true.
