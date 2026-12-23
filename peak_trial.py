"""Compare scan A with different allowances for transient peaks, offline."""
from array import array
import argparse
import csv
import json
import os
from itertools import combinations
from pathlib import Path
from statistics import median
import tempfile
import wave

import lab
from metering import measure
from podcast_benchmark import WINDOWS

POLICIES = ('cap', 'plus3', 'plus6', 'target')


def compile_trial():
    lab.compile_engine()
    lab.run([lab.java('javac'), '--release', '21', '-cp', str(lab.BUILD),
             '-d', str(lab.BUILD), str(lab.BASE/'experiments'/'PeakTrial.java')])


def render(raw, rate, channels):
    report = lab.run([lab.java('java'), '-Xmx256m', '-cp', str(lab.BUILD),
                      'PeakTrial', str(raw), str(rate), str(channels)])
    stats = {}
    for row in csv.DictReader(report.splitlines()):
        name = row.pop('policy')
        stats[name] = {k: float(v) if k in ('gain', 'max_reduction') else int(v)
                       for k, v in row.items()}
    if tuple(stats) != POLICIES:
        raise ValueError('Incomplete peak trial')
    return stats


def evaluate(source, entire=False, segments=None):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        raw = folder/'original.pcm'
        rate, channels, frames = lab.decode(source, raw)
        if segments is None:
            if frames < 120 * rate:
                raise ValueError('Podcast comparisons need at least 120 seconds')
            segments = [dict(start=a, end=b, kind='excerpt') for a, b in WINDOWS]
            if not entire:
                frames = 120 * rate
                with raw.open('r+b') as f:
                    f.truncate(frames * channels * 2)
        result = dict(show=source.parent.name, title=source.stem, rate=rate,
                      channels=channels, seconds=frames/rate, pcmHash=lab.fingerprint([raw]))
        stats = render(raw, rate, channels)
        tracks = {}
        for name in ('original', *POLICIES):
            path = folder/(name+'.pcm')
            lab.wav_from_raw(path, rate, channels, frames)
            metrics, ticks = measure(path.with_suffix('.wav'), segments)
            if metrics['lufs'] is None or metrics['peak'] is None:
                raise ValueError('Missing level or peak for '+name)
            if name != 'original':
                if metrics['peak'] >= -1:
                    raise ValueError(f"{name} reached {metrics['peak']} dBTP")
                if stats[name]['frames'] != frames:
                    raise ValueError('Limiter frame count mismatch')
                metrics.update(stats[name])
                # Compare corresponding non-overlapping three-second windows.
                residuals = [level - baseline[t] - metrics['gain']
                             for t, level in ticks.items() if t >= 30 and t % 30 == 0
                             and level is not None and baseline.get(t) is not None
                             and baseline[t] > -45]
                metrics['max_window_shift'] = max(map(abs, residuals), default=None)
            else:
                baseline = ticks
            tracks[name] = metrics
        return dict(result, tracks=tracks)


def summarize(cases):
    if not cases or len({c['pcmHash'] for c in cases}) != len(cases):
        raise ValueError('Provide distinct recordings')
    labeled = 'labels' in cases[0]
    details, summary = [], []
    for policy in ('original', *POLICIES):
        rows = []
        for c in cases:
            t = c['tracks'][policy]
            levels = t['segments']
            row = dict(policy=policy, show=c['show'], title=c['title'], seconds=c['seconds'],
                       pcmHash=c['pcmHash'], lufs=t['lufs'], peak=t['peak'], gain=t.get('gain', 0),
                       error=abs(t['lufs']+16), tenth_pct=100*t.get('tenth', 0)/t.get('frames', 1),
                       one_pct=100*t.get('one', 0)/t.get('frames', 1),
                       longest_one_ms=1000*t.get('longest_one', 0)/c['rate'],
                       max_reduction=t.get('max_reduction', 0),
                       max_window_shift=t.get('max_window_shift', 0))
            if labeled:
                ref = c['tracks']['original']['segments']
                shifts, errors = [], []
                for s, before, after in zip(c['labels'], ref, levels, strict=True):
                    if s['kind'] == 'silence':
                        continue
                    if before is None or after is None:
                        raise ValueError(f"Missing labeled passage in {c['title']} / {policy}")
                    shifts.append(after - before)
                    if s['kind'] == 'host' and s['end']-s['start'] >= 3:
                        errors.append(abs(after + 16))
                row.update(host_error=median(errors),
                           contrast_change=max((abs(a-b) for a,b in zip(shifts,shifts[1:])), default=0))
            else:
                if levels[0] is None or levels[2] is None:
                    raise ValueError(f"Missing first three seconds or second minute in {c['title']} / {policy}")
                row.update(opening=levels[0], second_minute_error=abs(levels[2]+16))
            rows.append(row)
        details.extend(rows)
        result = dict(policy=policy, count=len(rows), median_error=median(r['error'] for r in rows),
                      quiet=sum(r['lufs'] < -18 for r in rows),
                      high_peak=max(r['peak'] for r in rows),
                      limited=sum(r['tenth_pct'] > 0 for r in rows),
                      median_tenth_pct=median(r['tenth_pct'] for r in rows),
                      median_one_pct=median(r['one_pct'] for r in rows),
                      worst_one_pct=max(r['one_pct'] for r in rows),
                      longest_one_ms=max(r['longest_one_ms'] for r in rows),
                      max_reduction=max(r['max_reduction'] for r in rows),
                      max_window_shift=max((r['max_window_shift'] for r in rows
                                            if r['max_window_shift'] is not None), default=None))
        if labeled:
            result.update(median_host_error=median(r['host_error'] for r in rows),
                          max_contrast_change=max(r['contrast_change'] for r in rows))
        else:
            gaps = [abs(a['opening']-b['opening']) for a,b in combinations(rows, 2)
                    if a['show'] != b['show']]
            result.update(second_minute_error=median(r['second_minute_error'] for r in rows),
                          pairs=len(gaps), median_gap=median(gaps) if gaps else None,
                          worst_gap=max(gaps, default=None))
        summary.append(result)
    return summary, details


