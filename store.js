import {categories, sorts, selectApps, loadStore} from './catalog.js'
import {watchFreshness} from './freshness.js'
import {icon, fillIcons} from './icons.js'

const $ = selector => document.querySelector(selector)
const dialog = $('#info')
const input = $('#search')
const sortMenu = $('#sort-options')
const sortButton = $('#sort')
const gallery = $('#apps')
let apps, saved, state

const searchSorts = {relevance: 'Best match', ...sorts}
const activeSort = () => state.q.trim() ? state.rank || 'relevance' : state.sort

function read(key, fallback) {
  try { return JSON.parse(localStorage.getItem('una:' + key)) ?? fallback }
  catch { return fallback }
}

function remember(key, value) {
  try { localStorage.setItem('una:' + key, JSON.stringify(value)) }
  catch { $('#announce').textContent = 'Browser storage unavailable. Changes last for this visit.' }
}

function el(tag, cls, ...children) {
  const node = document.createElement(tag)
  if (cls) node.className = cls
  node.append(...children)
  return node
}

function button(cls, label, action, ...children) {
  const b = el('button', cls, ...children)
  b.setAttribute('aria-label', label)
  b.onclick = action
  return b
}

function getState() {
  const params = new URLSearchParams(location.search)
  const choice = (key, options, fallback) => Object.hasOwn(options, params.get(key)) ? params.get(key) : fallback
  const developer = params.get('developer')
  return {
    q: params.get('q') || '',
    category: choice('category', categories, 'all'),
    sort: choice('sort', sorts, 'downloads'),
    rank: choice('rank', sorts, ''),
    saved: params.get('saved') === '1',
    developer: apps.some(a => a.authorId === developer) ? developer : ''
  }
}

function change(changes) {
  Object.assign(state, changes)
  if (!state.q.trim()) state.rank = ''
  const url = new URL(location.href)
  url.searchParams.delete('literal') // Older shared links used a separate search mode.
  for (const [key, value] of Object.entries(state)) {
    if (!value || (key === 'category' && value === 'all') || (key === 'sort' && value === 'downloads')) {
      url.searchParams.delete(key)
    } else url.searchParams.set(key, value === true ? 1 : value)
  }
  history.replaceState(null, '', url)
  render()
}

function setView(next) {
  gallery.className = next === 'list' ? 'list' : 'grid'
  for (const b of document.querySelectorAll('[data-view]')) {
    b.setAttribute('aria-pressed', b.dataset.view === gallery.className)
  }
}

function imageFor(app) {
  const holder = el('span', 'art')
  const img = el('img')
  img.loading = 'lazy'
  img.alt = ''
  img.width = img.height = 60
  function fallback() { holder.textContent = app.name.slice(0, 1) }
  if (app.iconPath || app.remote) {
    img.onerror = () => {
      if (app.remote && img.src !== app.remote) img.src = app.remote
      else fallback()
    }
    img.src = app.iconPath || app.remote
    holder.append(img)
  } else fallback()
  return holder
}

function styleSave(b, app) {
  const on = saved.has(app.id)
  b.setAttribute('aria-pressed', on)
  b.title = on ? 'Remove from saved' : 'Save ' + app.name
  if (b.querySelector('span')) b.querySelector('span').textContent = on ? 'Saved' : 'Save'
}

function saveButton(app, withLabel = false) {
  const b = button('save', 'Save ' + app.name, () => {
    if (saved.has(app.id)) saved.delete(app.id)
    else saved.add(app.id)
    remember('bookmarks', [...saved])
    updateSaved()
    for (const other of document.querySelectorAll('.save')) {
      if (other.dataset.app === app.id) styleSave(other, app)
    }
    if (state.saved && !dialog.open) render()
  }, icon('bookmark'))
  b.dataset.app = app.id
  if (withLabel) b.append(el('span'))
  styleSave(b, app)
  return b
}

function updateSaved() {
  $('#badge').hidden = saved.size === 0
  $('#badge').textContent = saved.size
  $('#saved').setAttribute('aria-pressed', state.saved)
  $('#saved').title = state.saved ? 'Return to all apps' : 'View saved apps'
}

