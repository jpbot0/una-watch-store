const paths = {
  moon:'M20.8 13.4A9 9 0 0 1 10.6 3.2 9 9 0 1 0 20.8 13.4Z',
  sun:'M17 12a5 5 0 1 0-10 0 5 5 0 1 0 10 0M12 2v2m0 16v2M2 12h2m16 0h2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4',
  watch:'M7 7l1-5h8l1 5M7 17l1 5h8l1-5M12 9v3l2 1M19 12a7 7 0 1 0-14 0 7 7 0 0 0 14 0',
  pulse:'M2 12h5l3-9 4 18 3-9h5',
  wrench:'M20.8 6.8a6 6 0 0 1-7.7 7.6l-6.5 6.5a2.5 2.5 0 0 1-3.5-3.5l6.5-6.5a6 6 0 0 1 7.6-7.7l-4 4 3.6 3.6z',
  eye:'M1.5 12S5 4.5 12 4.5 22.5 12 22.5 12 19 19.5 12 19.5 1.5 12 1.5 12ZM15 12a3 3 0 1 0-6 0 3 3 0 0 0 6 0',
  grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  list:'M8 5.5h13M8 12h13M8 18.5h13M3 5.5h.6M3 12h.6M3 18.5h.6',
  search:'M17.8 10.4a7.4 7.4 0 1 0-14.8 0 7.4 7.4 0 0 0 14.8 0M16 16l5.5 5.5',
  sort:'M7 4v16m-4-4 4 4 4-4M13 5h8m-8 5h6m-6 5h3',
  bookmark:'M5 5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16l-7-4.7L5 21z',
  star:'M12 2l3 6.3 7 1-5 5 1.2 7-6.2-3.4-6.2 3.4L7 14.3l-5-5 7-1z',
  download:'M12 3v12m-5-5 5 5 5-5M4 15.5V19a1.5 1.5 0 0 0 1.5 1.5h13A1.5 1.5 0 0 0 20 19v-3.5',
  up:'M12 21V3m-7 7 7-7 7 7',
  down:'M6 9l6 6 6-6',
  close:'M5 5l14 14M5 19 19 5',
  external:'M5 19 19 5M6 5h13v13',
  help:'M21.5 12a9.5 9.5 0 1 0-19 0 9.5 9.5 0 0 0 19 0M9 9a3 3 0 1 1 4.2 2.75c-.9.46-1.2 1-1.2 2.1M12 17h.01',
  link:'M10 14l4-4m-4.5-2.5 3-3a5 5 0 1 1 7 7l-3 3M7.5 9.5l-3 3a5 5 0 1 0 7 7l3-3',
  check:'M4 13l5 5L20 6',
  copy:'M8 8h13v13H8zM15 5V3H3v12h2'
}
export function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg','svg')
  svg.setAttribute('class','icon')
  svg.setAttribute('aria-hidden','true')
  svg.setAttribute('viewBox','0 0 24 24')
  const path = document.createElementNS(svg.namespaceURI,'path')
  path.setAttribute('d', paths[name])
  svg.append(path)
  return svg
}
export function fillIcons(root) {
  root.querySelectorAll('[data-icon]').forEach(i => i.replaceWith(icon(i.dataset.icon)))
}
