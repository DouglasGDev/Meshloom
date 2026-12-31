// Roda blender/tests/test_*.py no Blender sem janela, alguns por vez, e diz quem passou.
//   npm run test:blender                   todos
//   npm run test:blender -- scene rig      só os que têm esses nomes
//   npm run test:blender -- --strict       o que foi pulado conta como falha (é o modo do GitHub);
//                                          só escapa o "SEM PLACA", que é da máquina, não do que falta instalar
// O Blender sai com 0 mesmo quando o script morre no meio: o que vale é a linha do veredito.
import { spawn } from 'node:child_process'
import fs from 'node:fs'
import { createRequire } from 'node:module'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const TESTS = path.join(ROOT, 'blender', 'tests')
const TIMEOUT_MS = 20 * 60 * 1000

export function judge({ code, out, strict = false }) {
  const lines = String(out).split(/\r?\n/)
  const failures = lines.filter((line) => /^FAIL\b/.test(line))
  const skipped = lines.filter((line) => /^SKIP\b/.test(line))
  const noGpu = lines.filter((line) => /^SEM PLACA\b/.test(line))
  const passed = lines.some((line) => /^RESULT PASS\b/.test(line) || /^\d+ ok, 0 falhas\b/.test(line))
  const onlySkipped = !passed && skipped.length > 0 && !/^Traceback /m.test(out)
  if (code !== 0 || failures.length || (!passed && !onlySkipped)) return { state: 'falhou', failures, skipped, noGpu }
  if (skipped.length) return { state: strict ? 'falhou' : onlySkipped ? 'pulado' : 'passou em parte', failures, skipped, noGpu }
  return { state: noGpu.length ? 'passou em parte' : 'passou', failures, skipped, noGpu }
}

// O erro sai antes do que o Blender ainda tinha para dizer: o fim da saída sozinho não o mostra.
export function explain(out) {
  const lines = String(out).trim().split(/\r?\n/)
  const start = lines.findIndex((line) => /^Traceback /.test(line))
  return start < 0 ? lines.slice(-25) : [...lines.slice(start, start + 30), '…', ...lines.slice(-5)]
}

export function pick(files, wanted) {
  if (!wanted.length) return files
  const name = (file) => file.replace(/^test_|\.py$/g, '')
  const unknown = wanted.filter((item) => !files.some((file) => name(file) === item))
  if (unknown.length) throw new Error(`Não há teste com este nome: ${unknown.join(', ')}. Há: ${files.map(name).join(', ')}.`)
  return files.filter((file) => wanted.includes(name(file)))
}

function runOne(blender, file) {
  return new Promise((resolve) => {
    const started = Date.now()
    const child = spawn(blender, ['--background', '--factory-startup', '--python-exit-code', '1', '--python', path.join(TESTS, file)], {
      cwd: ROOT,
      windowsHide: true,
      // Sem a placa: ela pode estar ocupada, e o resultado tem de ser o mesmo em toda máquina.
      env: { MESHLOOM_RENDER: 'cpu', ...process.env, PYTHONDONTWRITEBYTECODE: '1' },
      stdio: ['ignore', 'pipe', 'pipe'],
    })
    let out = ''
    const read = (chunk) => (out += chunk)
    child.stdout.setEncoding('utf8').on('data', read)
    child.stderr.setEncoding('utf8').on('data', read)
    const timer = setTimeout(() => {
      out += `\nFAIL passou de ${TIMEOUT_MS / 60000} minutos`
      child.kill()
    }, TIMEOUT_MS)
    const done = (code) => {
      clearTimeout(timer)
      resolve({ file, code, out, seconds: Math.round((Date.now() - started) / 1000) })
    }
    child.on('error', (error) => {
      out += '\nFAIL ' + error.message
      done(-1)
    })
    child.on('close', done)
  })
}

async function main(args) {
  const strict = args.includes('--strict')
  const { findBlender } = createRequire(import.meta.url)('../electron/config.cjs')
  const blender = process.env.MESHLOOM_BLENDER || findBlender()
  if (!blender) throw new Error('Não achei o Blender. Instale pelo app ou aponte MESHLOOM_BLENDER para o blender.exe.')
  const all = fs.readdirSync(TESTS).filter((file) => /^test_\w+\.py$/.test(file)).sort()
  const queue = pick(all, args.filter((arg) => !arg.startsWith('--')))
  const total = queue.length
  // Um Blender por dois núcleos, no máximo 4: sobra máquina para quem está usando.
  const workers = Math.max(1, Math.min(4, Math.floor(os.availableParallelism() / 2)))
  const bad = []
  console.log(`${total} arquivo(s), ${workers} por vez, em ${blender}`)
  const work = async () => {
    for (let file = queue.shift(); file; file = queue.shift()) {
      const result = await runOne(blender, file)
      const verdict = judge({ ...result, strict })
      console.log(`${verdict.state.toUpperCase().padEnd(16)} ${file} (${result.seconds} s)`)
      for (const line of [...verdict.skipped, ...verdict.noGpu]) console.log('    ' + line.slice(0, 200))
      if (verdict.state !== 'falhou') continue
      bad.push(file)
      const why = [...verdict.failures, ...explain(result.out)]
      for (const line of why) console.log('    ' + line.slice(0, 400))
    }
  }
  await Promise.all(Array.from({ length: workers }, work))
  console.log(bad.length ? `\n${bad.length} de ${total} falharam: ${bad.join(', ')}` : `\nNenhuma falha em ${total}.`)
  return bad.length ? 1 : 0
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main(process.argv.slice(2)).then(
    (code) => (process.exitCode = code),
    (error) => {
      console.error(error.message)
      process.exitCode = 1
    }
  )
}
