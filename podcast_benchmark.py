"""Compare fixed windows from local recordings, grouped by show. No network I/O."""
import argparse
import csv
import hashlib
from itertools import combinations
import os
from pathlib import Path
from statistics import median
import tempfile

import lab
from metering import measure

WINDOWS = [(0, 3), (20, 30), (60, 120)]
COLUMNS = ['opening', 'early', 'second_minute']


def evaluate(file, entire=False):
    """Measure the same decoded samples in seven runs. Keep only numerical output."""
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        raw = folder/'original.pcm'
        rate, channels, frames = lab.decode(file, raw)
        if frames < 120*rate:
            raise ValueError(f'{file.name} has less than two minutes of audio')
        if not entire:
            frames = 120*rate
            with raw.open('r+b') as f:
                f.truncate(frames*channels*2)
        checksum = lab.fingerprint([raw])
        with raw.open('rb') as f:
            prefix = hashlib.sha256(f.read(120*rate*channels*2)).hexdigest() if entire else checksum
        lab.render(raw, rate, channels, folder)
        tracks = {}
        for name in lab.STEMS:
            raw = folder/(name+'.pcm')
            lab.wav_from_raw(raw, rate, channels, frames)
            metrics, _ = measure(raw.with_suffix('.wav'), [
                dict(start=a, end=b, kind='excerpt') for a,b in WINDOWS])
            if name.startswith('scan-'):
                with (folder/(name+'.csv')).open() as trace:
                    row = next(csv.DictReader(trace))
                metrics.update(estimate=float(row['estimate']), gain=float(row['gain']))
            tracks[name] = metrics
        return dict(show=file.parent.name, title=file.stem, seconds=frames/rate,
                    rate=rate, channels=channels, pcmHash=checksum, openingHash=prefix, tracks=tracks)


def capped(track):
    return track['gain'] < min(12, -16-track['estimate']) - 1e-6


def agreement(case):
    a, b = (case['tracks'][stem] for stem in ('scan-a','scan-b'))
    return capped(a) and capped(b) and abs(a['gain']-b['gain']) < 1e-6


def summarize(cases):
    if len({c['pcmHash'] for c in cases}) != len(cases):
        raise ValueError('The set contains duplicate decoded audio.')
    summary, details = [], []
    for name in lab.STEMS:
        rows = []
        for case in cases:
            t = case['tracks'][name]
            if t['peak'] is None or t['lufs'] is None or any(x is None for x in t['segments']):
                raise ValueError('Missing reading for '+case['title']+' / '+name)
            row = {k:case[k] for k in ('show','title','seconds','rate','channels','pcmHash')}
            row['openingHash'] = case.get('openingHash',case['pcmHash'])
            row.update(track=name, overall=t['lufs'], peak=t['peak'], **dict(zip(COLUMNS,t['segments'])))
            row.update(gain_db=t.get('gain'), peak_capped=capped(t) if 'gain' in t else None)
            rows.append(row)
            details.append(row)
        jumps = [abs(a['opening']-b['opening']) for a,b in combinations(rows,2)
                 if a['show'] != b['show']]
        if not jumps:
            raise ValueError('Supply at least two different shows.')
        result = dict(track=name, count=len(rows))
        for key in ['overall', *COLUMNS]:
            result[key+'_error'] = median(abs(row[key]+16) for row in rows)
        result.update(pairs=len(jumps), median_jump=median(jumps), worst_jump=max(jumps),
                      highest_peak=max(r['peak'] for r in rows),
                      ceiling_flags=sum(r['peak'] >= -1 for r in rows) if name != 'original' else None,
                      capped=sum(r['peak_capped'] for r in rows) if name.startswith('scan-') else None)
        summary.append(result)
    return summary, details


def save(cases, output):
    summary, details = summarize(cases)
    output.mkdir(parents=True,exist_ok=True)
    for name, rows in [('summary',summary), ('recordings',details)]:
        with (output/(name+'.csv')).open('w',newline='') as f:
            writer = csv.DictWriter(f, fieldnames=rows[0])
            writer.writeheader()
            for row in rows:
                writer.writerow({k:round(v,6) if isinstance(v,float) else v for k,v in row.items()})
    print((output/'summary.csv').read_text())
    print(sum(map(agreement,cases)), 'shared peak caps out of',len(cases))
    if any(r['ceiling_flags'] for r in summary):
        raise ValueError('At least one adjusted peak reached the -1.0 dBTP guard. Inspect recordings.csv.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('files', type=Path, nargs='+', help='Parent folder names identify shows')
    parser.add_argument('--entire', action='store_true', help='Process entire files instead of two minutes')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    lab.compile_engine()
    results = []
    for file in args.files:
        print(file.name, flush=True)
        results.append(evaluate(file, args.entire))
    name = 'complete' if args.entire else 'openings'
    save(results, args.output or lab.STATE/'podcasts'/name)
