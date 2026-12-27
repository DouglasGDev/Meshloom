---
name: moveis
description: Cadeira, mesa, banco, estante, sofá, cama e gaveteiro com medidas ergonômicas e encaixes certos.
metadata:
  gatilhos: "cadeira, mesa, banco, banqueta, estante, prateleira, sofá, poltrona, cama, armário, guarda-roupa, gaveteiro, cômoda, escrivaninha, móvel, móveis, rack"
---

# Móveis

Medidas que fazem parecer real (m): assento 0,45 de altura e 0,42 a 0,48 de fundo; encosto até 0,80 a 0,95, inclinado 8 a 12 graus; mesa de jantar 0,75; mesa lateral 0,50; bancada 0,90; tampo 0,02 a 0,04; perna de madeira 0,03 a 0,05 afinando para baixo; prateleira a cada 0,30 a 0,35.

**Primeiro, use a peça pronta.** `add_module` faz mesa, cadeira, sofa, cama, estante, armario, bancada e luminaria numa chamada, com medida, material e cor à escolha, e já com material. A frente do móvel olha para -Y: `rotation_deg` 180 vira para o fundo, 90 para a direita (+X), -90 para a esquerda.

Mesa com cadeiras:

```tools
add_module {"name":"SN_Mesa","kind":"mesa","width_m":1.6,"depth_m":0.9,"material":"madeira"}
add_module {"name":"SN_Cadeira1","kind":"cadeira","style":"estofada","second_color":"#37545C","location_m":[-0.4,0.62,0]}
add_module {"name":"SN_Cadeira2","kind":"cadeira","style":"estofada","second_color":"#37545C","location_m":[0.4,0.62,0]}
add_module {"name":"SN_Cadeira3","kind":"cadeira","style":"estofada","second_color":"#37545C","location_m":[-0.4,-0.62,0],"rotation_deg":180}
add_module {"name":"SN_Cadeira4","kind":"cadeira","style":"estofada","second_color":"#37545C","location_m":[0.4,-0.62,0],"rotation_deg":180}
add_module {"name":"SN_Pendente","kind":"luminaria","style":"pendente","location_m":[0,0,1.5]}
```

Modele à mão só quando pedirem um móvel único, com desenho próprio:

- Perna: sweep com `radius_m` em lista, aberta 3 a 6 graus para fora. Uma perna e `duplicate_object` mirror xy.
- As pernas entram no assento ou tampo; travessas ligam pernas.
- Assento e tampo são extrude com `bevel_m`, nunca cubo cru. Estofado é loft com a barriga no meio.
- Porta e gaveta: vão de 3 mm em volta, frente com `edit_faces` inset e puxador próprio.

Cadeira feita à mão:

```tools
create_material {"name":"SN_Mat_Carvalho","base_color":"#A9774A","preset":"wood","roughness":0.45,"texture":"none"}
create_material {"name":"SN_Mat_Estofado","base_color":"#37545C","preset":"fabric","texture_scale":140,"bump_strength":0.06}
add_shape {"kind":"sweep","name":"SN_PernaF","material":"SN_Mat_Carvalho","path":[[0.17,-0.17,0.43],[0.19,-0.20,0.2],[0.2,-0.215,0.012]],"radius_m":[0.02,0.018,0.012]}
duplicate_object {"object":"SN_PernaF","mode":"mirror","axis":"x"}
add_shape {"kind":"sweep","name":"SN_PernaT","material":"SN_Mat_Carvalho","path":[[0.2,0.24,0.012],[0.185,0.2,0.25],[0.18,0.195,0.46],[0.175,0.235,0.68],[0.165,0.29,0.88]],"radius_m":[0.012,0.018,0.02,0.017,0.012]}
duplicate_object {"object":"SN_PernaT","mode":"mirror","axis":"x"}
add_shape {"kind":"extrude","name":"SN_Quadro","material":"SN_Mat_Carvalho","axis":"z","depth_m":0.035,"bevel_m":0.006,"outline":[[-0.21,-0.2],[0.21,-0.2],[0.195,0.21],[-0.195,0.21]],"location_m":[0,0.005,0.425]}
add_shape {"kind":"loft","name":"SN_Assento","material":"SN_Mat_Estofado","segments":64,"sections":[{"at_m":0,"size_m":[0.4,0.39],"round":0.25},{"at_m":0.012,"size_m":[0.43,0.42],"round":0.25},{"at_m":0.03,"size_m":[0.42,0.41],"round":0.3},{"at_m":0.04,"size_m":[0.33,0.32],"round":0.5},{"at_m":0.043,"size_m":[0.15,0.15],"round":0.8}],"location_m":[0,0,0.461]}
add_shape {"kind":"sweep","name":"SN_EncostoTopo","material":"SN_Mat_Carvalho","path":[[-0.17,0.27,0.82],[0,0.32,0.83],[0.17,0.27,0.82]],"section_m":[0.018,0.1]}
add_shape {"kind":"sweep","name":"SN_EncostoMeio","material":"SN_Mat_Carvalho","path":[[-0.175,0.228,0.65],[0,0.262,0.655],[0.175,0.228,0.65]],"section_m":[0.016,0.05]}
add_shape {"kind":"sweep","name":"SN_Travessa","material":"SN_Mat_Carvalho","path":[[0.19,-0.198,0.22],[0.186,0.202,0.24]],"radius_m":0.01}
duplicate_object {"object":"SN_Travessa","mode":"mirror","axis":"x"}
```

Confira: pés no z 0, encosto inclinado para trás, nada atravessando o estofado.