function category(app) {
  const kind = app.kinds[0]
  const names = {activity:'Activity', utility:'Utility', clockface:'Watch face', glance:'Glance'}
  const tag = el('span', 'tag', names[kind] || kind || 'App')
  tag.dataset.kind = kind
  return tag
}

function stats(app) {
  const reviews = app.reviews.toLocaleString()
  const downloads = app.downloads.toLocaleString()
  const rating = el('span', 'rating', icon('star'), app.rating ? String(app.rating) : 'Unrated')
  if (app.rating) rating.append(el('span', 'muted', '(' + reviews + ')'))
  rating.title = app.rating ? app.rating + ' out of 5 from ' + reviews + ' reviews' : 'No ratings yet'
  const count = el('span', 'downloads', icon('download'), downloads)
  count.title = downloads + ' downloads'
  for (const item of [rating, count]) item.setAttribute('aria-label', item.title)
  return el('div', 'stats', rating, count)
}

function size(app) {
  if (!app.size) return 'Unknown'
  return app.size >= 1e6 ? (app.size / 1e6).toFixed(2) + ' MB' : Math.ceil(app.size / 1000) + ' KB'
}

function listing(app) {
  const link = el('a', '', app.name)
  link.href = '?app=' + encodeURIComponent(app.id)
  link.onclick = e => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
    e.preventDefault()
    const url = new URL(location.href)
    url.searchParams.set('app', app.id)
    history.pushState({fromCatalog: true}, '', url)
    openDetail(app)
  }
  const heading = el('div', 'identity', el('h2', '', link), el('span', 'author', app.author))
  // Clamp the browser's accessible preview too. Full text is in the dialog.
  const summary = app.description.replaceAll('**', '').replace(/^REQUIRES FIRMWARE [\d.]+\s+/i,'')
  const description = el('p', 'summary', summary.length > 240 ? summary.slice(0, 240) + '…' : summary)
  const metrics = stats(app)
  if (['small','large'].includes(activeSort())) metrics.append(el('span','size',size(app)))
  return el('article', 'app', imageFor(app), heading, description, metrics, category(app), saveButton(app))
}

function resetFilters() {
  change({q: '', developer: '', category: 'all'})
}

function empty() {
  const noSaved = state.saved && !saved.size
  return el('div', 'empty', icon(noSaved ? 'bookmark' : 'search'),
    el('h2', '', noSaved ? 'No saved apps yet' : 'No matching apps'),
    el('p', '', noSaved ? 'Use the bookmark on any app to save it here.' : 'Try another name or clear your filters.'),
    noSaved ? button('primary', 'Browse all apps', () => change({saved:false}), 'Browse all apps')
            : button('primary', 'Clear all filters', resetFilters, 'Clear filters'))
}

function render() {
  const query = state.q.trim()
  const sort = activeSort()
  const rows = selectApps(apps, {...state, sort}, saved)
  if (input.value !== state.q) input.value = state.q
  $('#clear').hidden = !state.q
  $('kbd').hidden = Boolean(state.q)
  $('h1').textContent = state.saved ? 'Saved apps' : 'App Store'
  updateSaved()
  for (const b of $('#categories').children) b.setAttribute('aria-pressed', state.category === b.dataset.kind)
  const total = state.saved ? saved.size : apps.length
  $('#total').textContent = total
  $('h1').dataset.count = String(total)
  $('#sort span').textContent = searchSorts[sort]
  for (const b of sortMenu.children) {
    b.hidden = b.dataset.sort === 'relevance' && !query
    b.setAttribute('aria-pressed', sort === b.dataset.sort)
  }
  const developer = apps.find(a => a.authorId === state.developer)
  const count = rows.length + (rows.length === 1 ? ' app' : ' apps') + (developer ? ' by ' + developer.author : '')
  $('#announce').textContent = count
  $('#matches').textContent = count
  $('.status').hidden = !query && !(rows.length && (state.developer || state.category !== 'all'))
  $('#reset').hidden = !rows.length
  const items = rows.length ? rows.map(listing) : [empty()]
  gallery.replaceChildren(...items)
  gallery.setAttribute('aria-busy', 'false')
}

