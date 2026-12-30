const test = require('node:test')
const assert = require('node:assert/strict')
const { LATEST_URL, checkUpdate, isNewer, readRelease, releaseUrl, updatesEnabled } = require('../electron/updates.cjs')

const release = (extra = {}) => ({
  tag_name: 'v0.10.0',
  name: 'Meshloom 0.10.0: projetos e desfazer',
  assets: [{ name: 'Meshloom-Instalador-0.10.0.exe' }],
  ...extra,
})

test('compara versões por número, não por letra', () => {
  assert.equal(isNewer('v0.10.0', '0.9.9'), true)
  assert.equal(isNewer('1.0.0', '0.99.99'), true)
  assert.equal(isNewer('0.5.0', '0.5.0'), false)
  assert.equal(isNewer('0.4.9', '0.5.0'), false)
  assert.equal(isNewer('acervo-2', '0.5.0'), false)
})

test('avisa só de versão do app, publicada, com instalador e mais nova', () => {
  assert.deepEqual(readRelease(release(), '0.5.0'), { version: '0.10.0', current: '0.5.0', about: 'projetos e desfazer' })
  assert.equal(readRelease(release({ name: 'Outro nome' }), '0.5.0').about, '')
  for (const odd of [{ tag_name: 'acervo-2' }, { draft: true }, { prerelease: true }, { assets: [] }, { assets: [{ name: 'fonte.zip' }] }]) {
    assert.equal(readRelease(release(odd), '0.5.0'), null)
  }
  assert.equal(readRelease(release(), '0.10.0'), null)
  assert.equal(readRelease(null, '0.5.0'), null)
})

test('consulta sem mandar nada do usuário; sem rede ou com recusa, fica quieto', async () => {
  let asked
  const reply = (body, ok = true) => async (url, options) => {
    asked = { url, headers: options.headers }
    return { ok, json: async () => body }
  }
  assert.equal((await checkUpdate({ current: '0.5.0', fetchImpl: reply(release()) })).version, '0.10.0')
  assert.deepEqual(asked, { url: LATEST_URL, headers: { accept: 'application/vnd.github+json', 'user-agent': 'Meshloom' } })
  assert.equal(await checkUpdate({ current: '0.5.0', fetchImpl: reply({}, false) }), null)
  assert.equal(await checkUpdate({ current: '0.5.0', fetchImpl: async () => { throw new Error('sem rede') } }), null)
})

test('a página aberta é sempre a do Meshloom', () => {
  assert.equal(releaseUrl('0.6.0'), 'https://github.com/DouglasGDev/Meshloom/releases/tag/v0.6.0')
  for (const bad of ['', '../x', '0.6.0/../../outro', undefined]) assert.equal(releaseUrl(bad), '')
})

test('dá para desligar, e o aviso sobrevive a trocar de projeto', async () => {
  assert.equal(updatesEnabled({}), true)
  assert.equal(updatesEnabled({ MESHLOOM_UPDATE_CHECK: '0' }), false)
  const { applyEvent, createInitialState, restoreState } = await import('../src/state.js')
  const update = { version: '0.6.0', current: '0.5.0', about: '' }
  assert.deepEqual(applyEvent(createInitialState(), { type: 'update.available', ts: 1, data: update }).update, update)
  assert.deepEqual(restoreState({ update }).update, update)
})
