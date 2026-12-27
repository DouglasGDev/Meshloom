---
name: animar-objeto
description: Animar objeto com vida - tempo certo, antecipação, passagem do ponto, quique com peso, entrada e saída.
metadata:
  gatilhos: "anime, animar, animação, animado, quicar, quicando, quique, pular, pulando, salto, saltar, bola, aparecer, surgir, entrar em cena, deslizar, cair no chão, squash, movimento, mover"
---

# Animar objeto

O que separa vida de deslize:
- Tempo: calcule em segundos e multiplique pelo fps da cena (30 por padrão). Piscada 0,15 s; gesto curto 0,3 s; porta 0,8 s; objeto pesado, o dobro.
- Antecipação: 3 a 6 frames no sentido contrário antes de ir.
- Passar do ponto: chegue a 105 a 112%, volte a 97% e assente em 100%.
- Repouso: segure 10 a 20 frames parado no início e no fim.
- Peso é gravidade: queda de h metros dura raiz(h ÷ 4,9) segundos (1 m = 0,45 s = 14 frames). Acelera ao cair e desacelera ao subir; no chão a curva é um bico, nunca suave.
- Esticou, afinou: na escala, x·y·z fica perto de 1. Impacto [1.2,1.2,0.7]; no ar [0.94,0.94,1.13].
- Arrume os arcos: nada vivo anda em linha reta.

Entrada com passagem do ponto (qualquer objeto):

```tools
create_material {"name":"SN_Mat_Bola","base_color":"#E2622B","preset":"plastic","roughness":0.3}
add_primitive {"type":"sphere","name":"SN_Bola","dimensions_m":[0.3,0.3,0.3],"location_m":[0,0,1.15],"segments":48,"shade_smooth":true}
assign_material {"object":"SN_Bola","material":"SN_Mat_Bola"}
keyframe_object {"object":"SN_Bola","action_name":"SN_Bola_Quique","keys":[{"frame":1,"scale":[0.01,0.01,0.01]},{"frame":7,"scale":[1.12,1.12,1.12]},{"frame":11,"scale":[0.97,0.97,0.97]},{"frame":14,"scale":[1,1,1]}]}
```

Quique com peso. `keyframe_object` arredonda o contato, então a queda usa este script (mude objeto, raio, altura e início):

```python
import bpy, math
ob = bpy.data.objects["SN_Bola"]
raio, altura, inicio, fps = 0.15, 1.0, 20, bpy.context.scene.render.fps
x, y, _ = ob.location
def chave(f, z, escala, easing):
    ob.location = (x, y, z); ob.scale = escala
    ob.keyframe_insert("location", frame=f); ob.keyframe_insert("scale", frame=f)
    bag = ob.animation_data.action.layers[0].strips[0].channelbag(ob.animation_data.action_slot)
    for fc in bag.fcurves:
        if fc.data_path == "location":
            for k in fc.keyframe_points:
                if round(k.co.x) == f:
                    k.interpolation, k.easing = "QUAD", easing
f, h = inicio, altura
chave(f, raio + h, (1, 1, 1), "EASE_IN")
while h > 0.02:
    t = max(2, round(math.sqrt(h / 4.9) * fps))
    forte = min(1, h / altura)
    chave(f + t - 1, raio + h * (1 - ((t - 1) / t) ** 2), (1 - .06 * forte, 1 - .06 * forte, 1 + .13 * forte), "EASE_IN")
    chave(f + t, raio * (1 - .3 * forte), (1 + .2 * forte, 1 + .2 * forte, 1 - .3 * forte), "EASE_OUT")
    h *= 0.55
    sobe = max(2, round(math.sqrt(h / 4.9) * fps))
    chave(f + t + sobe, raio + h, (1, 1, 1), "EASE_IN")
    f += t + sobe
chave(f + 2, raio, (1, 1, 1), "EASE_IN")
bpy.context.scene.frame_end = f + 20
```

Confira 3 instantes com `set_frame` e captura: antes, no impacto, no repouso. No fim, `control_playback` play e pause; se pediram para deixar tocando, play com `loop` true.
