"""Gera modules_schemas.json e catalog_schemas.json (veículo, som, luz, low poly) a partir das tabelas de peças, para o manual não divergir do código.

    blender --background --factory-startup --python blender/acervo/manual_pecas.py -- blender blender/meshloom_addon/modules_schemas.json
"""
import json,sys
sys.path.insert(0,sys.argv[sys.argv.index('--')+1])
from meshloom_addon import bikes as K, buildings as BD, cars as C, modules as M, modules_build as B, modules_facade as F, modules_things as T, monsters as MO, sounds as O, stage as G, surfaces as S, vehicles as V_, wear as WE
def linha(k):
    fn,size,st,main,side,txt=M.KINDS[k]
    return f"{k} ({'/'.join(st)+'; ' if st else ''}{'×'.join(f'{v:g}' for v in size)}): {txt}"
kinds=list(M.KINDS)
vec={"type":"array","items":{"type":"number"},"minItems":3,"maxItems":3}
def V(d): return {**vec,"description":d}
num=lambda d:{"type":"number","description":d}
txt=lambda d:{"type":"string","description":d}
attach={"type":"object","description":"Encosta em outra peça sem calcular coordenada: {\"to\":\"SN_Mesa\",\"side\":\"top\"}. front é -Y. align start/center/end no lado; gap_m folga; shift_m ajuste fino.","additionalProperties":False,"required":["to","side"],"properties":{"to":{"type":"string"},"side":{"type":"string","enum":list(M.SIDES)},"align":{"type":"string","enum":["start","center","end"]},"gap_m":{"type":"number"},"shift_m":vec}}
mats=list(S.SURFACES)
out=[
{"name":"add_module","description":"Põe uma peça modular pronta, em medida real, com detalhe, textura e chanfro: parede, porta, telhado, escada, móvel, engrenagem, tubo, roda, contêiner... Primeira escolha quando existe o kind; add_shape fica para a forma que não existe aqui. Origem no centro da base; frente para -Y; Z de location_m é o chão da peça. Omita o que não quer mudar. Peças (estilos; L×P×A padrão em m): "+". ".join(linha(k) for k in kinds)+".",
 "parameters":{"type":"object","additionalProperties":False,"required":["name","kind"],"properties":{
  "name":txt("SN_Nome"),"kind":{"type":"string","enum":kinds},"style":txt("Um dos estilos do kind; sem ele, o primeiro da lista"),
  "width_m":num("Largura em X. Roda, parafuso, engrenagem, cadeira e afins: uma medida só escala tudo"),"depth_m":num("Profundidade em Y"),"height_m":num("Altura em Z; no tubo é o diâmetro"),
  "material":{"type":"string","enum":mats},"color":txt("#RRGGBB; sozinha, recolore o material da peça"),
  "detail_material":txt("Batente, ferragem, calçada, apoio; mesmos nomes de material"),"detail_color":txt("#RRGGBB"),
  "second_material":txt("Verso da parede, tampo, estofado, colcha, oitão; mesmos nomes de material"),"second_color":txt("#RRGGBB"),
  "floors":{"type":"integer","description":"Andares de fachada, estrutura, escada_incendio e andaime"},"text":txt("O que está escrito em letreiro, placa e pintura"),
  "count":{"type":"integer","description":"Dentes, portas, prateleiras, degraus, lugares, pás, voltas... conforme o kind"},
  "openings":{"type":"array","description":"Vãos da parede, x_m contado da ponta esquerda ao centro do vão","items":{"type":"object","additionalProperties":False,"required":["kind"],"properties":{"kind":{"type":"string","enum":["porta","janela","vao"]},"x_m":{"type":"number"},"width_m":{"type":"number"},"height_m":{"type":"number"},"sill_m":{"type":"number"},"style":{"type":"string"},"open_deg":{"type":"number"}}}},
  "open_deg":num("Abertura de porta, portão e elevador, 0 a 170"),"overhang_m":num("Beiral do telhado"),"rail":{"type":"boolean","description":"Escada com corrimão"},
  "low_poly":{"type":"boolean","description":"true: a mesma peça facetada, poucos triângulos e cor chapada"},
  "path_m":{"type":"array","description":"Tubo: pontos [x,y,z] do caminho","items":vec},
  "location_m":V("Centro da base"),"rotation_deg":{"description":"Giro em Z, ou [x,y,z]","anyOf":[{"type":"number"},vec]},"attach":attach,
  "repeat":{"type":"object","description":"Fileira ou grade numa peça só, emendada: {\"count\":[4,1,3]} faz 4 lado a lado e 3 andares","additionalProperties":False,"required":["count"],"properties":{"count":{"type":"array","items":{"type":"integer"},"minItems":3,"maxItems":3},"gap_m":vec}}}}},
{"name":"edit_module","description":"Reajusta uma peça do add_module que já está na cena: medida, estilo, material, cor, contagem, low_poly; os campos são os do add_module. Mantém nome, lugar, animação e filhos. Mande só o que muda; null volta ao padrão. Use em vez de apagar e criar de novo.",
 "parameters":{"type":"object","additionalProperties":False,"required":["object"],"properties":{"object":txt("SN_Nome da peça"),**{k:{"type":"string"} for k in ("kind","style","material","color","detail_material","detail_color","second_material","second_color","text")},**{k:{"type":"number"} for k in ("width_m","depth_m","height_m","open_deg")},"count":{"type":"integer"},"floors":{"type":"integer"},"openings":{"type":"array","items":{"type":"object"}},"low_poly":{"type":"boolean"},"reset":{"type":"boolean","description":"Refaz do molde mesmo se alguém editou a malha à mão"}}}},
{"name":"snap_to","description":"Encosta um objeto que já existe em outro, sem sobrepor nem deixar vão: em cima, embaixo ou de um dos lados. Serve para qualquer SN_*, não só módulo.",
 "parameters":{"type":"object","additionalProperties":False,"required":["object","to","side"],"properties":{"object":txt("SN_Nome que se move"),"to":txt("SN_Nome que fica parado"),"side":attach["properties"]["side"],"align":attach["properties"]["align"],"gap_m":num("Folga; negativo entra na peça"),"shift_m":V("Ajuste depois do encaixe")}}},
{"name":"build_house","description":"Constrói casa, prédio, loja ou apartamento a partir da planta desenhada em texto: cada letra é um cômodo, ponto é fora. Paredes com espessura, portas ligando os cômodos, janelas, pisos, laje e telhado saem prontos e encaixados. Letras com tipo próprio: S sala, Q quarto, C cozinha, B banheiro, H corredor, E escritório, G garagem, L loja, V varanda aberta. Dois quartos usam letras diferentes, com rooms. O retorno dá X e Y de cada cômodo para mobiliar com add_module.",
 "parameters":{"type":"object","additionalProperties":False,"required":["name","plan"],"properties":{
  "name":txt("SN_Nome; é a casa inteira"),"plan":{"type":"array","items":{"type":"string"},"description":"Linhas da planta, a primeira é o fundo (+Y) e a última a frente (-Y). Ex.: [\"QQQBB\",\"QQQHH\",\"SSSCC\",\"SSSCC\"]"},
  "cell_m":num("Tamanho de cada letra em metros; padrão 1"),"wall_height_m":num("Pé-direito; padrão 2,7"),"floors":{"type":"integer","description":"Andares iguais, 1 a 30"},
  "rooms":{"type":"object","description":"Letra → tipo, ou {type, floor, color}. Tipos: "+", ".join(M.ROOMS)+". Ex.: {\"R\":\"quarto\",\"S\":{\"type\":\"sala\",\"color\":\"#D8E2DC\"}}"},
  "doors":{"type":"array","description":"Omita para ligar tudo sozinho. Ex.: [{\"between\":\"S.\",\"style\":\"dupla\",\"open_deg\":60},{\"between\":\"SC\"}]; ponto é a rua","items":{"type":"object","additionalProperties":False,"required":["between"],"properties":{"between":{"type":"string"},"style":{"type":"string","enum":list(B.KINDS["porta"][2])},"width_m":{"type":"number"},"open_deg":{"type":"number"},"side":{"type":"string","enum":["front","back","left","right"]}}}},
  "windows":{"type":"boolean","description":"Janelas automáticas; padrão true"},"window_style":{"type":"string","enum":list(B.KINDS["janela"][2])},"door_style":{"type":"string","enum":list(B.KINDS["porta"][2]),"description":"Porta da rua"},
  "wall_material":{"type":"string","enum":["reboco","tijolo","pedra","concreto","madeira","madeira_escura","madeira_pintada","assoalho","metal_pintado"]},"wall_color":txt("#RRGGBB por fora"),"trim_color":txt("Caixilho e guarda-corpo"),"door_color":txt("Porta da rua"),
  "roof":{"type":"string","enum":[*B.KINDS["telhado"][2],"nenhum"]},"roof_material":{"type":"string","enum":["telha","telha_plana","metal","metal_pintado","madeira_escura","grama"]},"roof_color":txt("#RRGGBB"),"roof_pitch_deg":num("Inclinação; padrão 30"),
  "version":{"type":"string","enum":["inteira","componentes"],"description":"inteira (padrão): paredes numa malha só, leve. componentes: cada parede, janela, porta, piso e telhado é uma peça solta e ajustável"},
  "location_m":V("Centro da casa no chão")}}},
{"name":"build_layout","description":"Monta um cenário inteiro a partir de um mapa em texto: cidade, vila, castelo, masmorra, fábrica, estacionamento, floresta, fase de jogo. Cada caractere é uma célula e legend diz o que vai nela. rua, trilho, muralha, parede, cerca e guarda_corpo se ligam sozinhos aos vizinhos iguais: reta, curva, T e cruzamento. Cópias dividem a mesma malha, então cabem centenas.",
 "parameters":{"type":"object","additionalProperties":False,"required":["name","map","legend"],"properties":{
  "name":txt("SN_Nome que move tudo junto"),"map":{"type":"array","items":{"type":"string"},"description":"Linhas do mapa, a primeira é o fundo; ponto ou espaço é vazio"},"cell_m":num("Lado da célula; rua 10, muralha 6, masmorra 3"),
  "legend":{"type":"object","description":"Caractere → {kind, ...campos do add_module}, {object:\"SN_X\"} para copiar algo da cena ou {part:\"id do find_part\"}. Extras: rotation_deg; random_turn true (árvores, pedras); fit true ajusta à célula; on:\"g\" põe a peça g por baixo; face:\"#\" vira a frente para a vizinha #."},
  "location_m":V("Centro do mapa")}}},
{"name":"find_part","description":"Procura entre mais de 850 peças prontas de kits livres (cidade, masmorra, móveis, halloween, vila medieval, protótipo de jogo, restaurante, base espacial) e nos kits que o usuário pôs na pasta kits. Busca em português: barril, baú, carro de polícia, hambúrguer, árvore. Estilo de desenho simples de jogo. Devolve id e medida.",
 "parameters":{"type":"object","additionalProperties":False,"required":["query"],"properties":{"query":txt("O que procura; vazio lista"),"kit":txt("Só deste kit, ex.: kaykit_dungeon"),"limit":{"type":"integer","description":"1 a 60, padrão 20"}}}},
{"name":"add_part","description":"Põe na cena uma peça achada no find_part, já com material, em tamanho real, com a origem no centro da base.",
 "parameters":{"type":"object","additionalProperties":False,"required":["name","part"],"properties":{"name":txt("SN_Nome"),"part":txt("id do find_part"),"location_m":V("Centro da base"),"rotation_deg":{"description":"Giro em Z, ou [x,y,z]","anyOf":[{"type":"number"},vec]},"scale":num("Multiplica o tamanho"),"height_m":num("Altura final, no lugar de scale"),"attach":attach}}},
]
onoff=lambda d:{"type":"boolean","description":d}
def escolha(o,d): return {"type":"string","enum":list(o),"description":d}
carro=", ".join(f"{k} ({v})" for k,v in C.EXTRAS.items()); moto=", ".join(f"{k} ({v})" for k,v in K.EXTRAS.items())
giro={"description":"Giro em Z, ou [x,y,z]","anyOf":[{"type":"number"},vec]}
inteiro={"type":"integer"}
veiculo={"kind":escolha(V_.KINDS,"Modelo"),"color":txt("#RRGGBB da lataria"),"second_color":txt("#RRGGBB: teto, listras, detalhe da moto ou baú"),"wheels":escolha(C.WHEELS,"Roda; moto usa esportiva ou raiada"),"wheel_color":txt("#RRGGBB"),
 "lights":escolha(C.LIGHTS,"Farol"),"grille":escolha(C.GRILLES,"Grade do carro"),"extras":{"type":"array","items":{"type":"string"},"description":f"Carro: {carro}. Moto: {moto}."},
 "body":escolha(V_.BODIES,"Só caminhão"),"open":{"type":"object","description":"Graus de abertura: {\"portas\":50,\"capo\":45,\"porta_malas\":60}. Também porta_frente_esquerda e afins, porta_lateral (van), guidao (-45 a 45)"},
 "scale":num("Multiplica o tamanho real"),"low_poly":onoff("true: versão facetada leve, para jogo")}
