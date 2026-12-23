'use strict'

const $ = id => document.getElementById(id)
const regularVersions = [
  { badge: '–', name: 'Original', color: '#d4dbdf' },
  { badge: 'A', name: 'Integrated', color: '#ff8558' },
  { badge: 'B', name: 'Typical', color: '#63ddc3' },
  { badge: 'C', name: 'Compressed', color: '#b9a0ff' },
]
const peakVersions = [
  regularVersions[0],
  { ...regularVersions[1], name: 'Current cap' },
  { badge: 'A+3', name: 'Up to 3 dB', color: '#8ecbff' },
  { badge: 'A+6', name: 'Up to 6 dB', color: '#ffd46b' },
]
const stamp = seconds => {
  const minutes = Math.floor(seconds / 60)
  const pad = n => String(n).padStart(2, '0')
  return (minutes >= 60 ? Math.floor(minutes / 60) + ':' + pad(minutes % 60) : minutes)
    + ':' + pad(Math.floor(seconds) % 60)
}
const number = value => Number.isFinite(value) ? value.toFixed(1).replace('-', '−') : '—'
const pressed = (button, state) => button.setAttribute('aria-pressed', state)
const child = (parent, tag, text) => {
  const element = document.createElement(tag)
  if (text !== undefined) element.textContent = text
  parent.append(element)
  return element
}
function showError(message = '') {
  $('error').textContent = message
  $('error').hidden = !message
}
const modes = $('peaks') ? ['scan', 'peaks', 'live'] : ['scan', 'live']
const startPeaks = $('peaks') && new URLSearchParams(location.search).get('mode') === 'peaks'
let episodes = [], episode, condition = startPeaks ? 'peaks' : 'scan', blind = false
let versions = startPeaks ? peakVersions : regularVersions
let selected = startPeaks ? 1 : 0, sample = 0, axis = 1, session
function stemFor(index) {
  if (!index) return 'original'
  if (condition === 'peaks') return ['scan-a', 'scan-plus3', 'scan-plus6'][index - 1]
  return condition + '-' + 'abc'[index - 1]
}
const track = index => episode.tracks[stemFor(index)]
const current = () => blind ? session.pairs[session.votes.length][sample] : selected

async function loadLibrary(id) {
  const response = await fetch('./report.json', { cache: 'no-store' })
  if (!response.ok) throw Error('Could not load the audio library. Check the local server and refresh.')
  const report = await response.json()
  selectLibrary(report.episodes, id)
}
function selectLibrary(items,id) {
  episodes = items
  $('episode').replaceChildren(...episodes.map(item => new Option(item.title, item.id)))
  $('studio').hidden = !episodes.length
  $('empty').hidden = !!episodes.length
  if (!episodes.length) return
  const slug = location.hash.slice(1)
  const requested = episodes.find(item => id ? item.id === id : slug && (item.id === slug || item.fixture === slug))
  changeEpisode(requested || episodes[0])
  if (id && !requested) throw Error('Analysis finished. Refresh to check for the new recording.')
}
$('open').onclick = () => $('file').click()
$('start').onclick = () => $('file').click()
$('file').onchange = async () => {
  const [file] = $('file').files
  $('file').value = ''
  if (!file) return
  await importAudio(() => window.processFile(file))
}
async function importAudio(load) {
  if ($('open').disabled) return
  player?.pause()
  stopPreview()
  showError()
  $('open').disabled = $('start').disabled = true
  $('busy').hidden = false
  $('busy').querySelector('span').textContent = 'Preparing audio…'
  document.querySelectorAll('#suggestions button').forEach(b => { b.disabled = true })
  try {
    await load()
  } catch (error) {
    showError(error.message)
  } finally {
    $('open').disabled = $('start').disabled = false
    document.querySelectorAll('#suggestions button').forEach(b => { b.disabled = false })
    $('busy').hidden = true
  }
}

