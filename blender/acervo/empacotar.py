"""Junta gente/ e bichos/ num zip pronto para publicar e mostra o hash para app/electron/setup.cjs.

    python empacotar.py <pasta com gente/ e bichos/> <saída.zip> <versão>
"""

import hashlib
import json
import os
import sys
import zipfile

SOURCE, TARGET, VERSION = sys.argv[1:4]
PEOPLE = """# Licenças do acervo do Meshloom

## Pessoas: CC0 1.0 (domínio público)

Corpo, alvos de forma, pesos, peles, olhos e roupas vêm dos dados do MakeHuman e dos pacotes da
comunidade MakeHuman, todos publicados em CC0:
https://static.makehumancommunity.org/about/license.html

Autores das peças, com agradecimento: {authors}.

O logotipo MakeHuman foi retirado das roupas. O Meshloom não é afiliado ao projeto MakeHuman.

## Animais: CC0 e CC BY 4.0

Cada modelo tem autor, licença e endereço em bichos/CREDITOS.md. Nos CC BY, publicar uma cena com o
animal exige citar o autor. Texto da licença: https://creativecommons.org/licenses/by/4.0/
"""

people = json.load(open(os.path.join(SOURCE, "gente", "gente.json"), encoding="utf-8"))
authors = people.get("autores") or []
authors = ", ".join(sorted(set(authors.values() if isinstance(authors, dict) else authors), key=str.lower)) or "comunidade MakeHuman"
files = [
    os.path.relpath(os.path.join(root, name), SOURCE).replace("\\", "/")
    for part in ("gente", "bichos")
    for root, _, names in os.walk(os.path.join(SOURCE, part))
    for name in names
    if not name.startswith("_")
]
with zipfile.ZipFile(TARGET, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as out:
    out.writestr(f"acervo/acervo-{VERSION}.txt", f"Acervo de pessoas e animais do Meshloom, versão {VERSION}.\n")
    out.writestr("acervo/LICENCAS.md", PEOPLE.format(authors=authors))
    for name in sorted(files):
        out.write(os.path.join(SOURCE, name), "acervo/" + name)
print(len(files), "arquivos", round(os.path.getsize(TARGET) / 1e6), "MB", hashlib.sha256(open(TARGET, "rb").read()).hexdigest())