def ferramenta(nome,texto,campos,obrigatorio=()):
    return {"name":nome,"description":texto,"parameters":{"type":"object","additionalProperties":False,**({"required":list(obrigatorio)} if obrigatorio else {}),"properties":campos}}
extra=[
ferramenta("add_vehicle","Carro, utilitário, ônibus, caminhão, moto ou scooter detalhado e em tamanho real, montado em peças separadas: carroceria, portas, capô, rodas, faróis, bancos, motor. Frente para -Y. Primeira escolha para qualquer veículo terrestre. As peças são filhas SN_Nome_RodaDE, SN_Nome_PortaDD...: anime cada uma por conta própria; mover a raiz leva tudo.",
 {"name":txt("SN_Nome"),**veiculo,"location_m":V("Centro no chão"),"rotation_deg":giro,"attach":attach},("name","kind")),
ferramenta("edit_vehicle","Troca peças de um veículo pronto: modelo, cor, rodas, faróis, acessórios, abertura de porta. Só o que for pedido muda; peça que o usuário moveu ou editou à mão fica como está.",
 {"object":txt("SN_Nome do veículo ou de uma peça dele"),**{k:{x:y for x,y in v.items() if x!="description"} for k,v in veiculo.items()},"reset":onoff("Refaz do molde, inclusive o que foi editado à mão")},("object",)),
ferramenta("drive_vehicle","Anima um veículo do add_vehicle andando: arranca, faz curva, freia, com as rodas girando no passo do chão, a moto deitando e o som do motor já no lugar. Uma chamada resolve; não use keyframe_object para isso.",
 {"object":txt("SN_Nome"),"distance_m":num("Metros; padrão 50. Negativo é ré"),"turn_deg":num("Curva total; positivo vira para a esquerda do motorista"),"frame_start":inteiro,"frame_end":inteiro,"from_stop":onoff("Sai do parado; padrão true"),"to_stop":onoff("Freia no fim; padrão false"),"door":onoff("Antes, a porta do motorista bate"),"sound":onoff("Padrão true")},("object",)),
ferramenta("add_building","Prédio pronto, em tamanho real, montado em componentes: fachadas da frente, dos lados e do fundo, lajes, cobertura, letreiro, marquise, caixa-d'água... Cada um se ajusta com edit_module. Frente para -Y. Tipos: "+"; ".join(f"{k} ({v[0]})" for k,v in BD.KINDS.items())+". Casa com cômodos por dentro é build_house.",
 {"name":txt("SN_Nome"),**(predio:={"kind":escolha(BD.KINDS,"Tipo"),"floors":inteiro,"width_m":num("Frente"),"depth_m":num("Fundo"),"floor_height_m":num("Pé-direito dos andares"),"ground_height_m":num("Pé-direito do térreo"),
  "facade":escolha(BD.FACADES,"Fachada dos andares"),"side_facade":escolha(BD.FACADES,"Laterais e fundo"),"ground":escolha(BD.FACADES,"Térreo na frente"),"material":escolha(S.SURFACES,"Parede"),"color":txt("#RRGGBB da parede"),"trim_color":txt("#RRGGBB dos caixilhos"),"second_color":txt("#RRGGBB de faixa, sacada, toldo e portão"),
  "roof":escolha(BD.ROOFS,"Cobertura"),"roof_color":txt("#RRGGBB"),"extras":{"type":"array","items":{"type":"string","enum":list(BD.EXTRAS)},"description":"Troca a lista de acessórios: "+"; ".join(f"{k}: {v}" for k,v in BD.EXTRAS.items())},"sign":txt("Texto do letreiro"),"tiers":{"type":"integer","description":"Blocos que afinam para cima, 1 a 5"},
  "split_floors":onoff("true: cada andar vira peças próprias, para mudar um andar só"),"low_poly":onoff("true: versão leve")}),"location_m":V("Centro no chão"),"rotation_deg":giro,"attach":attach},("name","kind")),
ferramenta("edit_building","Refaz um prédio do add_building com outra altura, fachada, cor, cobertura ou acessório. O que alguém mudou numa peça fica.",
 {"object":txt("SN_Nome do prédio ou de uma peça dele"),**{k:{x:y for x,y in v.items() if x!="description"} for k,v in predio.items()},"reset":onoff("Refaz do molde, inclusive o que foi mudado à mão")},("object",)),
ferramenta("edit_house","Muda uma casa do build_house em componentes: planta, andares, cores, janelas, portas, telhado. O que alguém mudou numa peça fica.",
 {"object":txt("SN_Nome da casa ou de uma peça dela"),"plan":{"type":"array","items":{"type":"string"}},"floors":inteiro,"cell_m":{"type":"number"},"wall_height_m":{"type":"number"},**{k:{"type":"string"} for k in ("wall_material","wall_color","trim_color","door_color","window_style","door_style","roof","roof_material","roof_color")},"roof_pitch_deg":{"type":"number"},"rooms":{"type":"object"},"doors":{"type":"array","items":{"type":"object"}},"windows":{"type":"boolean"},"reset":{"type":"boolean"}},("object",)),
ferramenta("make_version","Faz a outra versão de um conjunto pronto (prédio, casa, monstro, veículo, modelo importado): inteira junta tudo numa malha só, para exportar ou repetir; componentes separa em peças soltas com nome.",
 {"object":txt("SN_Nome"),"version":escolha(("inteira","componentes"),"Qual versão criar"),"name":txt("SN_Nome da versão nova"),"keep_original":onoff("Padrão true: guarda as duas, lado a lado; false troca")},("object","version")),
ferramenta("add_monster","Monstro de qualquer tipo, montado em peças separadas: corpo, cabeça, mandíbula, olhos, chifres, braços, pernas, asas, cauda. Prontos: "+"; ".join(f"{k} ({v[0]})" for k,v in MO.KINDS.items() if k!="livre")+". Todo campo muda qualquer um deles; livre começa do zero e você escolhe cada peça. Frente para -Y.",
 {"name":txt("SN_Nome"),**(monstro:={"kind":escolha(MO.KINDS,"Monstro"),"height_m":num("Altura total"),"body":escolha(MO.STYLES("corpo"),"Tronco"),"head":escolha([*MO.STYLES("cabeca"),"nenhum"],"Cabeça"),"heads":{"type":"integer","description":"Quantas cabeças, 0 a 9"},"neck":escolha([*MO.STYLES("pescoco"),"nenhum"],"Pescoço"),
  "eyes":escolha([*MO.STYLES("olho"),"nenhum"],"Olhos"),"eye_color":txt("#RRGGBB"),"horns":escolha([*MO.STYLES("chifre"),"nenhum"],"Chifres"),"horn_color":txt("#RRGGBB"),"ears":escolha([*MO.STYLES("orelha"),"nenhum"],"Orelhas"),
  "arms":escolha([*MO.STYLES("braco"),"nenhum"],"Braços"),"arm_pairs":{"type":"integer","description":"0 a 3"},"legs":escolha([*MO.STYLES("perna"),"nenhum"],"Pernas"),"leg_pairs":{"type":"integer","description":"Conforme o corpo: 1, 2 ou 4"},"wings":escolha([*MO.STYLES("asa"),"nenhum"],"Asas"),
  "tail":escolha([*MO.STYLES("cauda"),"nenhum"],"Cauda"),"back":escolha([*MO.STYLES("dorso"),"nenhum"],"Costas"),"shell":escolha([*MO.STYLES("casco"),"nenhum"],"Carapaça"),"tentacles":{"type":"integer","description":"0 a 12 em volta da base"},
  "skin":escolha(MO.SKINS,"Pele"),"color":txt("#RRGGBB da pele"),"second_color":txt("#RRGGBB da barriga e da membrana da asa"),"claw_color":txt("#RRGGBB de garra e dente"),"back_color":txt("#RRGGBB da crista ou juba"),
  "head_size":num("1 é o normal"),"arm_size":num("1 é o normal"),"leg_size":num("1 é o normal"),"wing_size":num("1 é o normal"),"mouth_open_deg":num("0 a 45"),"low_poly":onoff("true: facetado e leve")}),"location_m":V("Centro no chão"),"rotation_deg":giro,"attach":attach},("name",)),
ferramenta("edit_monster","Troca peças, cor, tamanho ou quantidade num monstro do add_monster. O que alguém mudou numa peça fica.",
 {"object":txt("SN_Nome do monstro ou de uma peça dele"),**{k:{x:y for x,y in v.items() if x!="description"} for k,v in monstro.items()},"reset":onoff("Refaz do molde, inclusive o que foi mudado à mão")},("object",)),
ferramenta("animate_monster","Anima um monstro do add_monster num ciclo que repete sem salto: pernas, asas, boca, cauda e tentáculos juntos.",
 {"object":txt("SN_Nome"),"action":escolha(MO.ACTIONS,"O que ele faz"),"frame_start":inteiro,"frame_end":inteiro,"cycle_frames":{"type":"integer","description":"Quadros de um ciclo; sem ele, pelo tamanho do bicho"},"distance_m":num("Quanto anda para a frente no total"),"strength":num("0.1 a 2; 1 é o normal")},("object",)),
ferramenta("wear_item","Veste uma peça em pessoa do add_human ou em monstro, no tamanho e no lugar certos do corpo, presa ao osso: "+", ".join(WE.ITEMS)+". Blusa, calça, vestido e sapato de pessoa são de edit_human (outfit, top, bottom, shoes).",
 {"object":txt("SN_Nome da pessoa ou do monstro"),"item":escolha(WE.ITEMS,"A peça"),"side":escolha(("esquerda","direita","ambos"),"Peças de mão, pulso, ombro, braço e canela"),"color":txt("#RRGGBB"),"material":escolha(S.SURFACES,"Material"),"detail_color":txt("#RRGGBB"),"second_color":txt("#RRGGBB: fita, forro, detalhe"),"scale":num("1 é o tamanho do corpo"),"name":txt("SN_Nome; opcional"),"keep_hair":onoff("Chapéu esconde o cabelo; true mostra")},("object","item")),
ferramenta("find_sound","Procura na biblioteca de sons livres: carro, moto, caminhão, trem, avião, passos por piso, risada, choro, 30 animais, casa, chuva, vento, explosão, máquina. Busca em português. Devolve o id classe/evento.",
 {"query":txt("Ex.: porta do carro batendo"),"limit":inteiro},("query",)),
ferramenta("add_motion_sound","Sonoriza sozinho um objeto já animado, no quadro certo. Veículo: partida, motor que acompanha a velocidade com troca de marcha, freada, portas e capô abrindo e batendo. Pessoa: passo a cada pé que toca o chão. Animal: andar e voz. Objeto que cai: batida. Com câmera na cena, o som passa de um lado para o outro. Chame de novo se a animação mudar.",
 {"object":txt("SN_Nome"),"floor":escolha(O.FLOORS,"Piso dos passos"),"impact":escolha(O.IMPACTS,"Som da batida de objeto solto"),"engine":onoff("false tira o motor; true liga até parado"),"start":onoff("Partida no começo; padrão true"),"stop":onoff("Desliga quando para"),
  "horn_frames":{"type":"array","items":inteiro,"description":"Quadros com buzina"},"voice":onoff("Voz do animal; padrão true"),"listen":onoff("Ouvir da câmera; padrão true"),"volume":num("0 a 2")},("object",)),
ferramenta("add_sound","Põe um som num quadro: da biblioteca (sound) ou um arquivo do usuário (path). Som contínuo repete sem emenda até until_frame ou o fim da cena.",
 {"sound":txt("id do find_sound; com _2 no fim escolhe a versão"),"path":txt("Arquivo .wav, .mp3, .ogg ou .flac do usuário"),"name":txt("SN_Nome da faixa"),"frame":inteiro,"until_frame":inteiro,"volume":num("0 a 2; fundo 0.2 a 0.4"),"speed":num("0.25 a 4: mais rápido e agudo"),"fade_in_s":num("s"),"fade_out_s":num("s")}),
ferramenta("edit_sound","Muda volume ou quadro de uma faixa de som, silencia ou apaga.",
 {"name":txt("SN_Nome da faixa"),"frame":inteiro,"volume":num("0 a 2"),"mute":{"type":"boolean"},"delete":{"type":"boolean"}},("name",)),
ferramenta("set_environment","Luz pronta da cena inteira, já no tamanho dela, com reflexo e luz indireta. Céu para exterior, interior para cômodo com janela, estúdio com fundo infinito para peça isolada (estudio_escuro valoriza carro e metal). Chame depois de modelar e antes do render; chamar de novo troca tudo.",
 {"preset":escolha([*G.SKIES,*G.STUDIOS],"Ambiente"),"sun_height_deg":num("Altura do sol; baixo dá sombra comprida"),"sun_turn_deg":num("De onde vem o sol; 0 é da frente"),"strength":num("Multiplica a luz"),"exposure":num("Clareia (+) ou escurece (-) a foto"),"background":onoff("Estúdio sem o fundo infinito: false"),"background_color":txt("#RRGGBB do estúdio")},("preset",)),
ferramenta("make_low_poly","Transforma o que já está na cena em low poly facetado de cor chapada: pessoa, animal, modelo importado, veículo ou módulo. Esqueleto e animação continuam. Para peça nova, crie já com low_poly true.",
 {"object":txt("SN_Nome"),"triangles":{"type":"integer","description":"Alvo; padrão 1500. Pessoa pede 3000"},"colors":{"type":"integer","description":"Cores da paleta; padrão 8"},"saturation":num("1 mantém; 1.3 mais vivo")},("object",)),
ferramenta("export_video","Grava a animação em MP4 pela câmera, com o som da cena, em segundo plano. Chame sem argumentos para ver o andamento.",
 {"name":txt("Nome do arquivo"),"camera":txt("SN_Camera"),"width_px":inteiro,"height_px":inteiro,"frame_start":inteiro,"frame_end":inteiro,"quality":escolha(("rascunho","normal","alta"),"Padrão normal"),"cancel":onoff("Para o vídeo em andamento")}),
]
pasta=sys.argv[sys.argv.index('--')+2].rsplit('/',1)[0]
open(pasta+'/catalog_schemas.json','w',encoding='utf-8',newline='\n').write(json.dumps(extra,ensure_ascii=False,indent=2)+'\n')
open(sys.argv[sys.argv.index('--')+2],'w',encoding='utf-8',newline='\n').write(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
print('BYTES',{o['name']:len(json.dumps(o,ensure_ascii=False)) for o in out+extra})
