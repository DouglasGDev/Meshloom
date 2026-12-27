---
name: sonoplastia
description: Pôr som na animação - motor, marcha, porta, passos, bichos, batidas e ambiente, no quadro certo.
metadata:
  gatilhos: "som, sons, barulho, ruído, sonoplastia, sonorizar, efeito sonoro, áudio, buzina, passos, latido, ronco do motor"
---

# Sonoplastia

Ordem: animação pronta, depois som. Três camadas bastam.

1. **Ação**: `add_motion_sound` em cada objeto que se mexe. Ele lê a animação e acha os quadros sozinho.
   - Veículo: partida, motor pela velocidade, troca de marcha, freada, portas e capô. `horn_frames` põe buzina; `stop` true desliga quando para.
   - Pessoa: um passo por pé que encosta. `floor` é o piso da cena: concreto, piso, madeira, cascalho, grama, folhas, neve, escada, salto.
   - Animal: andar e voz. `voice` false deixa só o andar.
   - Objeto que cai: `impact` leve, metal, madeira, vidro, bola, pedra, agua, moeda.
2. **Ambiente**: um só, contínuo e baixo (`volume` 0.2 a 0.35): rua/transito, natureza/vento, natureza/chuva, publico/conversa.
3. **Destaque**: um som avulso onde a cena pede (`frame`): trovão, campainha, vidro quebrando.

Quadro do som avulso: o quadro do contato. O id vem do `find_sound`, nunca de cabeça.

O ouvido é a câmera: quem passa perto fica mais alto e troca de lado. `listen` false deixa volume fixo.

Bola que cai na chuva:

```tools
create_material {"name":"SN_Mat_Bola","base_color":"#D9622B","preset":"custom","roughness":0.7}
add_primitive {"type":"sphere","name":"SN_Bola","dimensions_m":[0.24,0.24,0.24],"location_m":[0,0,1.6]}
assign_material {"object":"SN_Bola","material":"SN_Mat_Bola"}
configure_scene {"fps":30,"frame_start":1,"frame_end":90}
keyframe_object {"object":"SN_Bola","keys":[{"frame":1,"location_m":[0,0,1.6]},{"frame":17,"location_m":[0,0,0.12]},{"frame":31,"location_m":[0,0,0.9]},{"frame":44,"location_m":[0,0,0.12]},{"frame":53,"location_m":[0,0,0.42]},{"frame":62,"location_m":[0,0,0.12]}]}
add_motion_sound {"object":"SN_Bola","impact":"bola"}
find_sound {"query":"chuva"}
add_sound {"sound":"natureza/chuva","name":"SN_Som_Chuva","frame":1,"volume":0.25}
```

O som toca no app junto com a animação e sai no `export_video`.
