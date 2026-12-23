"""Score generated episodes within each condition. Do not use imports as ground truth."""
from array import array
import csv
from pathlib import Path
from statistics import median
import tempfile
import wave

import lab
from metering import measure


def error(level):
    return round(abs(level + 16), 3)


def settling(points, start, end):
    """Seconds from host onset to the end of the first qualifying 3 s window."""
    if end - start < 8:
        return 'too short'
    streak = 0
    for t, short, _ in points:
        if t < start+3 or t > end:
            continue
        streak = streak+1 if short is not None and error(short) <= 2 else 0
        if streak >= 51:
            return round(t-5-start, 1)
    return 'unsettled'


def active_indices(path, host):
    # The same 300 active 10 ms frames of untreated mono speech for every version.
    frames = []
    with wave.open(str(path), 'rb') as wav:
        if wav.getnchannels() != 1 or wav.getsampwidth() != 2:
            raise ValueError('Demo scoring requires 16-bit mono')
        size = wav.getframerate() // 100
        wav.setpos(round(host['start']*wav.getframerate()))
        for _ in range(round((host['end']-host['start'])*100)):
            pos = wav.tell()
            samples = array('h', wav.readframes(size))
            if sum(x*x for x in samples) > size * 32768**2 * 10**(-5.5):
                frames.append(pos)
                if len(frames) == 300:
                    return frames
    raise ValueError('Less than three active seconds in first host passage')


def opening_and_steady(path, frames, segments):
    # Score only portions of 20–30 s that actually contain marked host speech.
    excerpts = []
    with tempfile.TemporaryDirectory() as folder:
        dest = Path(folder)/'parts.wav'
        with wave.open(str(path),'rb') as src, wave.open(str(dest),'wb') as out:
            rate = src.getframerate()
            out.setparams(src.getparams())
            for pos in frames:
                src.setpos(pos)
                out.writeframesraw(src.readframes(rate//100))
            excerpts.append(dict(start=0, end=3, kind='host'))
            for part in segments:
                a,b = max(part['start'],20), min(part['end'],30)
                if part['kind'] == 'host' and b-a >= 3:
                    start = out.tell()/rate
                    src.setpos(round(a*rate))
                    out.writeframesraw(src.readframes(round((b-a)*rate)))
                    excerpts.append(dict(start=start, end=out.tell()/rate, kind='host'))
        levels = measure(dest, excerpts)[0]['segments']
    return levels[0], median(map(error, levels[1:])) if len(levels)>1 else None


def write(path, rows):
    with path.open('w',newline='') as file:
        writer = csv.DictWriter(file, fieldnames=rows[0])
        writer.writeheader()
        for row in rows:
            writer.writerow({key:round(v,4) if isinstance(v,float) else v
                             for key,v in row.items()})


def score(cases):
    out = lab.STATE/'benchmark'
    out.mkdir(exist_ok=True,parents=True)
    details, hosts, transitions, changes, summary = [], [], [], [], []
    for case in cases:
        filename = case['fixture']
        print('Scoring', filename, flush=True)
        folder = lab.RESULTS/case['id']
        parts = case['segments']
        first = next(s for s in parts if s['kind']=='host')
        active = active_indices(folder/'original.wav',first)
        original = case['tracks']['original']['segments']
        for stem, track in case['tracks'].items():
            levels = track['segments']
            opening, steady = opening_and_steady(folder/(stem+'.wav'), active, parts)
            errors = []
            previous = None
            for i, s in enumerate(parts):
                if s['kind']=='silence':
                    continue
                if previous is not None:
                    baseline = original[i] - original[previous]
                    contrast = levels[i] - levels[previous]
                    changes.append(dict(track=stem, file=filename, start=s['start'],
                                        before=parts[previous]['label'], after=s['label'],
                                        source_lu=round(baseline,2), output_lu=round(contrast,2),
                                        change_lu=round(contrast-baseline,2)))
                previous = i
                if s['kind']=='host' and s['end']-s['start']>=3:
                    errors.append(error(levels[i]))
                    hosts.append(dict(track=stem, file=filename, label=s['label'],
                                      start=s['start'], end=s['end'], lufs=levels[i],
                                      error_lu=errors[-1],
                                      settle_s=settling(track['points'],s['start'],s['end'])))
            details.append(dict(track=stem, file=filename, id=case['id'], lufs=track['lufs'],
                                overall_error_lu=error(track['lufs']), host_error_lu=median(errors),
                                peak_dbtp=track['peak'], first_active_lufs=opening,
                                steady_error_lu=steady))

    for stem in lab.STEMS:
        rows = [d for d in details if d['track']==stem]
        spoken = [h for h in hosts if h['track']==stem]
        for left, right in zip(rows,rows[1:]):
            for a,b in ((left,right),(right,left)):
                delta = b['first_active_lufs']-a['first_active_lufs']
                transitions.append(dict(track=stem, source=a['file'], destination=b['file'],
                                        from_lufs=a['first_active_lufs'], to_lufs=b['first_active_lufs'],
                                        jump_lu=round(delta,2)))
        jumps = [r for r in transitions if r['track']==stem]
        worst = max(jumps,key=lambda r:abs(r['jump_lu']))
        summary.append(dict(
            track=stem, median_overall_error_lu=median(r['overall_error_lu'] for r in rows),
            median_host_error_lu=median(r['host_error_lu'] for r in rows),
            worst_host_lu=max(r['error_lu'] for r in spoken),
            max_peak_dbtp=max(r['peak_dbtp'] for r in rows),
            matched_jump_lu=abs(jumps[0]['jump_lu']), worst_jump_lu=abs(worst['jump_lu']),
            worst_pair=worst['source']+' / '+worst['destination'],
            max_contrast_change_lu=max(abs(r['change_lu']) for r in changes if r['track']==stem),
            steady_error_lu=median(r['steady_error_lu'] for r in rows if r['steady_error_lu'] is not None),
            unsettled=sum(h['settle_s']=='unsettled' for h in spoken),
            eligible=sum(h['settle_s']!='too short' for h in spoken)))
    for name, rows in [('summary',summary), ('episodes',details), ('hosts',hosts),
                       ('transitions',transitions), ('contrasts',changes)]:
        write(out/(name+'.csv'),rows)
    print((out/'summary.csv').read_text())
    print('Details in',out)
