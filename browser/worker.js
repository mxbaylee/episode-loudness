'use strict'

// The build uses this same adapter to prepare the built-in recordings.
function render(job, run) {
  const {rate, channels, pcm} = job
  const tracks = {}
  const header = 'time,estimate,desired,gain,compression,limiter,limiter_min,short_lufs,net_db\n'
  const rounded = v => Number.isFinite(v) ? Math.round(v*10000)/10000 : null
  self.job = job
  self.interval = (name, block, used, time, estimate, desired, gain, compression, limiter, minimum, level) => {
    const track = tracks[name] ??= {
      audio: new Uint8Array(pcm.byteLength + 44), offset:44, csv:header, points:[], lra:null
    }
    if (name.startsWith("scan-")) track.scanGain = rounded(gain)
    track.audio.set(block.subarray(0,used), track.offset)
    track.offset += used
    const short = level > -70 ? rounded(level) : null
    const net = rounded(gain+compression+limiter)
    track.points.push([rounded(time),short,net])
    track.csv += [time,estimate,desired,gain,compression,limiter,minimum].map(rounded)
      .concat(short,net).join(',')+'\n'
  }
  self.finish = (name, lufs, peak, host) => {
    const track = tracks[name]
    if (track.offset !== track.audio.length) throw Error('The output length changed.')
    if (name !== 'original' && !(peak < -1)) throw Error('Peak check failed. Try a different clip.')
    delete track.offset
    Object.assign(track,{lufs:rounded(lufs),peak:rounded(peak),host:rounded(host)})
    const view = new DataView(track.audio.buffer)
    const tag = (i, s) => Array.from(s, (c,j) => view.setUint8(i+j,c.charCodeAt(0)))
    tag(0,'RIFF')
    view.setUint32(4,pcm.byteLength+36,true)
    tag(8,'WAVEfmt ')
    view.setUint32(16,16,true)
    view.setUint16(20,1,true)
    view.setUint16(22,channels,true)
    view.setUint32(24,rate,true)
    view.setUint32(28,rate*channels*2,true)
    view.setUint16(32,channels*2,true)
    view.setUint16(34,16,true)
    tag(36,'data')
    view.setUint32(40,pcm.byteLength,true)
  }
  run([])
  if (Object.keys(tracks).length !== 9 || !tracks['scan-plus3'] || !tracks['scan-plus6']) throw Error('Incomplete rendering.')
  return tracks
}

if (typeof module !== 'undefined') {
  module.exports = render
} else {
  importScripts('./engine.js')
  self.onmessage = ({data}) => {
    try {
      const tracks = render(data, self.main)
      self.postMessage({tracks},Object.values(tracks).map(t => t.audio.buffer))
    } catch (err) {
      self.postMessage({error:err.message || 'Could not render this clip.'})
    }
  }
}
