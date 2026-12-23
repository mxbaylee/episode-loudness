"""Offline renderer. Only publish complete, independently metered episodes."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import wave

from metering import build_track

BASE = Path(__file__).resolve().parent
STATE = BASE / 'state'
RESULTS = STATE / 'episodes'
BUILD = BASE / 'build'
VARIANTS = [mode+'-'+algo for mode in ('scan','live') for algo in 'abc']
STEMS = ['original'] + VARIANTS
MAX_DURATION = 3 * 3600
MAX_UPLOAD = 1024**3
SOURCES = sorted((BASE/'src').glob('*.java'))
# Only a passed local descriptor can be read. No playlist or remote protocols.
SOURCE = ['-protocol_whitelist', 'fd', '-format_whitelist',
          'wav,mp3,flac,mov,mp4,m4a,3gp,3g2,mj2,aac,ogg,matroska,webm,aiff,caf,au',
          '-fd','0','-i','fd:']


def run(cmd, **kwargs):
    result = subprocess.run(cmd, text=True, errors='replace', stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, **kwargs)
    if result.returncode:
        raise ValueError(f"{Path(cmd[0]).name} failed. {result.stderr[-450:].strip()}")
    return result.stdout


def fingerprint(paths):
    h=hashlib.sha256()
    for path in paths:
        with path.open('rb') as f:
            for chunk in iter(lambda:f.read(1024*1024), b''):
                h.update(chunk)
    return h.hexdigest()


def java(tool):
    home = os.environ.get('JAVA_HOME')
    return str(Path(home)/'bin'/tool) if home else tool


def compile_engine():
    BUILD.mkdir(exist_ok=True)
    stamp = BUILD/'version'
    version = fingerprint(SOURCES)
    if not (stamp.exists() and stamp.read_text()==version and (BUILD/'Render.class').exists()):
        run([java('javac'), '--release', '21', '-d', str(BUILD), *map(str,SOURCES)])
        stamp.write_text(version)


def render(path, rate, channels, folder):
    return run([java('java'), '-Xmx256m','-cp',str(BUILD),'Render',str(path),
                str(rate),str(channels),str(folder)])


def decode(source, pcm):
    with source.open('rb') as f:
        info = json.loads(run(['ffprobe','-v','error','-select_streams','a:0',
                               '-show_entries','stream=sample_rate,channels,duration','-of','json',
                               *SOURCE],stdin=f,timeout=30))
    if not info.get('streams'):
        raise ValueError('Choose a local file with an audio track.')
    stream = info['streams'][0]
    channels = int(stream['channels'])
    if channels not in (1,2):
        raise ValueError('Choose mono or stereo audio.')
    rate = 44100 if stream.get('sample_rate') == '44100' else 48000
    # Leave room for a working copy plus the six renders and WAV conversion.
    budget = (shutil.disk_usage(pcm.parent).free - 1024**3)//9
    cap = min(MAX_DURATION, budget//(2*rate*channels))
    if cap < 1:
        raise ValueError('Insufficient free space. Leave at least 1 GiB free.')
    if float(stream.get('duration',0)) > cap+1:
        raise ValueError(f'Audio exceeds the available render budget of {cap} seconds.')
    with source.open('rb') as f:
        run(['ffmpeg','-nostdin','-v','error','-xerror',*SOURCE,'-map','0:a:0',
             '-t',str(cap+1),'-ar',str(rate),'-f','s16le','-c:a','pcm_s16le',str(pcm)],
            stdin=f, timeout=1200)
    samples = pcm.stat().st_size//(2*channels)
    if samples < rate:
        raise ValueError('Please select at least one second of audio.')
    if samples > cap*rate:
        raise ValueError('Audio exceeds available space or the three-hour limit.')
    return rate,channels,samples


def wav_from_raw(raw, rate, channels, frames):
    if raw.stat().st_size != frames*channels*2:
        raise ValueError(f'{raw.stem} frame count differs from source')
    with wave.open(str(raw.with_suffix('.wav')), 'wb') as out, raw.open('rb') as inp:
        out.setparams((channels,2,rate,frames,'NONE','not compressed'))
        for chunk in iter(lambda: inp.read(1024*1024),b''):
            out.writeframesraw(chunk)
    raw.unlink()


def analyze(source, destination=RESULTS, meta=None):
    source=Path(source)
    if not source.is_file():
        raise ValueError('Select a local audio file.')
    destination.mkdir(parents=True,exist_ok=True)
    meta=meta or {}
    code=fingerprint([*SOURCES,BASE/'metering.py',BASE/'lab.py'])
    checksum=fingerprint([source])
    title=meta.get('title',source.stem)
    uid=hashlib.sha256((checksum+code+title+json.dumps(meta.get('segments',[]),
                         sort_keys=True)).encode()).hexdigest()[:20]
    target=destination/uid
    if (target/'episode.json').is_file():
        return json.loads((target/'episode.json').read_text())
    with tempfile.TemporaryDirectory(prefix='.work-',dir=destination) as workspace:
        folder=Path(workspace)
        pcm=folder/'original.pcm'
        rate,channels,frames=decode(source,pcm)
        episode=dict(id=uid,title=title,voice=meta.get('voice',''),
                     description=meta.get('description','Local recording'),
                     duration=frames/rate,rate=rate,channels=channels,
                     segments=meta.get('segments',[]),tracks={},sourceHash=checksum,
                     engine=code,fixture=meta.get('file',''))
        t0=time.monotonic()
        render(pcm,rate,channels,folder)
        episode['renderSeconds']=round(time.monotonic()-t0,3)
        for stem in STEMS:
            wav_from_raw(folder/(stem+'.pcm'),rate,channels,frames)
            episode['tracks'][stem]=build_track(folder,stem,episode)
        (folder/'episode.json').write_text(json.dumps(episode,allow_nan=False,ensure_ascii=False))
        folder.rename(target)
    return episode


def library(root=RESULTS):
    entries=[json.loads(p.read_text()) for p in sorted(root.glob('[0-9a-f]*/episode.json'),
                                                       key=lambda p:-p.stat().st_mtime)]
    # Retain older renders on disk, but show only the latest demo for each slot.
    demos = {}
    for ep in entries:
        if ep['fixture']:
            demos.setdefault(ep['fixture'],ep)
    return [demos[k] for k in sorted(demos)] + [ep for ep in entries if not ep['fixture']]


def demos(limit=12):
    from fixtures import generate
    folder=STATE/'fixtures'
    manifest=folder/'manifest.json'
    if not manifest.exists() or len(json.loads(manifest.read_text())) < limit:
        generate(folder,limit)
    results=[]
    for item in json.loads(manifest.read_text())[:limit]:
        print('Rendering',item['file'],flush=True)
        results.append(analyze(folder/item['file'],meta=item))
    return results