function show(content, share) {
  $('#content').replaceChildren(content)
  $('#share').hidden = !share
  $('#share span').textContent = 'Copy link'
  if (!dialog.open) dialog.showModal()
  dialog.scrollTop = 0
}

async function copy(b, text) {
  const label = b.querySelector('span')
  const original = label.textContent
  try {
    await navigator.clipboard.writeText(text)
    label.textContent = 'Copied'
    setTimeout(() => { label.textContent = original }, 1600)
  } catch {
    window.prompt('Copy this text', text)
  }
}

const viewer = $('#viewer')

function enlarge(app, images, position) {
  const photo = viewer.querySelector('img')
  const label = viewer.querySelector('span')
  const move = step => {
    position = (position + step + images.length) % images.length
    photo.src = images[position]
    const caption = images === app.previews ? 'Preview ' + (position + 1) + ' of ' + images.length : 'App icon'
    label.textContent = caption
    photo.alt = app.name + ' — ' + caption
  }
  $('#previous').hidden = $('#next').hidden = images.length === 1
  $('#previous').onclick = () => move(-1)
  $('#next').onclick = () => move(1)
  $('#dismiss').onclick = () => viewer.close()
  viewer.onkeydown = event => {
    if (event.key === 'ArrowLeft') move(-1)
    if (event.key === 'ArrowRight') move(1)
  }
  let start
  photo.ontouchstart = event => { start = event.touches.length === 1 && event.touches[0] }
  photo.ontouchend = event => {
    if (!start || event.touches.length) return
    const dx = event.changedTouches[0].clientX - start.clientX
    const dy = event.changedTouches[0].clientY - start.clientY
    if (Math.abs(dx) > Math.max(40, Math.abs(dy))) move(dx < 0 ? 1 : -1)
  }
  viewer.onclick = event => {
    if (event.target !== viewer) return
    const r = viewer.getBoundingClientRect()
    if (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom) viewer.close()
  }
  viewer.onclose = () => photo.removeAttribute('src')
  move(0)
  viewer.showModal()
}

function previewStrip(app) {
  const strip = el('div', 'previews')
  strip.setAttribute('role', 'group')
  strip.setAttribute('aria-label', 'Store previews')
  for (const [index, path] of app.previews.entries()) {
    const img = el('img')
    img.alt = ''
    img.loading = 'lazy'
    img.decoding = 'async'
    const thumb = button('shot', 'Enlarge preview ' + (index + 1) + ' of ' + app.previews.length,
      () => enlarge(app, app.previews, index), img)
    img.onerror = () => {
      thumb.remove()
      if (!strip.childElementCount) strip.remove()
    }
    strip.append(thumb)
    img.src = path
  }
  return strip
}

function openDetail(app) {
  const developer = button('by', 'Show all apps by ' + app.author, () => {
    exitDialog(() => {
      change({q: '', category: 'all', saved: false, developer: app.authorId})
      window.scrollTo(0, 0)
    })
  }, app.author)
  const title = el('h2', '', app.name)
  title.id = 'dialog-title'
  const artwork = app.iconPath
    ? button('enlarge-icon', 'Enlarge app icon', () => enlarge(app, [app.iconPath], 0), imageFor(app))
    : imageFor(app)
  const head = el('div', 'detail-head', artwork, el('div', '', title, developer))
  const meta = el('div', 'meta', category(app), stats(app), el('span', '', 'v' + app.version), el('span', '', size(app)))
  const body = el('div', 'detail', head, meta, el('p', 'long', app.description.replaceAll('**','')))
  if (app.previews.length) meta.after(previewStrip(app))
  if (app.notes && app.notes !== app.version && app.notes !== app.description) {
    body.append(el('details', '', el('summary', '', 'What’s new in ' + app.version), el('p', 'long', app.notes)))
  }
  const name = button('primary', 'Copy app name', e => copy(e.currentTarget, app.name), icon('copy'), el('span','','Copy app name'))
  body.append(el('p', 'hint', 'To install, search for this name in the Store tab of the UNA Watch app.'),
    el('div', 'actions', name, saveButton(app, true)))
  show(body, true)
}

