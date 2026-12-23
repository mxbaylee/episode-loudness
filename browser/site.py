"""Build only the public examples. Never read the private studio library."""
from array import array
from pathlib import Path
import math
import json
import shutil
import subprocess
import tempfile

from fixtures import EPISODES, RATE, filter_pcm, ffmpeg, master, tune

SITE = Path('build/site')
HEAD = """<meta name="referrer" content="no-referrer">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; media-src 'self' blob:; connect-src 'self' blob: https://*.acast.com https://tracking.swap.fm https://traffic.omny.fm https://*.tritondigital.com; worker-src 'self'; base-uri 'none'; form-action 'none'">"""
INTRO = """<aside class="about">
      <strong>Podcast loudness lab</strong>
      <span>Compare automatic matching for
        <a href="https://github.com/AntennaPod/AntennaPod/issues/2187">AntennaPod #2187</a>.
        Independent experiment awaiting a project decision.</span>
      <a href="https://github.com/mxbaylee/episode-loudness">Source ↗</a>
      <p>Choose Open audio to compare the first minute of a podcast. Your two latest clips stay in this tab. No uploads.</p>
    </aside>
    <details id="suggested">
      <summary>Suggested episodes <span>Try a 7.1 LU jump between shows</span></summary>
      <p>Load PBS and Seattle Now, then choose <strong>Hear transition</strong>. Compare Original with A and B.
        These first-minute readings were measured on December 23, 2026. Ads and introductions can change.</p>
      <div id="suggestions"></div>
      <p>For Morningstar, open the MP3, save it, then choose the saved file.
        External audio links and Load opening contact the publisher’s delivery partners. No audio is uploaded.</p>
    </details>"""


def voice(part, name):
    result = subprocess.run(['espeak-ng', '--stdout', '-v', name, '-s', '155', part.text],
                            stdout=subprocess.PIPE, check=True)
    data, _ = ffmpeg(['-i', 'pipe:0'], data=result.stdout)
    tempo = len(data) / (4 * RATE * part.seconds)
    return filter_pcm(data, f'atempo={tempo},apad,atrim=end={part.seconds},'
                            f'afade=t=out:st={part.seconds-0.04}:d=0.04')[0]


def peak_example(tmp):
    """Repeat the quiet voice with sparse and frequent percussion."""
    stem = '04-peak-test'
    length = 12 * RATE
    take = array('h', (tmp/'01-river-quiet.pcm').read_bytes()[:2 * length])
    for i in range(RATE // 100):
        take[-1-i] = round(take[-1-i] * i / (RATE // 100))
    samples = take + array('h', (round(x * 10**0.2) for x in take))
    # Brief, windowed taps in the quieter passage and the louder repeat.
    tap = [math.sin(math.pi*i/192)**2 * math.cos(2*math.pi*1000*i/RATE)
           for i in range(192)]
    for pos in [5 * RATE, *range(length, 2 * length, RATE // 4)]:
        for i, value in enumerate(tap):
            samples[pos+i] = round(29500 * value + samples[pos+i] * (1-abs(value)))
    (tmp/(stem+'.pcm')).write_bytes(samples.tobytes())
    return dict(id=stem, fixture=stem+'.wav', title='One tap, then many',
                description='Start at low volume. The same voice repeats 4 dB louder at 0:12. Listen for the voice dipping between taps.',
                duration=24, rate=RATE, channels=1, voice='eSpeak NG · en-us',
                segments=[dict(start=0, end=12, kind='host', label='Single tap'),
                          dict(start=12, end=24, kind='host', label='Repeated taps')])


def examples(tmp):
    takes = {}
    manifest = []
    for index, (slug, title, description, parts) in enumerate(EPISODES[:3], 1):
        stem = f'{index:02d}-{slug}'
        name = 'en-us' if index < 3 else 'en-gb'
        segments = []
        with (tmp/(stem+'.pcm')).open('wb') as out:
            for part in parts:
                if part.text not in takes:
                    raw = voice(part, name) if part.voice else tune(part.seconds)
                    takes[part.text] = master(raw, 10 if part.voice else 5)
                audio, level = takes[part.text]
                pcm, _ = filter_pcm(audio, f'volume={part.lufs-level}dB', 's16le')
                start = out.tell() / (2*RATE)
                out.write(pcm)
                segments.append(dict(start=start, end=out.tell()/(2*RATE),
                                     kind=part.kind, label=part.label))
        manifest.append(dict(id=stem, fixture=stem+'.wav', title=title, description=description,
                             segments=segments, duration=segments[-1]['end'], channels=1,
                             rate=RATE, voice='eSpeak NG · '+name))
    manifest.append(peak_example(tmp))
    (tmp/'examples.json').write_text(json.dumps(manifest))


def assets():
    html = Path('web/index.html').read_text().replace('<!-- static-head -->', HEAD)
    html = html.replace('<!-- static-intro -->', INTRO).replace('./desktop.js', './local.js')
    html = html.replace('Analyze a local file up to 1 GiB and 3 hours',
                        'First minute of an MP3 or a short browser-compatible clip')
    html = html.replace('Up to 1 GiB and 3 hours. Analysis stays on this computer.',
                        'MP3 or clips up to five minutes and 32 MiB. All processing stays in this tab.')
    html = html.replace('Host is the median loudness of marked host passages.',
                        'Host covers the continuous speech section from the first host marker to the end.')
    html = html.replace('A dash means no reading was available.',
                        'A dash means no reading was available. Browser measurements use the same '
                        'Java meter as the renderer. The desktop lab adds an independent FFmpeg meter and loudness range.')
    html = html.replace('<!-- peak-mode -->', '<button id="peaks" aria-pressed="false">Peak test</button>')
    html = html.replace('<!-- peak-guide -->', '''<div id="peakGuide" hidden>
          <p>A sets one gain for the whole clip. A+3 and A+6 can raise it further and limit brief peaks.</p>
          <button id="tapExample">Try the tap example</button>
          <strong id="peakDelta"></strong>
        </div>''')
    (SITE/'index.html').write_text(html)
    for path in ['web/app.js', 'web/style.css', 'browser/worker.js', 'browser/local.js']:
        shutil.copy(path, SITE)
    shutil.copy('browser/suggestions.json', SITE)
    shutil.copytree('browser/licenses', SITE/'licenses', dirs_exist_ok=True)


if __name__ == '__main__':
    assets()
    with tempfile.TemporaryDirectory() as folder:
        examples(Path(folder))
        subprocess.run(['node', 'browser/examples.cjs', folder], check=True)