function changeEpisode(item) {
  episode = item
  const index = episodes.indexOf(item)
  $('episode').value = item.id
  history.replaceState(null, '', '#' + (item.local ? 'local' : item.fixture || item.id))
  const others = episodes.slice(index + 1).concat(episodes.slice(0,index))
  if (item.local) others.sort((a,b) => Number(!!b.local)-Number(!!a.local))
  $('destination').replaceChildren(...others.map(ep => new Option(ep.title,ep.id)))
  $('reverse').checked = false
  $('counter').textContent = 'Episode ' + (index + 1) + ' / ' + episodes.length
  $('prev').disabled = $('next').disabled = episodes.length === 1
  $('title').textContent = item.title
  $('format').textContent = [item.voice, item.rate / 1000 + ' kHz', item.channels === 1 ? 'Mono' : 'Stereo'].filter(Boolean).join(' · ')
  $('description').textContent = item.description
  $('duration').textContent = stamp(item.duration)
  $('seek').max = item.duration
  $('segments').replaceChildren()
  for (const part of item.segments) {
    const button = child($('segments'), 'button')
    child(button, 'span', stamp(part.start))
    button.append(part.label)
    button.onclick = () => seek(part.start)
  }
  renderView(0, false)
}
$('episode').onchange = () => changeEpisode(episodes[$('episode').selectedIndex])
for (const [id, offset] of [['prev', -1], ['next', 1]]) {
  $(id).onclick = () => changeEpisode(episodes[(episodes.indexOf(episode) + offset + episodes.length) % episodes.length])
}
if ($('tapExample')) {
  $('tapExample').onclick = () => changeEpisode(episodes.find(ep => ep.id === '04-peak-test'))
}
for (const mode of modes) {
  $(mode).onclick = () => {
    if (mode === condition) return
    if (mode === 'peaks' || condition === 'peaks') {
      if (selected > 1) selected = 1
      const url = new URL(location.href)
      if (mode === 'peaks') url.searchParams.set('mode', mode)
      else url.searchParams.delete('mode')
      history.replaceState(null, '', url)
    }
    condition = mode
    versions = mode === 'peaks' ? peakVersions : regularVersions
    renderView(blind ? 0 : position, !blind && playing())
  }
}
for (const view of ['blind', 'overview']) {
  $(view).onclick = () => {
    if (blind === (view === 'blind')) return
    blind = !blind
    renderView(0, false)
  }
}

const body = document.querySelector('tbody')
function versionButton(parent, index) {
  const version = versions[index]
  const button = child(parent, 'button')
  button.style.setProperty('--tone', version.color)
  child(button, 'i', version.badge)
  button.append(version.name)
  return button
}
function renderView(start, resume) {
  stopPlayer()
  showError()
  pressed($('blind'), blind)
  pressed($('overview'), !blind)
  for (const mode of modes) pressed($(mode), condition === mode)
  if ($('peakGuide')) {
    $('peakGuide').hidden = blind || condition !== 'peaks'
    $('tapExample').hidden = episode.id === '04-peak-test'
    if (!blind && condition === 'peaks') {
      const delta = i => Math.max(0, track(i).scanGain - track(1).scanGain)
      $('peakDelta').textContent = delta(3) < 0.05
        ? 'All three settings use essentially the same gain here.'
        : 'Before limiting, A+3 adds ' + number(delta(2)) + ' dB and A+6 adds ' +
          number(delta(3)) + ' dB on this clip.'
    }
  }
  $('summary').hidden = $('meter').hidden = blind
  if ($('suggested')) $('suggested').hidden = blind
  $('test').hidden = !blind
  $('compare').hidden = blind || episodes.length < 2
  $('exportOverview').hidden = !saved.length
  $('deck').hidden = false
  body.replaceChildren()
  $('choices').replaceChildren()
  $('tooltip').hidden = true
  if (blind) {
    $('wav').removeAttribute('href')
    $('csv').removeAttribute('href')
    if (!renderTrial()) return
  } else {
    for (let i = 0; i < versions.length; i++) {
      versionButton($('choices'), i).onclick = () => choose(i)
      const row = child(body, 'tr')
      versionButton(child(row, 'td'), i)
      const data = track(i)
      for (const value of [data.lufs, data.host, data.peak, data.lra]) child(row, 'td', number(value))
      row.onclick = () => choose(i)
    }
  }
  switchTrack(start, resume)
}
function choose(index) {
  if (index === (blind ? sample : selected)) return
  if (blind) sample = index
  else selected = index
  switchTrack(position, playing())
}
function switchTrack(start, resume) {
  stopPlayer()
  showError()
  const version = blind ? sample : selected
  Array.from($('choices').children).forEach((button, i) => pressed(button, version === i))
  const data = track(current())
  if (!blind) {
    Array.from(body.children).forEach((row, i) => {
      row.classList.toggle('selected', i === version)
      pressed(row.querySelector('button'), i === version)
    })
    $('wav').href = data.audio
    $('csv').href = data.csv
    const filename = (episode.fixture || 'local-clip').replace(/\.wav$/,'')+'-'+(selected ? condition+'-'+versions[selected].badge : 'original')
    $('wav').download = filename+'.wav'
    $('csv').download = filename+'.csv'
    const source = condition === 'live' ? 'Live uses only audio heard so far.' : 'Full scan uses the entire clip.'
    const label = condition === 'peaks' && selected ? versions[selected].badge : versions[selected].name
    $('hint').textContent = source + ' Switch versions at the same time position. Downloads use ' + label + '.'
    drawChart()
  }
  loadAudio(data.audio, start, resume)
}

