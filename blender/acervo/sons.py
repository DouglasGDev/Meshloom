"""Monta o acervo de sons (só gravações CC0 do FSD50K): baixa, corta, nivela, emenda e cataloga.

    python -I blender/acervo/sons.py baixar  <metadados> <pasta wav>
    blender --background --factory-startup --python blender/acervo/sons.py -- montar <metadados> <pasta wav> <saída>

Metadados: *_clips_info_FSD50K.json, dev.csv e eval.csv de https://zenodo.org/records/4060432
(os arquivos avulsos vêm do espelho Fhrozen/FSD50k no Hugging Face).
"""

import concurrent.futures
import csv
import json
import os
import sys
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
ESPELHO = "https://huggingface.co/datasets/Fhrozen/FSD50k/resolve/main/clips"


def catalogo(meta):
    info, rotulos = {}, {}
    for parte in ("dev", "eval"):
        info.update(json.load(open(f"{meta}/{parte}_clips_info_FSD50K.json", encoding="utf-8")))
        for linha in csv.DictReader(open(f"{meta}/{parte}.csv")):
            rotulos[linha["fname"]] = (parte, linha["labels"].split(","))
    return info, rotulos


def lista(meta):
    """[(classe, evento, laço, segundos, busca, [(id, parte)])]; recusa o que não for CC0."""
    info, rotulos = catalogo(meta)
    livre = {k for k, v in info.items() if "publicdomain/zero" in v["license"]}
    out = []
    for linha in open(os.path.join(AQUI, "sons_lista.txt"), encoding="utf-8"):
        if not linha.strip() or linha.startswith("#"):
            continue
        nome, modo, segundos, busca, ids = linha.strip().split("|")
        if ids.startswith("@"):  # os mais "puros" do rótulo
            escolha = sorted((k for k in livre if ids[1:] in rotulos[k][1]), key=lambda k: (len(rotulos[k][1]), int(k)))[:3]
        else:
            escolha = [i[:-1] for i in ids.split()]
        ruins = [i for i in escolha if i not in livre]
        if ruins:
            print("FORA (não é CC0):", nome, ruins)
        classe, evento = nome.split("/")
        out.append((classe, evento, modo == "L", float(segundos), busca, [(i, rotulos[i][0]) for i in escolha if i in livre]))
    return out, info


