import { existsSync } from 'node:fs'
import { spawn, spawnSync } from 'node:child_process'
import path from 'node:path'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'

const require = createRequire(import.meta.url)
const here = path.dirname(fileURLToPath(import.meta.url))
const appDir = path.resolve(here, '..')
const dev = process.argv.includes('--dev')

function installed(name) {
  try {
    require.resolve(name)
    return true
  } catch {
    return false
  }
}

// O Vite 8 não abre em Node antigo, e o erro dele não diz isso.
const [major, minor] = process.versions.node.split('.').map(Number)
if (major < 20 || (major === 20 && minor < 19) || (major === 22 && minor < 12)) {
  console.error(`[meshloom] este Node é o ${process.versions.node}; instale o 22.12 ou mais novo: https://nodejs.org`)
  process.exit(1)
}

// Clone novo ou dependência que entrou depois: instala antes de tentar abrir.
const manifest = require('../package.json')
const missing = Object.keys({ ...manifest.dependencies, ...manifest.devDependencies }).filter(
  (name) => !existsSync(path.join(appDir, 'node_modules', name)) && !installed(name)
)
if (missing.length) {
  console.log('[meshloom] instalando dependências: ' + missing.join(', '))
  // O npm start repassa a própria configuração por npm_config_*, e o npm 12 recusa parte dela
  // aqui (EALLOWSCRIPTS). A instalação de dentro lê a configuração do zero.
  const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => !/^npm_/i.test(key)))
  const result = spawnSync('npm install', { cwd: appDir, stdio: 'inherit', shell: true, env })
  if (result.status !== 0) process.exit(result.status ?? 1)
}
// O npm 12 não roda o postinstall de ninguém, e é ele que baixa o binário do Electron.
const electronDir = path.dirname(require.resolve('electron/package.json'))
if (!existsSync(path.join(electronDir, 'path.txt'))) {
  console.log('[meshloom] baixando o Electron (só na primeira vez)')
  const result = spawnSync(process.execPath, [path.join(electronDir, 'install.js')], { stdio: 'inherit' })
  if (result.status !== 0) process.exit(result.status ?? 1)
}
const electronPath = require('electron')

async function main() {
  let server = null
  let url = ''
  if (dev) {
    const { createServer } = await import('vite')
    server = await createServer({ configFile: path.join(appDir, 'vite.config.cjs') })
    await server.listen()
    url = 'http://127.0.0.1:5180'
    console.log('[meshloom] renderer em ' + url)
  } else {
    const { build } = await import('vite')
    await build({ configFile: path.join(appDir, 'vite.config.cjs') })
  }
  const env = { ...process.env, MESHLOOM_DEV_URL: url }
  delete env.ELECTRON_RUN_AS_NODE
  const child = spawn(electronPath, ['.'], {
    cwd: appDir,
    env,
    stdio: 'inherit',
  })
  child.on('exit', (code) => {
    if (server) server.close()
    process.exit(code ?? 0)
  })
}

main().catch((error) => {
  console.error(error)
  process.exit(1)
})
