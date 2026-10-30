const test = require('node:test')
const assert = require('node:assert/strict')

const {
  decodeDdgUrl,
  parseLiteResults,
  parseHtmlResults,
  isPrivateAddress,
  assertPublicUrl,
  fetchPage,
  webSearch,
  runWebTool,
} = require('../electron/web.cjs')

const LITE_HTML = `
<html><body><table>
<tr class="result-sponsored">
  <td>1.&nbsp;</td>
  <td><a rel="nofollow" href="//duckduckgo.com/y.js?ad_domain=loja&uddg=x" class='result-link'>Casa e Decor no Mercado Livre</a></td>
</tr>
<tr class="result-sponsored">
  <td>&nbsp;&nbsp;&nbsp;</td>
  <td class='result-snippet'>Anúncio patrocinado de cadeiras.</td>
</tr>
<tr>
  <td valign="top">1.&nbsp;</td>
  <td><a rel="nofollow" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexemplo.com%2Fcadeira&amp;rut=abc" class='result-link'>Altura da cadeira de jantar</a></td>
</tr>
<tr>
  <td>&nbsp;&nbsp;&nbsp;</td>
  <td class='result-snippet'>O assento fica a <b>45 cm</b> do chão na maioria das cadeiras.</td>
</tr>
<tr>
  <td>&nbsp;&nbsp;&nbsp;</td>
  <td><span class='link-text'>exemplo.com/cadeira</span></td>
</tr>
<tr>
  <td valign="top">2.&nbsp;</td>
  <td><a rel="nofollow" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Foutro.org%2Fmesa&amp;rut=def" class='result-link'>Altura padrão de mesa</a></td>
</tr>
<tr>
  <td>&nbsp;&nbsp;&nbsp;</td>
  <td class='result-snippet'>Mesas de jantar têm cerca de 75 cm.</td>
</tr>
<tr>
  <td>&nbsp;&nbsp;&nbsp;</td>
  <td><span class='link-text'>outro.org/mesa</span></td>
</tr>
<tr>
  <td><a rel="nofollow" href="https://duckduckgo.com/duckduckgo-help-pages/" class='result-link'>more info</a></td>
</tr>
</table></body></html>`

const HTML_HTML = `
<html><body>
<div class="result">
  <a rel="nofollow" class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexemplo.org%2Fmesa&amp;rut=1">Mesa padrão</a>
  <a class="result__snippet" href="//duckduckgo.com/l/?uddg=x">Tampo entre 74 e 76 cm do chão.</a>
</div>
<div class="result">
  <a rel="nofollow" class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexemplo.org%2Fcadeira&amp;rut=2">Cadeira padrão</a>
  <a class="result__snippet" href="//duckduckgo.com/l/?uddg=y">Assento em torno de 45 cm.</a>
</div>
</body></html>`

test('decodifica URL de redirecionamento do DuckDuckGo', () => {
  assert.equal(
    decodeDdgUrl('//duckduckgo.com/l/?uddg=https%3A%2F%2Fexemplo.com%2Fa%3Fb%3D1&amp;rut=1'),
    'https://exemplo.com/a?b=1'
  )
  assert.equal(decodeDdgUrl('https://duckduckgo.com/y.js?ad=1'), '')
  assert.equal(decodeDdgUrl('https://exemplo.com/direto'), 'https://exemplo.com/direto')
  assert.equal(decodeDdgUrl(''), '')
})

test('parse do lite ignora patrocinado e pareia título, trecho e domínio', () => {
  const results = parseLiteResults(LITE_HTML)
  assert.equal(results.length, 2)
  assert.deepEqual(results.map((item) => item.url), [
    'https://exemplo.com/cadeira',
    'https://outro.org/mesa',
  ])
  assert.equal(results[0].title, 'Altura da cadeira de jantar')
  assert.match(results[0].snippet, /45 cm/)
  assert.equal(results[0].domain, 'exemplo.com/cadeira')
  assert.equal(results[1].domain, 'outro.org/mesa')
  assert.ok(!results.some((item) => /mercado livre/i.test(item.title)))
})

test('parse do html extrai resultado e trecho', () => {
  const results = parseHtmlResults(HTML_HTML)
  assert.equal(results.length, 2)
  assert.equal(results[0].url, 'https://exemplo.org/mesa')
  assert.match(results[0].snippet, /74 e 76 cm/)
  assert.equal(results[1].domain, 'exemplo.org')
})

