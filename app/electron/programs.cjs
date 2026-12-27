// Pasta própria do Meshloom para os programas que ele baixa, e download conferido por hash.
// Fica fora da pasta do app: sobrevive à atualização e não pede administrador.
const crypto = require('node:crypto')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { spawn } = require('node:child_process')

const STALL_MS = 60000

function programsDir() {
  return process.env.MESHLOOM_PROGRAMS_DIR || path.join(os.homedir(), '.meshloom', 'programas')
}

function programPath(...parts) {
  return path.join(programsDir(), ...parts)
}

// Roda um programa e devolve {code, out}. Nunca rejeita: ausência é resposta, não exceção.
function run(exe, args, { timeoutMs = 20000 } = {}) {
  return new Promise((resolve) => {
    let out = ''
    let child
    try {
      child = spawn(exe, args, { windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] })
    } catch (error) {
      resolve({ code: -1, out: String(error.message || error) })
      return
    }
    const timer = setTimeout(() => child.kill(), timeoutMs)
    const read = (chunk) => {
      out = (out + chunk).slice(-20000)
    }
    child.stdout.on('data', read)
    child.stderr.on('data', read)
    child.on('error', (error) => {
      clearTimeout(timer)
      resolve({ code: -1, out: String(error.message || error) })
    })
    child.on('close', (code) => {
      clearTimeout(timer)
      resolve({ code, out })
    })
  })
}

// Baixa para `file` e só devolve se o hash bater. Conexão parada por 1 min conta como queda.
async function download({ url, algo = 'sha256', hash }, file, onLine = () => {}) {
  const control = new AbortController()
  let timer = setTimeout(() => control.abort(), STALL_MS)
  const digest = crypto.createHash(algo)
  const out = await fs.promises.open(file, 'w')
  try {
    const res = await fetch(url, { signal: control.signal })
    if (!res.ok) throw new Error(`${new URL(url).hostname} respondeu HTTP ${res.status}.`)
    const total = Number(res.headers.get('content-length')) || 0
    let size = 0
    let shown = ''
    for await (const chunk of res.body) {
      clearTimeout(timer)
      timer = setTimeout(() => control.abort(), STALL_MS)
      digest.update(chunk)
      size += chunk.length
      await out.writeFile(chunk)
      const text = total ? `baixando ${Math.floor((size / total) * 100)}%` : `baixando ${Math.round(size / 1e6)} MB`
      if (text !== shown) onLine((shown = text))
    }
  } catch (error) {
    if (control.signal.aborted) throw new Error('A conexão parou no meio do download; tente de novo.')
    if (error.code === 'ENOSPC') throw new Error('O disco encheu durante o download.')
    if (error.message === 'fetch failed') throw new Error(`Sem conexão com ${new URL(url).hostname}.`)
    throw error
  } finally {
    clearTimeout(timer)
    await out.close()
  }
  onLine('conferindo')
  const got = digest.digest(algo === 'sha512' ? 'base64' : 'hex')
  if (got !== hash) throw new Error('O arquivo baixado veio diferente do esperado; não instalei.')
}

function checkSpace(dir, needGb) {
  const { bavail, bsize } = fs.statfsSync(dir)
  const free = (bavail * bsize) / 1e9
  if (free < needGb) throw new Error(`Falta espaço em disco: precisa de ${needGb} GB livres e há ${free.toFixed(1)}.`)
}

// Baixa, extrai e troca a pasta `name` de uma vez: ou fica inteira, ou não muda nada.
async function installArchive(name, source, exe, onLine) {
  fs.mkdirSync(programsDir(), { recursive: true })
  checkSpace(programsDir(), source.needGb)
  const work = fs.mkdtempSync(programPath('.baixando-'))
  try {
    const archive = path.join(work, 'pacote')
    const files = path.join(work, 'arquivos')
    await download(source, archive, onLine)
    onLine('extraindo')
    fs.mkdirSync(files)
    // O tar do Windows abre zip e tgz; o do Git, que pode vir antes no PATH, não abre zip.
    const tar = path.join(process.env.SystemRoot || 'C:\\Windows', 'System32', 'tar.exe')
    const result = await run(tar, ['-xf', archive, '-C', files], { timeoutMs: 900000 })
    if (result.code !== 0) throw new Error('Não consegui extrair o pacote: ' + result.out.trim().slice(0, 160))
    const root = path.join(files, source.root)
    if (!fs.existsSync(path.join(root, exe))) throw new Error('O pacote baixado não tem ' + path.basename(exe) + '.')
    const target = programPath(name)
    fs.rmSync(target, { recursive: true, force: true })
    // O antivírus segura arquivo recém-extraído por instantes; a troca insiste antes de desistir.
    for (let attempt = 1; ; attempt += 1) {
      try {
        fs.renameSync(root, target)
        break
      } catch (error) {
        if (attempt === 20) throw error
        await new Promise((resolve) => setTimeout(resolve, 500))
      }
    }
  } finally {
    fs.rmSync(work, { recursive: true, force: true, maxRetries: 5, retryDelay: 300 })
  }
}

module.exports = { checkSpace, download, installArchive, programPath, programsDir, run }
