'use strict'
const fs = require('node:fs')
const path = require('node:path')
const render = require('./worker.js')
const engine = require('../build/site/engine.js')
global.self = global
const site = 'build/site'
const tmp = process.argv[2]
const episodes = JSON.parse(fs.readFileSync(path.join(tmp,'examples.json')))
for (const ep of episodes) {
  const input = fs.readFileSync(path.join(tmp,ep.id+'.pcm'))
  const pcm = input.buffer.slice(input.byteOffset,input.byteOffset+input.length)
  ep.tracks = render({pcm, rate:ep.rate, channels:1, hostStart:ep.segments.find(s=>s.kind==='host').start},engine.main)
  if (ep.id === '04-peak-test') {
    const [a,b,c] = ['scan-a','scan-plus3','scan-plus6'].map(name=>ep.tracks[name].lufs)
    if (!(a+1 < b && b+1 < c)) throw Error('Peak demonstration needs three distinct levels.')
  }
  fs.mkdirSync(path.join(site,ep.id),{recursive:true})
  for (const [name,t] of Object.entries(ep.tracks)) {
    if (t.host == null || t.lufs == null) throw Error('Missing speech measurement.')
    const base = './'+ep.id+'/'+name
    fs.writeFileSync(path.join(site,base+'.wav'),t.audio)
    fs.writeFileSync(path.join(site,base+'.csv'),t.csv)
    t.audio = base+'.wav'
    t.csv = base+'.csv'
  }
}
for (const [i,target] of [-24,-12].entries()) {
  if (Math.abs(episodes[i].tracks.original.lufs-target) > 0.4) throw Error('Demo calibration failed.')
}
fs.writeFileSync(path.join(site,'report.json'),JSON.stringify({episodes}))