test('bloqueia IPs e faixas privadas', () => {
  for (const address of ['127.0.0.1', '10.1.2.3', '192.168.0.5', '172.20.0.1', '169.254.1.1', '100.100.100.100', '0.0.0.0', '224.0.0.1']) {
    assert.equal(isPrivateAddress(address), true, address)
  }
  assert.equal(isPrivateAddress('93.184.216.34'), false)
  assert.equal(isPrivateAddress('::1'), true)
  assert.equal(isPrivateAddress('fd00::1'), true)
  assert.equal(isPrivateAddress('fe80::1'), true)
  assert.equal(isPrivateAddress('::ffff:10.0.0.1'), true)
  assert.equal(isPrivateAddress('2606:2800:220:1:248:1893:25c8:1946'), false)
})

test('assertPublicUrl recusa local, protocolo, porta e credenciais', async () => {
  await assert.rejects(assertPublicUrl('http://127.0.0.1/'), (error) => error.code === 'PRIVATE_URL')
  await assert.rejects(assertPublicUrl('http://localhost:443/'), (error) => error.code === 'PRIVATE_URL')
  await assert.rejects(assertPublicUrl('http://[::1]/'), (error) => error.code === 'PRIVATE_URL')
  await assert.rejects(assertPublicUrl('file:///C:/Windows/win.ini'), (error) => error.code === 'INVALID_PARAM')
  await assert.rejects(assertPublicUrl('http://exemplo.com:8080/'), (error) => error.code === 'INVALID_PARAM')
  await assert.rejects(assertPublicUrl('http://user:senha@exemplo.com/'), (error) => error.code === 'INVALID_PARAM')
  await assert.rejects(
    assertPublicUrl('https://intranet.exemplo.com/', {
      lookup: async () => [{ address: '10.0.0.7', family: 4 }],
    }),
    (error) => error.code === 'PRIVATE_URL' && /10\.0\.0\.7/.test(error.message)
  )
  const ok = await assertPublicUrl('https://exemplo.com/pagina', {
    lookup: async () => [{ address: '93.184.216.34', family: 4 }],
  })
  assert.equal(ok.hostname, 'exemplo.com')
})

function fakeResponse({ status = 200, type = 'text/html; charset=utf-8', body = '', location = '' } = {}) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: {
      get: (name) => {
        const key = String(name).toLowerCase()
        if (key === 'content-type') return type
        if (key === 'location') return location
        return null
      },
    },
    text: async () => body,
    arrayBuffer: async () => Buffer.from(body),
  }
}

const publicLookup = async () => [{ address: '93.184.216.34', family: 4 }]

test('fetchPage lê html, extrai título e texto, e trunca', async () => {
  const page = await fetchPage('https://exemplo.com/cadeira', {
    lookup: publicLookup,
    fetchImpl: async () =>
      fakeResponse({
        body: '<html><head><title>Guia da cadeira</title><script>alert(1)</script></head><body><h1>Medidas</h1><p>Assento a 45 cm.</p></body></html>',
      }),
  })
  assert.equal(page.title, 'Guia da cadeira')
  assert.match(page.text, /Medidas/)
  assert.match(page.text, /45 cm/)
  assert.doesNotMatch(page.text, /alert\(1\)/)

  const long = await fetchPage('https://exemplo.com/longa', {
    lookup: publicLookup,
    maxChars: 1000,
    fetchImpl: async () => fakeResponse({ type: 'text/plain', body: 'a'.repeat(5000) }),
  })
  assert.equal(long.chars, 1000)
  assert.equal(long.truncated, true)
})

test('fetchPage segue redirecionamento público e bloqueia o privado', async () => {
  let calls = 0
  const page = await fetchPage('https://exemplo.com/a', {
    lookup: publicLookup,
    fetchImpl: async () => {
      calls += 1
      if (calls === 1) return fakeResponse({ status: 302, location: 'https://exemplo.com/b' })
      return fakeResponse({ body: '<html><title>B</title><p>destino</p></html>' })
    },
  })
  assert.match(page.url, /\/b$/)
  assert.equal(calls, 2)

  await assert.rejects(
    fetchPage('https://exemplo.com/a', {
      lookup: publicLookup,
      fetchImpl: async () => fakeResponse({ status: 301, location: 'http://10.0.0.1/admin' }),
    }),
    (error) => error.code === 'PRIVATE_URL'
  )
})

