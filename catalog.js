// The only module that knows the shape of the companion Store export.
export const categories = {
  all: ['All apps', 'grid'],
  clockface: ['Watch faces', 'watch'],
  activity: ['Activities', 'pulse'],
  utility: ['Utilities', 'wrench'],
  glance: ['Glances', 'eye']
}

export const sorts = {
  downloads: 'Most downloaded', rating: 'Highest rated', reviews: 'Most reviewed',
  name: 'Name A–Z', reverse: 'Name Z–A', developer: 'Developer A–Z',
  small: 'Smallest size', large: 'Largest size', original: 'Store order'
}

const collator = new Intl.Collator('en', { sensitivity: 'base', numeric: true })
const byName = (a, b) => collator.compare(a.name, b.name)
const byPopularity = (a, b) => b.downloads - a.downloads || byName(a, b)
const order = {
  downloads: byPopularity,
  rating: (a, b) => b.rating - a.rating || b.reviews - a.reviews || byPopularity(a, b),
  reviews: (a, b) => b.reviews - a.reviews || b.rating - a.rating || byPopularity(a, b),
  name: byName,
  reverse: (a, b) => byName(b, a),
  developer: (a, b) => collator.compare(a.author, b.author) || byName(a, b),
  small: (a, b) => (a.size ?? Infinity) - (b.size ?? Infinity) || byName(a, b),
  large: (a, b) => (b.size ?? -1) - (a.size ?? -1) || byName(a, b)
}
const fold = value => value.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase().trim()
const keywords = text => fold(text).replace(/[^\p{L}\p{N}]+/gu, ' ').trim()
const number = value => Math.max(Number(value) || 0, 0)

export function parseCatalog(payload) {
  if (!Array.isArray(payload?.data) || !payload.data.length) throw Error('No listings')
  const apps = payload.data.map(item => {
    const v = item.lastVersion ?? {}
    const name = item.name.trim()
    const author = item.developer.name.trim()
    const description = item.description?.trim() || ''
    const kinds = (v.categories ?? []).map(c => c.id)
    const labels = kinds.map(k => categories[k]?.[0] || k).join(' ')
    const icon = v.icon
    const iconPath = /^[a-z0-9-]+$/i.test(icon?.id || '') ? 'data/icons/' + icon.id + '.png' : null
    const previews = Array.isArray(item.previewImages) ? item.previewImages
      .map(image => image?.file)
      .filter(file => typeof file === 'string' && /^[a-f0-9]{64}\.(png|jpg|webp)$/.test(file))
      .map(file => 'data/previews/' + file) : []
    const remote = icon?.publicUrl?.startsWith('https://d1ae59zjveti90.cloudfront.net/') ? icon.publicUrl : null
    if (!item.id || !name || !author) throw Error('Incomplete listing')
    return {
      id: String(item.id), name, author, authorId: String(item.developer.id), description, kinds,
      downloads: number(item.downloadsCount), rating: number(item.ratingAvg), reviews: number(item.reviewsCount),
      version: v.version, notes: v.description?.trim(), size: number(v.uappSizeBytes || v.sizeBytes) || null,
      iconPath, remote, previews,
      searchName: keywords(name), searchAuthor: keywords(author),
      words: new Set(keywords([description, labels, ...kinds].join(' ')).split(' '))
    }
  })
  if (new Set(apps.map(a => a.id)).size !== apps.length) throw Error('Duplicate listings')
  return apps
}

export function selectApps(apps, options, saved = new Set()) {
  const query = keywords(options.q || '')
  if (options.q?.trim() && !query) return []
  const terms = query.split(' ')
  const rows = apps.filter(app => {
    if (options.saved && !saved.has(app.id)) return false
    if (options.developer && app.authorId !== options.developer) return false
    if (options.category && options.category !== 'all' && !app.kinds.includes(options.category)) return false
    return !query || terms.every(term => app.searchName.includes(term) ||
      app.searchAuthor.includes(term) || app.words.has(term))
  })

  if (options.sort === 'original') return rows
  if (options.sort === 'relevance' && query) {
    const rank = app => {
      if (app.searchName === query) return 0
      if (app.searchName.startsWith(query)) return 1
      if (app.searchName.includes(query)) return 2
      if (app.searchAuthor === query) return 3
      if (terms.every(term => app.searchName.includes(term))) return 4
      return 5
    }
    return rows.sort((a, b) => rank(a) - rank(b) || byPopularity(a, b))
  }
  return rows.sort(order[options.sort] || byPopularity)
}

export async function loadStore() {
  const res = await fetch(new URL('./data/apps.json', import.meta.url), {cache: 'no-cache'})
  if (!res.ok) throw Error('Catalog unavailable')
  const data = await res.json()
  return { apps: parseCatalog(data), retrieved: new Date(data.retrieved) }
}
