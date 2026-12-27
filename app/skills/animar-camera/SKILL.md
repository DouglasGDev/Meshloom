---
name: animar-camera
description: Câmera em movimento - órbita, aproximação, travelling e tomada de apresentação sem tranco.
metadata:
  gatilhos: "movimento de câmera, câmera girando, câmera orbitando, órbita, orbitar, orbitando, travelling, dolly, aproximação da câmera, zoom, tomada, plano sequência, cinemática, trailer, câmera em volta, volta da câmera"
---

# Câmera em movimento

- Uma tomada, uma ideia: órbita mostra o volume, aproximação dá importância, travelling mostra o espaço. Não misture três.
- Devagar: órbita de 30 a 60 graus em 4 a 5 s; aproximação de 10 a 20% da distância. Volta completa só em vitrine, em 6 s ou mais.
- Começa e termina suave (BEZIER), com 10 frames parados em cada ponta. Volta completa em loop é LINEAR.
- Mire sempre num ponto fixo do assunto: um vazio com a câmera presa a ele evita o quadro que escapa.
- Aproxime a câmera em vez de mudar a lente.

Órbita com aproximação. Precisa de uma câmera ativa (`add_camera`); mude alvo, graus e duração:

```tools
create_material {"name":"SN_Mat_Totem","base_color":"#4A6FA5","preset":"plastic","roughness":0.3}
add_shape {"kind":"lathe","name":"SN_Totem","material":"SN_Mat_Totem","smooth":true,"segments":96,"profile":[[0,0],[0.12,0],[0.13,0.02],[0.05,0.08],[0.09,0.2],[0.03,0.3],[0.06,0.36],[0,0.4]]}
add_camera {"name":"SN_Camera","location_m":[0.9,-1.5,0.7],"look_at":[0,0,0.2],"lens_mm":60}
```

```python
import bpy, math
from mathutils import Vector
cena, cam = bpy.context.scene, bpy.context.scene.camera
alvo, graus, segundos, aproxima = Vector((0, 0, 0.2)), 50, 4, 0.85
pivo = bpy.data.objects.get("SN_PivoCamera") or bpy.data.objects.new("SN_PivoCamera", None)
if not pivo.users_collection:
    cam.users_collection[0].objects.link(pivo)
pivo.location = alvo
pivo.empty_display_size = 0.05
bpy.context.view_layer.update()
mundo = cam.matrix_world.copy()
cam.parent = pivo
cam.matrix_parent_inverse = pivo.matrix_world.inverted()
cam.matrix_world = mundo
bpy.context.view_layer.update()
inicio, fim = 10, 10 + round(segundos * cena.render.fps)
for f, giro, escala in ((inicio, -graus / 2, 1), (fim, graus / 2, aproxima)):
    pivo.rotation_euler = (0, 0, math.radians(giro))
    pivo.scale = (escala,) * 3
    pivo.keyframe_insert("rotation_euler", frame=f)
    pivo.keyframe_insert("scale", frame=f)
cena.frame_start, cena.frame_end = 1, fim + 10
cena.frame_set(1)
```

Confira com `render_camera` no primeiro frame, no meio e no último: o assunto fica no mesmo lugar do quadro.
