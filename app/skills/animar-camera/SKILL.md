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
- Órbita e aproximação são `orbit_camera`, numa chamada: a câmera gira presa ao centro do assunto e o quadro não escapa. Travelling é `keyframe_object` na câmera.
- Aproxime a câmera em vez de mudar a lente.

Órbita com aproximação. Enquadre com `add_camera` e mude alvo, graus e duração:

```tools
create_material {"name":"SN_Mat_Totem","base_color":"#4A6FA5","preset":"plastic","roughness":0.3}
add_shape {"kind":"lathe","name":"SN_Totem","material":"SN_Mat_Totem","smooth":true,"segments":96,"profile":[[0,0],[0.12,0],[0.13,0.02],[0.05,0.08],[0.09,0.2],[0.03,0.3],[0.06,0.36],[0,0.4]]}
add_camera {"name":"SN_Camera","location_m":[0.9,-1.5,0.7],"look_at":[0,0,0.2],"lens_mm":60}
orbit_camera {"target":[0,0,0.2],"degrees":50,"seconds":4,"zoom":0.85}
```

Confira com `render_camera` no primeiro frame, no meio e no último: o assunto fica no mesmo lugar do quadro.
