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

window.processFile = async function(file) {
  $('busy').querySelector('span').textContent = 'Rendering up to 60 seconds in this tab…'
  const clip = await window.localClip(file)
  const keep = episodes.filter(item => item.id !== clip.id)
  const imports = keep.filter(item => item.local)
  if (imports.length >= 2) keep.splice(keep.indexOf(imports[0]),1)
  const removed = episodes.filter(item => !keep.includes(item))
  selectLibrary([...keep,clip],clip.id)
  for (const item of removed) {
    for (const t of Object.values(item.tracks)) {
      URL.revokeObjectURL(t.audio)
      URL.revokeObjectURL(t.csv)
    }
  }
}
