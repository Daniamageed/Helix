// ---------- Your pictures and films ----------
// To use your own: put the files in images/ and videos/, then change the lines below.
// [file, caption, description for people who cannot see the picture]
const GALLERY = {
  Mornings: [
    ['images/mornings-1.jpg', 'Eight o’clock, and time for one thing', 'An elderly man in an armchair looks at a clock showing 08:00 with a medication reminder.'],
    ['images/mornings-2.svg', 'First cup', 'A steaming cup of tea beside a sunny window.'],
    ['images/mornings-3.svg', 'The hills before anyone else', 'The sun rises over green hills.'],
    ['images/mornings-4.svg', 'Eat something first', 'A plate with an egg and tomatoes on a green checked cloth.'],
  ],
  Garden: [
    ['images/garden-1.svg', 'Three that survived the summer', 'Three potted plants on a wooden shelf.'],
    ['images/garden-2.svg', 'The good watering can', 'A green watering can beside a row of flowers.'],
    ['images/garden-3.svg', 'Two lemons, finally', 'A branch with green leaves and two lemons.'],
    ['images/garden-4.svg', 'The long way home', 'A path between cypress trees leads to a low sun.'],
  ],
  Together: [
    ['images/together-1.svg', 'Yours is the green one', 'Two steaming cups side by side.'],
    ['images/together-2.svg', 'Saved you a seat', 'Two chairs on a porch at sunset with a cup between them.'],
    ['images/together-3.svg', 'Best of three, he said', 'A backgammon board in the middle of a game.'],
    ['images/together-4.svg', 'Everyone is home', 'Three pairs of shoes in different sizes by a green door.'],
  ],
  Home: [
    ['images/home-1.svg', 'The chair nobody else may use', 'A terracotta armchair under a lamp.'],
    ['images/home-2.svg', 'Half of these are borrowed', 'A full bookcase with a clock, a plant and a cup.'],
    ['images/home-3.svg', 'Water, tablets, done', 'An alarm clock at eight, a glass of water and a weekly pill box.'],
    ['images/home-4.svg', 'Last one awake', 'A cat sleeps on a window sill at night.'],
  ],
}
// [film, still picture, title]
const FILMS = [
  ['videos/sunrise.mp4', 'videos/sunrise.jpg', 'The sun takes its time'],
  ['videos/leaves.mp4', 'videos/leaves.jpg', 'A windy afternoon'],
  ['videos/eight.mp4', 'videos/eight.jpg', 'Nearly eight'],
]

const $ = (selector, from = document) => from.querySelector(selector)
const make = (tag, props = {}, ...children) => {
  const node = Object.assign(document.createElement(tag), props)
  node.append(...children)
  return node
}

// ---------- Envelope ----------
const envelope = $('#envelope'), seal = $('#seal'), note = $('#note'), hint = $('#hint')
seal.addEventListener('click', () => {
  const open = envelope.classList.toggle('is-open')
  seal.setAttribute('aria-expanded', open)
  seal.setAttribute('aria-label', open ? 'Close the envelope' : 'Open the envelope')
  note.inert = !open
  hint.textContent = open ? 'Press the seal to close it' : 'Press the seal to open it'
})

// ---------- Gallery ----------
const tabs = $('#tabs'), prints = $('#prints'), names = Object.keys(GALLERY)
let current = names[0]

function choose(name, focus) {
  current = name
  for (const tab of tabs.children) {
    const on = tab.textContent === name
    tab.setAttribute('aria-selected', on)
    tab.tabIndex = on ? 0 : -1
    if (on) {
      prints.setAttribute('aria-labelledby', tab.id)
      if (focus) tab.focus()
    }
  }
  prints.replaceChildren(...GALLERY[name].map(([src, caption, alt], i) => {
    const print = make('button', { type: 'button', className: 'print' },
      make('span', { className: 'print-face' }, make('img', { src, alt, width: 800, height: 600 }), make('span', { textContent: caption })))
    print.setAttribute('aria-haspopup', 'dialog')
    print.addEventListener('click', () => { show(i); viewer.showModal() })
    return print
  }))
}
names.forEach((name, i) => {
  const tab = make('button', { type: 'button', id: `tab-${i}`, textContent: name })
  tab.setAttribute('role', 'tab')
  tab.setAttribute('aria-controls', 'prints')
  tab.addEventListener('click', () => choose(name))
  tabs.append(tab)
})
tabs.addEventListener('keydown', (e) => {
  const at = names.indexOf(current), last = names.length - 1
  const to = { ArrowRight: at === last ? 0 : at + 1, ArrowLeft: at === 0 ? last : at - 1, Home: 0, End: last }[e.key]
  if (to === undefined) return
  e.preventDefault()
  choose(names[to], true)
})

