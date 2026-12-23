"""Independent FFmpeg measurements of rendered PCM, including marked passages."""
import csv
import math
import re
import statistics
import subprocess

SUMMARY = re.compile(r"\[ebur128@(\w+) @ [^\]]+\] Summary:\s*(.*?)(?=\n\[|\Z)", re.S)
TICK = re.compile(r"\[ebur128@full @ [^\]]+\]\s+t:\s*([.\d]+).*?\sS:\s*((?:-?\d+(?:\.\d+)?|-?inf|-?nan))")
COLUMNS = ['time', 'estimate', 'desired', 'gain', 'compression', 'limiter', 'limiter_min']


def number(value, floor=-float("inf")):
    n = float(value)
    return n if math.isfinite(n) and n > floor else None


def measure(wav, segments):
    """Run the reference meter in one pass, splitting only for labeled regions."""
    graphs = []
    for i, s in enumerate(segments):
        graphs.append(f"[p{i}]atrim=start={s['start']:.7f}:end={s['end']:.7f},"
                      f"ebur128@s{i}=dualmono=1:framelog=verbose,anullsink")
    split = ''.join(f'[p{i}]' for i in range(len(segments)))
    chain = f'[0:a]asplit={2+len(segments)}[main][check]{split};'
    chain += '[main]ebur128@full=dualmono=1:framelog=info[out]'
    # Expose the first and last samples to the interpolator without moving the timeline.
    graphs.append('[check]adelay=64S:all=1,apad=pad_len=64,'
                  'ebur128@check=peak=true:framelog=verbose,anullsink')
    result = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-nostdin', '-loglevel', 'info',
                             '-i', str(wav), '-filter_complex', ';'.join([chain]+graphs),
                             '-map', '[out]', '-f', 'null', '-'], stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE, text=True, errors="replace")
    log = result.stderr
    summaries = dict(SUMMARY.findall(log))
    if result.returncode or 'full' not in summaries:
        raise ValueError('FFmpeg could not meter this rendering. ' + log[-240:])

    def read(label, field, floor=-float("inf")):
        match = re.search(r'^\s*'+field+r':\s*((?:-?\d+(?:\.\d+)?|-?inf|-?nan))', summaries[label], re.M)
        if not match:
            raise ValueError(f'No {field} measurement for {label}')
        return number(match[1], floor)

    levels = [read(f's{i}', 'I', -70) for i in range(len(segments))]
    host = [v for s, v in zip(segments, levels)
            if s['kind'] == 'host' and s['end'] - s['start'] >= 3 and v is not None]
    ticks = {round(float(t)*10): number(v, -70) for t, v in TICK.findall(log)}
    return dict(lufs=read('full','I',-70), peak=read('check','Peak'), lra=read('full','LRA'),
                host=statistics.median(host) if host else None, segments=levels), ticks


def build_track(folder, stem, episode):
    """Keep full resolution CSV and a bounded series for the web player."""
    wav = folder / (stem+'.wav')
    trace = folder / (stem+'.csv')
    duration = episode['duration']
    metrics, ticks = measure(wav, episode['segments'])
    # FFmpeg rounds to tenths. Reject the ambiguous -1.0 bin as well.
    if stem != 'original' and metrics['peak'] is not None and metrics['peak'] >= -1:
        raise ValueError(f"{stem} output failed peak check ({metrics['peak']} dBTP).")
    base = f"/media/{episode['id']}/{stem}"
    count = math.ceil(duration*10 - 1e-8)
    stride = max(1, math.ceil(count/2000))
    points = []
    temporary = trace.with_suffix('.part')
    with temporary.open('w', newline='') as out:
        write = csv.writer(out).writerow
        write(COLUMNS + ['short_lufs','net_db'])
        with trace.open(newline='') if stem != 'original' else open('/dev/null') as inp:
            rows = csv.reader(inp)
            if stem != 'original' and next(rows, None) != COLUMNS:
                raise ValueError('Unexpected gain trace columns')
            for i in range(1,count+1):
                end = min(duration, i/10)
                row = ([round(end,6), '', '', 0, 0, 0, 0] if stem == 'original'
                       else next(rows, None))
                if not row or len(row) != len(COLUMNS) or abs(float(row[0])-end) > .001:
                    raise ValueError(f'{stem} timing mismatch at {end:g}s')
                net = round(sum(float(x) for x in row[3:6]), 4)
                if not math.isfinite(net):
                    raise ValueError('Non-finite gain')
                short = ticks.get(i) if end >= 3 else None
                write(row + [short, net])
                if i == 1 or i % stride == 0 or i == count:
                    points.append([round(end,5), short, net])
            if next(rows, None):
                raise ValueError(f'{stem} trace longer than decoded audio')
    temporary.replace(trace)
    return dict(metrics, audio=base+'.wav', csv=base+'.csv', points=points)