// A single active element keeps the inactive versions silent and avoids
// fetching every large WAV. Ignore callbacks from a superseded load.
let player, position = 0
const playing = () => !!player && !player.paused && !player.ended
function stopPlayer() {
  stopPreview()
  if (!player) return
  player.pause()
  player.removeAttribute('src')
  player.load()
  player = null
}
function loadAudio(url, start, resume) {
  const audio = player = new Audio()
  const active = handler => () => { if (audio === player) handler() }
  audio.volume = $('volume').value / 100
  audio.preload = 'metadata'
  audio.onloadedmetadata = active(() => { audio.currentTime = position })
  let audibleStart = null
  audio.onplaying = active(() => { audibleStart = audio.currentTime })
  audio.onseeking = active(() => { audibleStart = null })
  audio.ontimeupdate = active(() => {
    if (audio.readyState && !audio.seeking) updateTime(audio.currentTime)
    if (!blind || heard.has(sample)) return
    if (audio.seeking || audio.paused || audio.muted || !audio.volume) {
      audibleStart = null
    } else if (audibleStart === null) {
      audibleStart = audio.currentTime
    } else if (audio.currentTime - audibleStart >= 0.2) {
      heard.add(sample)
      updateVoteButtons()
    }
  })
  audio.onpause = audio.onplay = audio.onended = active(updatePlay)
  audio.onerror = active(() => showError('Could not load the audio. Check the local server and refresh.'))
  audio.src = url
  updateTime(start)
  updatePlay()
  if (resume) play()
}
function play() {
  stopPreview()
  const audio = player
  audio.play().catch(error => {
    if (audio !== player || error.name === 'AbortError') return
    updatePlay()
    showError('Playback could not start. Try pressing play again.')
  })
}
function updatePlay() {
  $('playShape').setAttribute('d', playing() ? 'M5 4h5v16H5z M14 4h5v16h-5z' : 'M6 3v18l15-9z')
  $('play').setAttribute('aria-label', playing() ? 'Pause' : 'Play')
}
function fill(input) {
  input.style.setProperty('--pos', 100 * input.value / input.max + '%')
}
function updateTime(seconds) {
  position = Math.min(episode.duration, Math.max(seconds, 0))
  $('elapsed').textContent = stamp(position)
  $('seek').value = position
  $('seek').setAttribute('aria-valuetext', stamp(position))
  fill($('seek'))
  if (!blind) placeNeedle()
  episode.segments.forEach(({ start, end }, i) => {
    $('segments').children[i].classList.toggle('current', position >= start && position < end)
  })
}
function seek(seconds) {
  stopPreview()
  updateTime(seconds)
  if (player.readyState) player.currentTime = position
}
$('play').onclick = () => playing() ? player.pause() : play()
$('restart').onclick = () => { seek(0); play() }
$('seek').oninput = () => seek(Number($('seek').value))
$('volume').oninput = () => {
  fill($('volume'))
  if (preview) preview.output.gain.value = $('volume').value / 100
  if (player) player.volume = $('volume').value / 100
}
fill($('volume'))
document.addEventListener('keydown', event => {
  if (event.code === 'Space' && event.target === document.body && player && !event.repeat) {
    event.preventDefault()
    $('play').click()
  }
})


// Horizontal padding is shared between the plot, playback needle and pointer.
const canvas = document.querySelector('canvas')
const left = 38, right = 22
const plotWidth = () => canvas.clientWidth - left - right
const x = seconds => left + seconds / episode.duration * plotWidth()
const placeNeedle = () => { $('needle').style.left = x(position) + 'px' }
const visible = () => $('solo').checked ? [selected] : [0, 1, 2, 3]