def leave_one_out(cases):
    """Compute paired changes when each show is omitted in turn."""
    shows = sorted({case['show'] for case in cases})
    if len(shows) < 3:
        return []
    results = []
    for show in shows:
        summary, _ = summarize([c for c in cases if c['show'] != show])
        cap = next(row for row in summary if row['policy'] == 'cap')
        for row in summary:
            if row['policy'] in ('original', 'cap'):
                continue
            results.append(dict(omitted=show, policy=row['policy'],
                                gap_improvement=cap['median_gap'] - row['median_gap'],
                                overall_improvement=cap['median_error'] - row['median_error'],
                                minute_improvement=cap['second_minute_error'] - row['second_minute_error']))
    return results


def save(cases, directory):
    from benchmark import write
    summary, details = summarize(cases)
    directory.mkdir(parents=True, exist_ok=True)
    write(directory/'recordings.csv', details)
    write(directory/'summary.csv', summary)
    if 'labels' not in cases[0]:
        sensitivity = leave_one_out(cases)
        if sensitivity:
            write(directory/'omit_one_show.csv', sensitivity)
    print((directory/'summary.csv').read_text())


def fixtures(folder):
    manifest = json.loads((folder/'manifest.json').read_text())
    for item in manifest:
        labels = item['segments']
        result = evaluate(folder/item['file'], segments=labels)
        yield dict(result, labels=labels)


def stress(folder):
    """Repeat a take 4 dB louder with either a single click or four per second."""
    with wave.open(str(folder/'01-river-quiet.wav'), 'rb') as f:
        rate = f.getframerate()
        if f.getnchannels() != 1 or f.getsampwidth() != 2 or f.getnframes() < 16*rate:
            raise ValueError('Expected the mono desktop river fixture')
        take = array('h', f.readframes(16 * rate))
    loud = array('h', (round(x * 10**0.2) for x in take))
    labels = [dict(kind='host', start=a, end=a+16) for a in (0,16)]
    with tempfile.TemporaryDirectory() as tmp:
        for name, positions in [('single', [8 * rate]), ('repeated', range(0, len(loud), rate//4))]:
            audio = take + loud
            for pos in positions:
                audio[len(take)+pos] = 32440
            source = Path(tmp)/(name+'.wav')
            with wave.open(str(source), 'wb') as f:
                f.setparams((1, 2, rate, 0, 'NONE', ''))
                f.writeframes(audio.tobytes())
            result = evaluate(source, segments=labels)
            yield dict(result, labels=labels, show='stress')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('files', type=Path, nargs='*', help='Parent folder names group episodes by show')
    parser.add_argument('--entire', action='store_true')
    parser.add_argument('--fixtures', type=Path, help='Directory of generated desktop fixtures')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if (args.fixtures and (args.files or args.entire)) or not (args.fixtures or args.files):
        parser.error('Choose either --fixtures or local audio files')
    os.umask(0o077)
    compile_trial()
    if args.fixtures:
        results = list(fixtures(args.fixtures))
        name = 'fixtures'
        save(list(stress(args.fixtures)), (args.output or lab.STATE/'peaks'/name)/'stress')
    else:
        results = [evaluate(f, args.entire) for f in args.files]
        name = 'complete' if args.entire else 'openings'
    save(results, args.output or lab.STATE/'peaks'/name)
