const minute = 60_000
const hour = 60 * minute

export function freshness(retrieved, state, now = Date.now()) {
  const age = Math.max(0, now - retrieved)
  if (!Number.isFinite(age)) return {tone:'amber', label:'Update time unavailable'}
  if (age >= 24 * hour) return {tone:'red', label:'Catalog may be outdated'}
  if (state === 'paused') return {tone:'amber', label:'Updates temporarily paused'}
  if (age >= 6 * hour) return {tone:'amber', label:'Catalog update delayed'}
  const minutes = Math.floor(age / minute)
  const relative = minutes < 1 ? 'just now' : minutes < 60
    ? minutes + (minutes === 1 ? ' minute ago' : ' minutes ago')
    : minutes < 120 ? '1 hour ago' : Math.floor(minutes / 60) + ' hours ago'
  return {tone:'green', label:'Updated ' + relative}
}

export function noticeText(state, tone, date) {
  if (state === 'paused') return 'Updates temporarily paused. Showing apps from ' + date + '.'
  if (tone === 'red') return 'This catalog may be outdated. Last updated ' + date + '.'
  return ''
}

export function watchFreshness(container, retrieved) {
  const notice = document.getElementById('sync-notice')
  const button = container.querySelector('button')
  const time = container.querySelector('time')
  const reload = container.querySelector('a')
  let state, busy = false, checked = 0
  if (!Number.isFinite(+retrieved)) return
  time.dateTime = retrieved.toISOString()
  time.textContent = retrieved.toLocaleString(undefined, {dateStyle:'medium', timeStyle:'long'})
  reload.href = location.href
  container.hidden = false

  const expand = show => {
    button.setAttribute('aria-expanded', String(show))
    time.hidden = !show
  }
  const render = () => {
    const {tone, label} = freshness(retrieved, state)
    const noticeLabel = noticeText(state, tone, retrieved.toLocaleDateString(undefined, {dateStyle:'medium'}))
    if (notice.textContent !== noticeLabel) {
      notice.textContent = noticeLabel
      notice.hidden = !noticeLabel
    }
    notice.dataset.tone = tone
    button.dataset.tone = tone
    button.textContent = label
    button.setAttribute('aria-label', label + '. Last successful update ' + time.textContent)
  }
  button.onclick = () => expand(time.hidden)
  container.addEventListener('keydown', event => {
    if (event.key === 'Escape') expand(false)
  })
  document.addEventListener('pointerdown', event => {
    if (!container.contains(event.target)) expand(false)
  })
  container.addEventListener('focusout', event => {
    if (!container.contains(event.relatedTarget)) expand(false)
  })
  async function tick() {
    if (document.hidden) return
    render()
    if (busy || Date.now() - checked < 5 * minute) return
    busy = true
    checked = Date.now()
    try {
      const response = await fetch(new URL('data/status.json', import.meta.url),
        {cache:'no-cache', signal:AbortSignal.timeout(8000)})
      if (!response.ok) return
      const status = await response.json()
      const published = Date.parse(status.lastSuccessfulSync)
      if (published >= +retrieved) {
        state = status.state
        // Never claim a newer time for listings that are still on screen.
        reload.hidden = published === +retrieved
        render()
      }
    } catch {
      // The local export is sufficient to keep tracking staleness offline.
    } finally {
      busy = false
    }
  }
  reload.onclick = event => { event.preventDefault(); location.reload() }
  document.addEventListener('visibilitychange', tick)
  setInterval(tick, minute)
  tick()
}