function drawChart() {
  if (!episode || blind || !canvas.clientWidth) return
  const ctx = canvas.getContext('2d')
  const w = canvas.clientWidth, h = canvas.clientHeight
  canvas.width = w * devicePixelRatio
  canvas.height = h * devicePixelRatio
  ctx.scale(devicePixelRatio, devicePixelRatio)
  ctx.font = '11px Consolas, monospace'
  ctx.textBaseline = 'middle'
  const loudness = axis === 1
  pressed($('loudness'), loudness)
  pressed($('gain'), !loudness)
  $('unit').textContent = loudness ? 'LUFS' : 'dB'
  const target = loudness ? -16 : 0
  // Keep a common scale while changing tracks, even when isolating one.
  let low = target - 3, high = target + 3
  for (let i = 0; i < versions.length; i++) {
    for (const point of track(i).points) {
      if (Number.isFinite(point[axis])) {
        low = Math.min(low, point[axis])
        high = Math.max(high, point[axis])
      }
    }
  }
  const step = [2, 4, 6, 10, 15, 20, 30, 50].find(n => high - low < n * 5) || 100
  low = target - step * Math.ceil((target - low) / step)
  high = target + step * Math.ceil((high - target) / step)
  const bottom = h - 26, top = 10
  const y = level => bottom - (level - low) / (high - low) * (bottom - top)
  const end = w - right
  function line(x1, y1, x2, y2, color) {
    ctx.strokeStyle = color
    ctx.beginPath()
    ctx.moveTo(x1, y1)
    ctx.lineTo(x2, y2)
    ctx.stroke()
  }
  ctx.textAlign = 'right'
  for (let level = low; level <= high; level += step) {
    const ref = level === target
    ctx.fillStyle = ref ? '#ffad89' : '#a4adae'
    ctx.fillText(String(level).replace('-', '−'), left - 10, y(level))
    ctx.setLineDash(ref ? [5, 4] : [])
    line(left, y(level), end, y(level), ref ? '#ff995dba' : '#ffffff1c')
  }
  ctx.setLineDash([])
  ctx.textAlign = 'center'
  ctx.fillStyle = '#b0baba'
  const ticks = Math.max(2, Math.min(10, Math.floor(plotWidth() / 84)))
  for (let i = 0; i <= ticks; i++) {
    const t = i / ticks * episode.duration
    line(x(t), top, x(t), bottom, '#ffffff10')
    const label = episode.duration < 8 ? t.toFixed(1) + 's' : stamp(t)
    ctx.fillText(label, x(t), h - 10)
  }
  for (const part of episode.segments) {
    if (part.start > 0) line(x(part.start), top, x(part.start), bottom, '#ffffff4d')
  }

  // Break traces at silence or incomplete measurement windows.
  const order = visible().filter(i => i !== selected).concat(selected)
  let hasData = false
  for (const i of order) {
    const color = versions[i].color
    const points = track(i).points
    const path = new Path2D()
    let startX = null, lastX = null
    const gradient = ctx.createLinearGradient(0, top, 0, bottom)
    gradient.addColorStop(0, color + '36')
    gradient.addColorStop(1, color + '02')
    const area = new Path2D()
    function finish() {
      if (startX === null) return
      area.lineTo(lastX, bottom)
      area.lineTo(startX, bottom)
      area.closePath()
      startX = null
    }
    for (const point of points) {
      const level = point[axis]
      if (!Number.isFinite(level)) {
        finish()
        continue
      }
      hasData = true
      const px = x(point[0]), py = y(level)
      if (startX === null) {
        path.moveTo(px, py)
        area.moveTo(px, py)
        startX = px
      }
      path.lineTo(px, py)
      area.lineTo(px, py)
      lastX = px
    }
    finish()
    if (i === selected) {
      ctx.fillStyle = gradient
      ctx.fill(area)
    }
    ctx.lineWidth = i === selected ? 2.6 : 1.6
    ctx.lineJoin = ctx.lineCap = 'round'
    ctx.strokeStyle = color + (i === selected ? 'ff' : 'cf')
    ctx.stroke(path)
  }
  if (!hasData) {
    ctx.fillStyle = '#fff'
    ctx.fillText('No readings available', w / 2, h / 2 - 12)
  }
  placeNeedle()
}
$('loudness').onclick = () => { axis = 1; drawChart() }
$('gain').onclick = () => { axis = 2; drawChart() }
$('solo').onchange = drawChart
new ResizeObserver(drawChart).observe(canvas)
function pointerTime(event) {
  const px = event.clientX - canvas.getBoundingClientRect().left
  return Math.max(0, Math.min(1, (px - left) / plotWidth())) * episode.duration
}
function nearest(points, time) {
  if (!points.length) return null
  let a = 0, b = points.length - 1
  while (b - a > 1) {
    const mid = Math.floor((a + b) / 2)
    if (points[mid][0] < time) a = mid
    else b = mid
  }
  return points[time - points[a][0] < points[b][0] - time ? a : b][axis]
}
canvas.onclick = event => seek(pointerTime(event))
canvas.onpointermove = event => {
  const seconds = pointerTime(event)
  const tooltip = $('tooltip')
  tooltip.hidden = false
  tooltip.textContent = stamp(seconds) + ' · ' + $('unit').textContent
  for (const index of visible()) {
    const value = nearest(track(index).points, seconds)
    const label = versions[index].name.padEnd(12) + number(value).padStart(5)
    child(tooltip, 'div', label).style.color = versions[index].color
  }
  const px = x(seconds)
  tooltip.style.left = (px + tooltip.offsetWidth + 12 > canvas.clientWidth ?
    Math.max(0, px - tooltip.offsetWidth - 12) : px + 12) + 'px'
}
canvas.onpointerleave = () => { $('tooltip').hidden = true }