def baixar(meta, pasta):
    os.makedirs(pasta, exist_ok=True)
    alvo = {(i, p) for item in lista(meta)[0] for i, p in item[5]}

    def um(par):
        i, p = par
        destino = f"{pasta}/{i}.wav"
        if os.path.exists(destino):
            return 0
        pedido = urllib.request.Request(f"{ESPELHO}/{p}/{i}.wav", headers={"User-Agent": "meshloom-build/1.0"})
        dados = urllib.request.urlopen(pedido, timeout=60).read()
        open(destino, "wb").write(dados)
        return len(dados)

    with concurrent.futures.ThreadPoolExecutor(8) as grupo:
        total = sum(grupo.map(um, sorted(alvo)))
    print("BAIXADOS", len(alvo), total // 2**20, "MB")


def montar(meta, pasta, saida, parte="0/1"):
    """parte i/n deixa vários processos dividirem a lista; `juntar` fecha o catálogo."""
    import aud
    import numpy as np

    taxa = 44100
    itens, info = lista(meta)
    vez, de = map(int, parte.split("/"))
    itens = itens[vez::de]
    catalog, creditos = [], []
    for classe, evento, laco, maximo, busca, ids in itens:
        for n, (i, _) in enumerate(ids, 1):
            som = aud.Sound(f"{pasta}/{i}.wav")
            x = som.data()
            origem = som.specs[0]
            x = x.mean(1).astype(np.float64)
            x -= x.mean()
            if not len(x) or np.abs(x).max() < 1e-4:
                print("VAZIO", classe, evento, i)
                continue
            if origem != taxa:
                t = np.arange(int(len(x) * taxa / origem)) * origem / taxa
                x = np.interp(t, np.arange(len(x)), x)
            # Silêncio das pontas: envelope de 10 ms contra o pico.
            passo = taxa // 100
            soma = np.cumsum(np.concatenate([[0], x**2]))
            i0, i1 = np.maximum(np.arange(len(x)) - passo // 2, 0), np.minimum(np.arange(len(x)) + passo // 2, len(x))
            env = np.sqrt((soma[i1] - soma[i0]) / passo)
            porta = env.max() * (0.02 if laco else 0.03)
            vivo = np.nonzero(env > porta)[0]
            a, b = max(0, vivo[0] - passo), min(len(x), vivo[-1] + passo * 4)
            x = x[a:b]
            quer = int(maximo * taxa)
            if laco:
                solda = min(int(0.6 * taxa), len(x) // 4)
                if len(x) > quer + solda:  # trecho mais estável
                    m = len(x) // 20
                    blocos = np.array([np.sqrt((x[k : k + quer + solda] ** 2).reshape(-1)[:: 7].mean()) for k in range(0, len(x) - quer - solda + 1, m)])
                    med = np.median(blocos)
                    k = int(np.argmin(np.abs(blocos - med))) * m
                    x = x[k : k + quer + solda]
                rampa = np.sin(np.linspace(0, np.pi / 2, solda))
                corpo = x[: len(x) - solda].copy()
                corpo[:solda] = corpo[:solda] * rampa + x[len(x) - solda :] * rampa[::-1]
                x = corpo
            else:
                if len(x) > quer:
                    alto = int(np.argmax(np.abs(x)))
                    k = max(0, min(alto - int(quer * 0.45), len(x) - quer))
                    x = x[k : k + quer]
                    entra = min(len(x) // 4, int(0.25 * taxa)) if k else 0
                    if entra:
                        x[:entra] *= np.linspace(0, 1, entra)
                sai = min(len(x) // 5, int(0.35 * taxa))
                x[-sai:] *= np.linspace(1, 0, sai) ** 1.5
                x[:88] *= np.linspace(0, 1, 88)
            # Volume parelho: RMS da parte forte, sem estourar o pico.
            janela = np.sort(x[: len(x) // 441 * 441].reshape(-1, 441).std(1)) if len(x) >= 4410 else np.array([x.std()])
            forte = janela[int(len(janela) * 0.7) :].mean()
            x *= min((0.11 if laco else 0.15) / max(forte, 1e-6), 0.89 / np.abs(x).max())
            nome = f"{evento}_{n}.ogg"
            os.makedirs(f"{saida}/{classe}", exist_ok=True)
            aud.Sound.buffer(x.astype(np.float32).reshape(-1, 1).copy(order="C"), taxa).write(
                f"{saida}/{classe}/{nome}", taxa, 1, aud.FORMAT_S16, aud.CONTAINER_OGG, aud.CODEC_VORBIS, 112000)
            catalog.append({"id": f"{classe}/{evento}_{n}", "classe": classe, "evento": evento, "laco": laco, "segundos": round(len(x) / taxa, 2), "busca": busca})
            creditos.append(f"- {classe}/{nome}: “{info[i]['title']}”, por {info[i]['uploader']}, https://freesound.org/s/{i}/")
    json.dump([catalog, creditos], open(f"{saida}/parte_{vez}.json", "w", encoding="utf-8"), ensure_ascii=False)
    print("PARTE", parte, len(catalog))
    if de == 1:
        juntar(saida)


def juntar(saida):
    catalog, creditos = [], []
    for nome in sorted(n for n in os.listdir(saida) if n.startswith("parte_")):
        a, b = json.load(open(f"{saida}/{nome}", encoding="utf-8"))
        catalog, creditos = catalog + a, creditos + b
        os.remove(f"{saida}/{nome}")
    ordem = sorted(range(len(catalog)), key=lambda k: catalog[k]["id"])
    json.dump([catalog[k] for k in ordem], open(f"{saida}/sons.json", "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=0)
    with open(f"{saida}/CREDITOS.md", "w", encoding="utf-8", newline="\n") as f:
        f.write("# Sons\n\nTodas as gravações são CC0 (domínio público): dá para usar em qualquer projeto, sem pedir licença nem citar.\n"
                "Foram cortadas e niveladas para o Meshloom. Vieram do Freesound pelo conjunto FSD50K\n(Fonseca et al., https://zenodo.org/records/4060432). Obrigado a quem gravou:\n\n" + "\n".join(creditos[k] for k in ordem) + "\n")
    open(f"{saida}/sons-1.txt", "w").write(f"{len(catalog)}\n")
    print("SONS", len(catalog), "classes", len({c["classe"] for c in catalog}))


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    {"baixar": baixar, "montar": montar, "juntar": juntar}[args[0]](*args[1:])
