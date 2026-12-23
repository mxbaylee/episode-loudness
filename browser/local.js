'use strict'

// This file is loaded only in the static build. Files go from Web Audio to a
// dedicated worker. The studio receives temporary blob URLs for its player.
window.localClip = async function(file) {
  const mp3 = /\.mp3$/i.test(file.name) || file.type === 'audio/mpeg'
  if (!mp3) {
    if (file.size > 32*1024**2) throw Error('Use an MP3 or a clip under 32 MiB.')
    const probe = new Audio()
    const url = URL.createObjectURL(file)
    try {
      await new Promise((resolve, reject) => {
        probe.onloadedmetadata = resolve
        probe.onerror = () => reject(Error('This browser could not read the audio format. Try WAV or MP3.'))
        probe.preload = 'metadata'
        probe.src = url
      })
      if (!(probe.duration <= 300)) throw Error('For files over five minutes, use MP3 or trim the clip first.')
    } finally {
      probe.removeAttribute('src')
      probe.load()
      URL.revokeObjectURL(url)
    }
  }
  // MP3 frames can be decoded from the beginning without reading an hour-long file.
  // 3 MiB covers a minute even at 320 kb/s plus typical embedded artwork.
  const bytes = await (mp3 ? file.slice(0,3*1024**2) : file).arrayBuffer()
  const rate = 48000
  const decoder = new OfflineAudioContext(2,1,rate)
  const buffer = await decoder.decodeAudioData(bytes).catch(() => {
    throw Error('Could not decode the opening in this browser. Try a short WAV or MP3.')
  })
  const channels = buffer.numberOfChannels
  if (channels > 2 || buffer.duration < 1) throw Error('Choose mono or stereo audio at least one second long.')
  const frames = Math.min(buffer.length,60*rate)
  const samples = new Int16Array(frames*channels)
  for (let c=0;c<channels;c++) {
    const input = buffer.getChannelData(c)
    for (let i=0;i<frames;i++) {
      samples[i*channels+c] = Math.max(-32768,Math.min(32767,Math.round(input[i]*32768)))
    }
  }
  const id = 'clip-'+crypto.randomUUID()
  const worker = new Worker('./worker.js')
  let tracks
  try {
    tracks = await new Promise((resolve,reject) => {
      worker.onmessage = ({data}) => data.error ? reject(Error(data.error)) : resolve(data.tracks)
      worker.onerror = () => reject(Error('The local renderer could not start. Reload this tab and try again.'))
      worker.postMessage({rate,channels,pcm:samples.buffer,hostStart:-1},[samples.buffer])
    })
  } finally {
    worker.terminate()
  }
  for (const track of Object.values(tracks)) {
    track.audio = URL.createObjectURL(new Blob([track.audio],{type:'audio/wav'}))
    track.csv = URL.createObjectURL(new Blob([track.csv],{type:'text/csv'}))
  }
  return {id, rate, channels, duration:frames/rate, tracks, segments:[], local:true,
          title:file.name.replace(/\.[^.]+$/,'') || 'Recording', voice:'Local clip',
          description:'First '+(frames/rate).toFixed(1)+' seconds · Full scan covers this excerpt only. Reload to clear imports.'}
}

window.processFile = async function(file, source) {
  $('busy').querySelector('span').textContent = 'Rendering up to 60 seconds in this tab…'
  const clip = await window.localClip(file)
  if (source) {
    clip.title = source.show
    clip.voice = source.date
    clip.description = source.label + ' · Opening excerpt only. Dynamic ads may affect levels.'
    clip.source = source.page
  }
  const keep = episodes.filter(item => !source || item.source !== source.page)
  const imports = keep.filter(item => item.local)
  if (imports.length >= 2) keep.splice(keep.indexOf(imports[0]),1)
  const removed = episodes.filter(item => !keep.includes(item))
  selectLibrary([...keep,clip],clip.id)
  for (const b of document.querySelectorAll('#suggestions button[data-page]')) {
    b.textContent = episodes.some(e => e.source === b.dataset.page) ? 'Play loaded clip' : 'Load opening'
  }
  for (const item of removed) {
    for (const t of Object.values(item.tracks)) {
      URL.revokeObjectURL(t.audio)
      URL.revokeObjectURL(t.csv)
    }
  }
}

async function loadOpening(item) {
  const loaded = episodes.find(ep => ep.source === item.page)
  if (loaded) {
    changeEpisode(loaded)
    $('suggested').open = false
    $('studio').scrollIntoView({block:'start'})
    play()
    return
  }
  $('busy').querySelector('span').textContent = 'Requesting the opening from '+item.show+'…'
  let bytes
  try {
    const response = await fetch(item.audio, {
      credentials:'omit', referrerPolicy:'no-referrer', headers:{Range:'bytes=0-2097151'},
      signal:AbortSignal.timeout(25000)
    })
    if (response.status !== 206) {
      await response.body?.cancel()
      throw Error('The publisher did not offer a partial download.')
    }
    bytes = await response.arrayBuffer()
  } catch {
    throw Error('Could not stream this opening. Follow the episode link to save the MP3, then choose Open audio.')
  }
  await window.processFile(new File([bytes],item.show+'.mp3',{type:'audio/mpeg'}),item)
  if (episodes.filter(ep => ep.local).length === 2) {
    $('suggested').open = false
    $('studio').scrollIntoView({block:'start'})
  }
}

const openSuggestions = location.hash === '#suggested'
window.setupSuggestions = async function() {
  try {
    const list = await (await fetch('./suggestions.json')).json()
    for (const item of list) {
      const row = child($('suggestions'),'article')
      const info = child(row,'div')
      child(info,'strong',item.show)
      const link = child(info,'a',item.label+' ↗')
      link.href = item.page
      link.target = '_blank'
      link.rel = 'noopener noreferrer'
      child(info,'small',item.date)
      child(row,'span',number(item.level)+' LUFS')
      if (item.manual) {
        const mp3 = child(row,'a','Open MP3 ↗')
        mp3.href = item.audio
        mp3.target = '_blank'
        mp3.rel = 'noopener noreferrer'
        mp3.className = 'mp3'
        child(row,'button','Choose saved file').onclick = () => $('file').click()
        continue
      }
      const button = child(row,'button','Load opening')
      button.dataset.page = item.page
      button.onclick = () => importAudio(() => loadOpening(item))
    }
    if (openSuggestions) $('suggested').open = true
  } catch {
    $('suggested').hidden = true
  }
}