// One round per episode and condition. Save only after a vote and never
// include the mapping for an unrated pair in a downloaded results file.
const storageKey = 'level-check.v1'
let saved = [], persistent = true
try {
  const stored = JSON.parse(localStorage.getItem(storageKey) || '[]')
  if (Array.isArray(stored)) saved = stored
} catch {
  persistent = false
}
const heard = new Set()
function shuffle(items) {
  for (let i = items.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[items[i], items[j]] = [items[j], items[i]]
  }
  return items
}
function createRound(previous) {
  // A random directed cycle puts each algorithm on each side once.
  // Reverse that cycle on repeat rounds and reshuffle the pair order.
  const [a, b, c] = shuffle([1, 2, 3])
  const pairs = previous ? previous.pairs.map(([x, y]) => [y, x]) : [[a, b], [b, c], [c, a]]
  return {
    episodeId: episode.id, title: episode.local ? 'Local clip' : episode.title, condition,
    roundId: crypto.randomUUID(), pairs: shuffle(pairs), votes: [],
  }
}
function renderTrial(nextRound = false) {
  const previous = saved.findLast(item => item.episodeId === episode.id && item.condition === condition)
  session = previous && !nextRound ? previous : createRound(previous)
  sample = 0
  heard.clear()
  const count = session.votes.length
  const done = count === 3
  $('deck').hidden = $('vote').hidden = done
  $('results').hidden = $('export').hidden = !done
  $('round').textContent = done ? 'Round complete' : 'Pair ' + (count + 1) + ' of 3'
  $('storage').textContent = persistent ?
    'Votes stay in this browser. Names are revealed after all three pairs.' :
    'Browser storage unavailable. Export your votes before leaving the page.'
  if (done) {
    $('pairs').replaceChildren()
    for (const [index, vote] of session.votes.entries()) {
      const pair = session.pairs[index].map(i => versions[i].badge + ' · ' + versions[i].name)
      const decision = vote.preferred === 'tie' ? 'Tie' : 'Preferred ' + vote.preferred
      child($('pairs'), 'p', (index + 1) + '. ' + pair.join(' vs. ') + ' — ' + decision)
    }
    return false
  }
  if (count) {
    $('alias').value = session.listener
    $('setup').value = session.setup
  }
  $('alias').disabled = $('setup').disabled = !!count
  $('flags').replaceChildren()
  for (let i = 0; i < 2; i++) {
    const label = 'Sample ' + (i + 1)
    const choice = child($('choices'), 'button', label)
    choice.style.setProperty('--tone', '#ff9668')
    choice.onclick = () => choose(i)
    const group = child($('flags'), 'fieldset')
    child(group, 'legend', label)
    const countLabel = child(group, 'label', 'Volume adjustments wanted')
    const input = child(countLabel, 'input')
    input.type = 'number'
    input.min = '0'
    input.placeholder = '—'
    input.inputMode = 'numeric'
    for (const flag of ['Intro too loud', 'Pumping', 'Lost dynamics']) {
      const field = child(group, 'label')
      child(field, 'input').type = 'checkbox'
      field.append(flag)
    }
  }
  updateVoteButtons()
  return true
}
function updateVoteButtons() {
  $('heard').textContent = heard.size === 2 ? 'Choose to save your vote.' :
    heard.size === 1 ? 'Play the other sample to vote.' : 'Play both samples to vote.'
  for (const button of $('voteButtons').children) button.disabled = heard.size !== 2
}
$('vote').onsubmit = event => {
  event.preventDefault()
  if (!event.submitter || heard.size !== 2) return
  const choice = event.submitter.value
  const pair = session.pairs[session.votes.length]
  const samples = pair.map((algorithm, i) => {
    const [count, intro, pumping, dynamics] = $('flags').children[i].querySelectorAll('input')
    return {
      algorithm: versions[algorithm].badge,
      volumeAdjustments: count.value === '' ? null : count.valueAsNumber,
      introTooLoud: intro.checked, pumping: pumping.checked, lostDynamics: dynamics.checked,
    }
  })
  if (!session.votes.length) {
    session.listener = $('alias').value.trim()
    session.setup = $('setup').value
    saved.push(session)
  }
  session.votes.push({
    time: new Date().toISOString(), samples,
    preferred: choice === 'tie' ? 'tie' : samples[Number(choice)].algorithm,
  })
  try {
    localStorage.setItem(storageKey, JSON.stringify(saved))
  } catch {
    persistent = false
  }
  renderView(0, false)
  $('deck').hidden ? $('round').scrollIntoView({block: 'center'}) : $('deck').scrollIntoView({block: 'nearest'})
}
$('again').onclick = () => {
  $('choices').replaceChildren()
  renderTrial(true)
  switchTrack(0, false)
}
function exportVotes() {
  const data = saved.map(({ pairs, ...round }) => round)
  const file = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
  const link = document.createElement('a')
  link.href = URL.createObjectURL(file)
  link.download = 'level-check-votes.json'
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 5000)
}
$('export').onclick = exportVotes
$('exportOverview').onclick = exportVotes

