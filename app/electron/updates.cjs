// Aviso de versão nova: pergunta ao GitHub qual é a última publicada. Só avisa; quem baixa e
// instala é o usuário. Falha de rede é silêncio: ninguém precisa saber que a consulta não deu.
const REPO = 'DouglasGDev/Meshloom'
const LATEST_URL = `https://api.github.com/repos/${REPO}/releases/latest`
const EVERY_MS = 12 * 60 * 60 * 1000

function parseVersion(value) {
  const match = /^v?(\d{1,5})\.(\d{1,5})\.(\d{1,5})$/.exec(String(value || '').trim())
  return match ? match.slice(1).map(Number) : null
}

function isNewer(candidate, current) {
  const [a, b] = [parseVersion(candidate), parseVersion(current)]
  if (!a || !b) return false
  const index = a.findIndex((part, i) => part !== b[i])
  return index >= 0 && a[index] > b[index]
}

// O endereço é montado aqui, com o número conferido: nada da resposta abre no navegador.
function releaseUrl(version) {
  return parseVersion(version) ? `https://github.com/${REPO}/releases/tag/v${version}` : ''
}

// Acervo, peças e sons também são releases, e versão sem instalador ainda não serve a ninguém.
function readRelease(data, current) {
  const parts = data && !data.draft && !data.prerelease ? parseVersion(data.tag_name) : null
  if (!parts || !isNewer(data.tag_name, current)) return null
  if (!(data.assets || []).some((asset) => /\.exe$/i.test(String(asset && asset.name)))) return null
  const about = /^Meshloom [\d.]+:\s*(.+)$/.exec(String(data.name || '').replace(/\s+/g, ' ').trim())
  return { version: parts.join('.'), current, about: about ? about[1].slice(0, 120) : '' }
}

async function checkUpdate({ current, fetchImpl = fetch, timeoutMs = 8000 }) {
  try {
    const response = await fetchImpl(LATEST_URL, {
      headers: { accept: 'application/vnd.github+json', 'user-agent': 'Meshloom' },
      signal: AbortSignal.timeout(timeoutMs),
    })
    return response.ok ? readRelease(await response.json(), current) : null
  } catch {
    return null
  }
}

function updatesEnabled(env = process.env) {
  return !/^(0|false|off|no)$/i.test(String(env.MESHLOOM_UPDATE_CHECK || ''))
}

module.exports = { EVERY_MS, LATEST_URL, checkUpdate, isNewer, readRelease, releaseUrl, updatesEnabled }