test('fetchPage recusa binário, 404 e página vazia', async () => {
  await assert.rejects(
    fetchPage('https://exemplo.com/foto', {
      lookup: publicLookup,
      fetchImpl: async () => fakeResponse({ type: 'image/jpeg', body: 'x'.repeat(2048) }),
    }),
    (error) => error.code === 'WEB_FETCH_TYPE'
  )
  await assert.rejects(
    fetchPage('https://exemplo.com/nao-existe', {
      lookup: publicLookup,
      fetchImpl: async () => fakeResponse({ status: 404 }),
    }),
    (error) => error.code === 'WEB_FETCH_FAILED' && /404/.test(error.message)
  )
  await assert.rejects(
    fetchPage('https://exemplo.com/vazio', {
      lookup: publicLookup,
      fetchImpl: async () => fakeResponse({ type: 'text/html', body: '<html><body></body></html>' }),
    }),
    (error) => error.code === 'WEB_FETCH_EMPTY'
  )
  await assert.rejects(
    fetchPage('https://exemplo.com/bin', {
      lookup: publicLookup,
      fetchImpl: async () => {
        const buffer = Buffer.from([0x74, 0x00, 0x00, 0x01, 0x02, 0x03])
        return {
          ok: true,
          status: 200,
          headers: { get: () => 'text/plain' },
          arrayBuffer: async () => buffer,
        }
      },
    }),
    (error) => error.code === 'WEB_FETCH_TYPE'
  )
})

test('webSearch usa o lite e cai para o html quando vazio', async () => {
  const queries = []
  const found = await webSearch('altura cadeira', {
    fetchImpl: async (url) => {
      queries.push(url)
      return fakeResponse({ body: LITE_HTML })
    },
  })
  assert.equal(found.results.length, 2)
  assert.equal(found.engine, 'duckduckgo')
  assert.match(queries[0], /lite\.duckduckgo\.com/)

  const fallback = await webSearch('altura cadeira', {
    fetchImpl: async (url) => {
      queries.push(url)
      return fakeResponse({ body: url.includes('/lite/') ? '<html></html>' : HTML_HTML })
    },
  })
  assert.equal(fallback.results.length, 2)
  assert.ok(queries.some((url) => url.includes('html.duckduckgo.com')))

  await assert.rejects(
    webSearch('xyzabracadabra', {
      fetchImpl: async () => fakeResponse({ body: '<html><body>sem resultados</body></html>' }),
    }),
    (error) => error.code === 'WEB_SEARCH_EMPTY'
  )
  await assert.rejects(
    webSearch('cadeira', {
      fetchImpl: async () => {
        throw new Error('getaddrinfo ENOTFOUND')
      },
    }),
    (error) => error.code === 'WEB_SEARCH_FAILED' && /ENOTFOUND/.test(error.message)
  )
  await assert.rejects(webSearch(''), (error) => error.code === 'INVALID_PARAM')
})

test('runWebTool devolve links e texto marcado como não confiável', async () => {
  const search = await runWebTool(
    'web_search',
    { query: 'altura cadeira' },
    { fetchImpl: async () => fakeResponse({ body: LITE_HTML }) }
  )
  assert.equal(search.ok, true)
  assert.match(search.summary, /https:\/\/exemplo\.com\/cadeira/)
  assert.match(search.summary, /web_fetch/)
  assert.equal(search.data.results[0].domain, 'exemplo.com/cadeira')

  const page = await runWebTool(
    'web_fetch',
    { url: 'https://exemplo.com/cadeira' },
    {
      lookup: publicLookup,
      fetchImpl: async () => fakeResponse({ body: '<html><title>Guia</title><p>45 cm</p></html>' }),
    }
  )
  assert.equal(page.ok, true)
  assert.equal(page.data.untrusted, true)
  assert.match(page.summary, /Guia/)

  const bad = await runWebTool('web_fetch', { url: 'file:///etc/passwd' })
  assert.equal(bad.ok, false)
  assert.equal(bad.error.code, 'INVALID_PARAM')

  const unknown = await runWebTool('web_nada', {})
  assert.equal(unknown.error.code, 'UNSUPPORTED')
})