// Preview already-rendered openings. The normalization state resets between
// episodes, including the warm-up for Live. Never feed the joined audio back in.
let context, preview
function stopPreview() {
  if (!preview) return
  for (const node of preview.nodes) node.stop()
  preview.output.disconnect()
  preview = null
  $('transition').textContent = 'Hear transition'
  $('previewStatus').textContent = ''
}
async function opening(item, stem) {
  const host = item.segments.find(s => s.kind === 'host')
  const start = host?.start || 0
  const duration = Math.min(6, (host?.end ?? item.duration) - start)
  // lab.wav_from_raw writes a 44-byte PCM header. Fetch at most six seconds.
  const stride = item.channels * 2
  const first = 44 + Math.round(start * item.rate) * stride
  const frames = Math.round(duration * item.rate)
  const last = first + frames * stride - 1
  const response = await fetch(item.tracks[stem].audio, {headers:{Range:'bytes=' + first + '-' + last}})
  if (!response.ok) throw Error('Cannot read the preview.')
  const pcm = new DataView(await response.arrayBuffer(), response.status === 206 ? 0 : first)
  const buffer = context.createBuffer(item.channels, frames, item.rate)
  for (let c = 0; c < item.channels; c++) {
    const channel = buffer.getChannelData(c)
    for (let i = 0; i < frames; i++) channel[i] = pcm.getInt16(i*stride + c*2, true) / 32768
  }
  return buffer
}
$('destination').onchange = stopPreview
$('reverse').onchange = stopPreview
$('transition').onclick = async () => {
  if (preview) return stopPreview()
  player.pause()
  showError()
  const pair = [episode, episodes.find(item => item.id === $('destination').value)]
  if ($('reverse').checked) pair.reverse()
  const stem = stemFor(selected)
  try {
    context ??= new AudioContext()
    const session = preview = {nodes:[], output:context.createGain()}
    $('transition').textContent = 'Stop preview'
    $('previewStatus').textContent = pair.map(item => item.title).join(' → ')
    await context.resume()
    const buffers = await Promise.all(pair.map(item => opening(item,stem)))
    if (preview !== session) return
    session.output.gain.value = $('volume').value / 100
    session.output.connect(context.destination)
    let when = context.currentTime + 0.04
    for (const buffer of buffers) {
      const source = context.createBufferSource()
      source.buffer = buffer
      source.connect(session.output)
      source.start(when)
      session.nodes.push(source)
      when += buffer.duration + 0.15
    }
    session.nodes[1].onended = () => { if (preview === session) stopPreview() }
  } catch (err) {
    stopPreview()
    showError('Preview unavailable. ' + err.message)
  }
}

$('open').disabled = true
loadLibrary()
  .catch(error => showError(error.message))
  .finally(() => {
    $('busy').hidden = true
    $('open').disabled = false
    window.setupSuggestions?.()
  })
