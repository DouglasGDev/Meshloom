"""Gera modules_schemas.json a partir das tabelas de peças, para o manual não divergir do código.

    blender --background --factory-startup --python blender/acervo/manual_pecas.py -- blender blender/meshloom_addon/modules_schemas.json
"""
import json,sys
sys.path.insert(0,sys.argv[sys.argv.index('--')+1])
from meshloom_addon import modules as M, modules_build as B, modules_things as T, surfaces as S
def linha(k):
    fn,size,st,main,side,txt=M.KINDS[k]
    return f"{k} ({'/'.join(st)+'; ' if st else ''}{'×'.join(f'{v:g}' for v in size)}): {txt}"
kinds=list(M.KINDS)
vec={"type":"array","items":{"type":"number"},"minItems":3,"maxItems":3}
def V(d): return {**vec,"description":d}
num=lambda d:{"type":"number","description":d}
txt=lambda d:{"type":"string","description":d}
attach={"type":"object","description":"Encosta em outra peça sem calcular coordenada: {\"to\":\"SN_Mesa\",\"side\":\"top\"}. front é -Y. align start/center/end no lado; gap_m folga; shift_m ajuste fino.","additionalProperties":False,"required":["to","side"],"properties":{"to":{"type":"string"},"side":{"type":"string","enum":list(M.SIDES)},"align":{"type":"string","enum":["start","center","end"]},"gap_m":{"type":"number"},"shift_m":vec}}
estilos=sorted({s for k in kinds for s in M.KINDS[k][2]})
mats=list(S.SURFACES)
out=[
{"name":"add_module","description":"Põe uma peça modular pronta, em medida real, com detalhe, textura e chanfro: parede, porta, telhado, escada, móvel, engrenagem, tubo, roda, contêiner... Primeira escolha quando existe o kind; add_shape fica para a forma que não existe aqui. Origem no centro da base; frente para -Y; Z de location_m é o chão da peça. Omita o que não quer mudar. Peças (estilos; L×P×A padrão em m): "+". ".join(linha(k) for k in kinds)+".",
 "parameters":{"type":"object","additionalProperties":False,"required":["name","kind"],"properties":{
  "name":txt("SN_Nome"),"kind":{"type":"string","enum":kinds},"style":{"type":"string","enum":estilos,"description":"Só os do kind; sem ele, o primeiro da lista"},
  "width_m":num("Largura em X. Roda, parafuso, engrenagem, cadeira e afins: uma medida só escala tudo"),"depth_m":num("Profundidade em Y"),"height_m":num("Altura em Z; no tubo é o diâmetro"),
  "material":{"type":"string","enum":mats},"color":txt("#RRGGBB; sozinha, recolore o material da peça"),
  "detail_material":{"type":"string","enum":mats,"description":"Batente, ferragem, calçada, apoio"},"detail_color":txt("#RRGGBB"),
  "second_material":{"type":"string","enum":mats,"description":"Verso da parede, tampo, estofado, colcha, oitão"},"second_color":txt("#RRGGBB"),
  "count":{"type":"integer","description":"Dentes, portas, prateleiras, degraus, lugares, pás, voltas... conforme o kind"},
  "openings":{"type":"array","description":"Vãos da parede, x_m contado da ponta esquerda ao centro do vão","items":{"type":"object","additionalProperties":False,"required":["kind"],"properties":{"kind":{"type":"string","enum":["porta","janela","vao"]},"x_m":{"type":"number"},"width_m":{"type":"number"},"height_m":{"type":"number"},"sill_m":{"type":"number"},"style":{"type":"string"},"open_deg":{"type":"number"}}}},
  "open_deg":num("Abertura de porta e portão, 0 a 170"),"overhang_m":num("Beiral do telhado"),"rail":{"type":"boolean","description":"Escada com corrimão"},
  "path_m":{"type":"array","description":"Tubo: pontos [x,y,z] do caminho","items":vec},
  "location_m":V("Centro da base"),"rotation_deg":{"description":"Giro em Z, ou [x,y,z]","anyOf":[{"type":"number"},vec]},"attach":attach,
  "repeat":{"type":"object","description":"Fileira ou grade numa peça só, emendada: {\"count\":[4,1,3]} faz 4 lado a lado e 3 andares","additionalProperties":False,"required":["count"],"properties":{"count":{"type":"array","items":{"type":"integer"},"minItems":3,"maxItems":3},"gap_m":vec}}}}},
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
open(sys.argv[sys.argv.index('--')+2],'w',encoding='utf-8',newline='\n').write(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
print('BYTES',{o['name']:len(json.dumps(o,ensure_ascii=False)) for o in out})
