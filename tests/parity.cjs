'use strict'
// Compare actual samples through both I/O adapters, including a partial final tick.
const assert = require('node:assert/strict')
const {execFileSync} = require('node:child_process')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const render = require('../browser/worker.js')
const engine = require('../build/site/engine.js')
global.self = global
for (const [rate,channels] of [[48000,1],[44100,2]]) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(),'parity-'))
  try {
    const pcm = new Int16Array((rate*12+317)*channels)
    for (let i=0; i<pcm.length/channels; i++) {
      const amp = i<rate ? 8192 : i>=6*rate && i<7*rate ? 0 : 2048
      pcm[i*channels] = Math.round(amp*Math.sin(2*Math.PI*1000*i/rate))
      if (channels===2) pcm[i*2+1] = Math.round(amp/3*Math.sin(2*Math.PI*370*i/rate))
    }
    pcm[pcm.length-1] = 32767
    const file = path.join(dir,'input.pcm')
    fs.writeFileSync(file,Buffer.from(pcm.buffer))
    execFileSync('java',['-cp','build/classes/java/main','Render',file,String(rate),String(channels),dir])
    execFileSync('javac',['-cp','build/classes/java/main','-d',dir,'experiments/PeakTrial.java'])
    execFileSync('java',['-cp',dir+path.delimiter+'build/classes/java/main','PeakTrial',file,String(rate),String(channels)])
    const result = render({pcm:pcm.buffer,rate,channels,hostStart:-1},engine.main)
    assert.deepEqual(Buffer.from(result.original.audio.subarray(44)),Buffer.from(pcm.buffer))
    assert(result['scan-a'].lufs < result['scan-plus6'].lufs)
    for (const name of ['scan-a','scan-plus3','scan-plus6','scan-b','scan-c','live-a','live-b','live-c']) {
      const actual = new Int16Array(result[name].audio.buffer,44)
      const data = fs.readFileSync(path.join(dir,name.replace('scan-plus','plus')+'.pcm'))
      const expected = new Int16Array(data.buffer,data.byteOffset,data.byteLength/2)
      assert.equal(expected.length,pcm.length)
      assert.equal(actual.length,pcm.length)
      let max = 0
      for (let i=0;i<pcm.length;i++) max=Math.max(max,Math.abs(actual[i]-expected[i]))
      assert(max<=1,name+' differs by '+max+' PCM counts')
      console.log(rate,channels,name,'maximum sample difference',max)
    }
  } finally {
    fs.rmSync(dir,{recursive:true,force:true})
  }
}