// ---------- Popup viewer (Escape and returning focus are built into <dialog>) ----------
const viewer = $('#viewer')
let shown = 0
function show(i) {
  const list = GALLERY[current]
  shown = (i + list.length) % list.length
  const [src, caption, alt] = list[shown]
  Object.assign($('#viewer-img'), { src, alt })
  $('#viewer-title').textContent = caption
}
viewer.addEventListener('click', (e) => {
  const step = e.target.dataset.step
  if (step) show(shown + Number(step))
  else if (e.target === viewer || 'close' in e.target.dataset) viewer.close()
})
viewer.addEventListener('keydown', (e) => {
  if (e.key === 'ArrowRight') show(shown + 1)
  if (e.key === 'ArrowLeft') show(shown - 1)
})
viewer.addEventListener('close', () => prints.children[shown]?.focus())
choose(current)

// ---------- Films ----------
const ICON = { play: 'M4 2l12 7-12 7z', pause: 'M3 2h4v14H3zM11 2h4v14h-4z', full: 'M1 1h6v2H3v4H1zM11 1h6v6h-2V3h-4zM1 11h2v4h4v2H1zM15 11h2v6h-6v-2h4z' }
const draw = (button, icon, label) => {
  button.innerHTML = `<svg viewBox="0 0 18 18" aria-hidden="true"><path d="${ICON[icon]}"/></svg>`
  button.setAttribute('aria-label', label)
}
const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`

for (const [src, poster, title] of FILMS) {
  const video = make('video', { src, poster, preload: 'metadata', playsInline: true })
  const play = make('button', { type: 'button' }), full = make('button', { type: 'button' })
  const seek = make('input', { type: 'range', min: 0, max: 100, step: 0.1, value: 0 }), time = make('output', { textContent: '0:00 / 0:00' })
  const screen = make('div', { className: 'screen' }, video, make('div', { className: 'controls' }, play, seek, time, full))
  $('#films').append(make('article', { className: 'film' }, make('div', { className: 'strip' }, screen), make('h3', { textContent: title })))
  time.setAttribute('aria-live', 'off')
  seek.setAttribute('aria-label', `Position in ${title}`)

  const update = () => {
    const length = Number.isFinite(video.duration) ? video.duration : 0
    seek.max = length || 100
    seek.value = video.currentTime
    seek.style.setProperty('--p', `${length ? (video.currentTime / length) * 100 : 0}%`)
    time.textContent = `${clock(video.currentTime)} / ${clock(length)}`
    seek.setAttribute('aria-valuetext', time.textContent.replace('/', 'of'))
  }
  const state = () => draw(play, video.paused ? 'play' : 'pause', `${video.paused ? 'Play' : 'Pause'} ${title}`)
  const toggle = () => { if (video.paused) video.play().catch(state); else video.pause() }
  play.addEventListener('click', toggle)
  video.addEventListener('click', toggle)
  video.addEventListener('play', () => { for (const other of document.querySelectorAll('video')) if (other !== video) other.pause() })
  for (const event of ['play', 'pause', 'ended']) video.addEventListener(event, state)
  for (const event of ['timeupdate', 'loadedmetadata', 'durationchange', 'seeked']) video.addEventListener(event, update)
  seek.addEventListener('input', () => { video.currentTime = Number(seek.value); update() })
  full.addEventListener('click', () => {
    if (document.fullscreenElement) document.exitFullscreen()
    else if (screen.requestFullscreen) screen.requestFullscreen()
    else video.webkitEnterFullscreen?.() // iPhone
  })
  screen.addEventListener('fullscreenchange', () => draw(full, 'full', document.fullscreenElement ? 'Leave full screen' : `Full screen ${title}`))
  draw(full, 'full', `Full screen ${title}`)
  state()
}
