// Baixa para a máquina de testes o mesmo que o app baixa para o usuário, das mesmas fontes e com o
// mesmo hash: node scripts/ci-programs.cjs blender acervo pecas sons
const fs = require('node:fs')
const { programPath } = require('../electron/programs.cjs')
const { installItem } = require('../electron/setup.cjs')

async function main(ids) {
  for (const id of ids) {
    if (fs.existsSync(programPath(id))) {
      console.log(`${id}: já estava guardado`)
      continue
    }
    const started = Date.now()
    // A troca da pasta é a última etapa: se ela existe, veio inteira.
    await installItem(id, {}, () => {})
    console.log(`${id}: instalado em ${Math.round((Date.now() - started) / 1000)} s`)
  }
}

main(process.argv.slice(2)).catch((error) => {
  console.error(error.message)
  process.exitCode = 1
})
