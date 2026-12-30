export const MAX_IMAGES = 4
const MAX_SIDE = 1536
const MAX_SOURCE_BYTES = 20 * 1024 * 1024
const IMAGE_TYPES = ['image/png', 'image/jpeg', 'image/webp']

export function prepareReference(file) {
  return new Promise((resolve, reject) => {
    if (!file || !IMAGE_TYPES.includes(file.type)) {
      reject(new Error('Use PNG, JPEG ou WebP como referência.'))
      return
    }
    if (file.size > MAX_SOURCE_BYTES) {
      reject(new Error('Imagem acima de 20 MB.'))
      return
    }
    const reader = new FileReader()
    reader.onerror = () => reject(new Error('Não foi possível ler a imagem.'))
    reader.onload = async () => {
      const source = String(reader.result || '')
      try {
        const bitmap = await createImageBitmap(file)
        const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height))
        const canvas = document.createElement('canvas')
        canvas.width = Math.max(1, Math.round(bitmap.width * scale))
        canvas.height = Math.max(1, Math.round(bitmap.height * scale))
        const ctx = canvas.getContext('2d')
        ctx.fillStyle = '#ffffff'
        ctx.fillRect(0, 0, canvas.width, canvas.height)
        ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
        if (bitmap.close) bitmap.close()
        resolve({
          id: `att_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
          name: file.name || 'referencia.jpg',
          dataUrl: canvas.toDataURL('image/jpeg', 0.9),
          width: canvas.width,
          height: canvas.height,
        })
      } catch {
        if (!source.startsWith('data:image/')) {
          reject(new Error('Formato de imagem não suportado.'))
          return
        }
        resolve({
          id: `att_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
          name: file.name || 'referencia',
          dataUrl: source,
          width: 0,
          height: 0,
        })
      }
    }
    reader.readAsDataURL(file)
  })
}

// Imagens de um arrastar ou colar; texto e outros arquivos ficam de fora.
export function photoFiles(transfer) {
  return Array.from(transfer?.files || []).filter((file) => IMAGE_TYPES.includes(file.type))
}