function exitDialog(after) {
  if (history.state?.fromCatalog && new URLSearchParams(location.search).has('app')) {
    if (after) addEventListener('popstate', after, {once: true})
    history.back()
  } else {
    const url = new URL(location.href)
    url.searchParams.delete('app')
    history.replaceState(null, '', url)
    dialog.close()
    if (after) after()
  }
}

function restore() {
  const id = new URLSearchParams(location.search).get('app')
  const app = apps.find(a => a.id === id)
  if (!app && dialog.open) dialog.close()
  const next = getState()
  if (!state || JSON.stringify(state) !== JSON.stringify(next) || next.saved) {
    state = next
    render()
  }
  if (app) openDetail(app)
  else if (id) {
    const title = el('h2', '', 'App unavailable')
    title.id = 'dialog-title'
    show(el('div', 'instructions', title, el('p','','This app isn’t in the current catalog.')), false)
  }
}

function toggleSort(on) {
  sortMenu.hidden = !on
  sortButton.setAttribute('aria-expanded', on)
}

function setup() {
  const ids = read('bookmarks', [])
  saved = new Set(apps.filter(a => Array.isArray(ids) && ids.includes(a.id)).map(a => a.id))
  setView(read('view', 'grid'))
  for (const [id, [label, glyph]] of Object.entries(categories)) {
    const b = button('filter', label, () => change({category: id}), icon(glyph), label)
    b.dataset.kind = id
    if (id === 'clockface') b.replaceChildren(icon(glyph), el('span','full',label), el('span','short','Faces'))
    if (id === 'all') {
      const total = el('span')
      total.id = 'total'
      b.append(total)
    }
    $('#categories').append(b)
  }
  for (const [id, label] of Object.entries(searchSorts)) {
    const b = button('', label, () => {
      change(state.q.trim() ? {rank: id === 'relevance' ? '' : id} : {sort: id})
      toggleSort(false)
      sortButton.focus()
    }, label, icon('check'))
    b.dataset.sort = id
    sortMenu.append(b)
  }
  sortButton.onclick = () => toggleSort(sortMenu.hidden)
  document.addEventListener('click', e => { if (!e.target.closest('.sort')) toggleSort(false) })
  document.addEventListener('focusin', e => { if (!e.target.closest('.sort')) toggleSort(false) })
  for (const b of document.querySelectorAll('[data-view]')) {
    b.onclick = () => { setView(b.dataset.view); remember('view', gallery.className) }
  }
  $('#saved').onclick = () => change({saved: !state.saved, category: 'all', developer: '', q: ''})
  $('#reset').onclick = resetFilters
  $('#clear').onclick = () => { change({q: ''}); input.focus() }
  input.oninput = () => change({q: input.value})
  $('#close').onclick = () => exitDialog()
  dialog.oncancel = e => { e.preventDefault(); exitDialog() }
  dialog.onclick = e => {
    if (e.target !== dialog) return
    const r = dialog.getBoundingClientRect()
    if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) exitDialog()
  }
  $('#share').onclick = e => {
    const link = new URL(location.href)
    link.search = new URLSearchParams({app: link.searchParams.get('app')})
    link.hash = ''
    copy(e.currentTarget, link.href)
  }
  document.addEventListener('keydown', e => {
    if (dialog.open || e.ctrlKey || e.metaKey || e.altKey) return
    if (e.key === '/' && e.target !== input) { e.preventDefault(); input.focus() }
    if (e.key === 'Escape' && !sortMenu.hidden) { toggleSort(false); sortButton.focus() }
  })
  window.addEventListener('popstate', restore)
  restore()
}

fillIcons(document)
fillIcons($('#instructions').content)
$('#help').onclick = () => show($('#instructions').content.cloneNode(true), false)
try {
  const result = await loadStore()
  apps = result.apps
  watchFreshness($('#updated'), result.retrieved)
  setup()
} catch (error) {
  console.error(error)
  gallery.setAttribute('aria-busy', 'false')
  gallery.replaceChildren(el('div', 'empty', el('h2', '', 'Couldn’t load the catalog'),
    el('p', '', 'Check your connection and try again.'), button('primary','Reload',() => location.reload(),'Reload')))
  $('#close').onclick = () => dialog.close()
}
