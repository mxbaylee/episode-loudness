import csv
import json
import math
import re
import tempfile
import unittest
import wave
from array import array
from pathlib import Path

import lab
from metering import measure


def tone(length, intro=1, rate=48000):
    period = array("h", [round(32767 * math.sin(2 * math.pi * 1000 * n / rate))
                         for n in range(rate // 100)])
    loud = array("h", (round(x / 4) for x in period))
    quiet = array("h", (round(x / 16) for x in period))
    return loud * (100 * intro) + quiet * (100 * (length - intro))


def rms(pcm):
    return math.sqrt(sum(x*x for x in pcm) / len(pcm))


def gain(original, output, start, end, rate=48000):
    i = slice(round(start*rate), round(end*rate))
    return 20 * math.log10(rms(output[i]) / rms(original[i]))


class Engine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        lab.compile_engine()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def render(self, signal, rate=48000, channels=1):
        path = self.root / "input.pcm"
        for old in self.root.glob("??*-?.*"):
            old.unlink()
        path.write_bytes(signal.tobytes())
        self.log = lab.render(path, rate, channels, self.root)
        for name in lab.VARIANTS:
            self.assertEqual((self.root / (name+'.pcm')).stat().st_size, len(signal)*2)
        return lambda name: array("h", (self.root/(name+'.pcm')).read_bytes())

    def test_scan_discriminates_three_algorithms(self):
        source = tone(120, 10)
        read = self.render(source)
        for name, expected in [('scan-a',4.6),('scan-b',8.1)]:
            out = read(name)
            for a,b in [(5,9),(20,30)]:
                self.assertAlmostEqual(gain(source, out, a, b), expected, delta=.3)
        out = read('scan-c')
        contrast = 20*math.log10(rms(out[5*48000:9*48000])/rms(out[20*48000:30*48000]))
        self.assertAlmostEqual(contrast,10.57,delta=.2)

    def test_prefix_is_causal_and_continues_to_update(self):
        source = tone(21)
        read = self.render(source)
        with (self.root/'live-a.csv').open() as a_log, (self.root/'live-b.csv').open() as b_log:
            a_rows = list(csv.DictReader(a_log))
            b_rows = list(csv.DictReader(b_log))
        for i in (29,39):
            self.assertEqual(a_rows[i]['desired'],b_rows[i]['desired'])
        self.assertAlmostEqual(float(a_rows[49]['desired']),2.4,delta=.3)
        self.assertAlmostEqual(float(b_rows[49]['desired']),8.1,delta=.3)
        self.assertAlmostEqual(float(a_rows[199]['desired']),5.9,delta=.3)
        a = read('live-a')
        b = read('live-b')
        self.assertEqual(a[:48000],source[:48000])
        self.assertEqual(a[:int(4.99*48000)],b[:int(4.99*48000)])
        self.assertAlmostEqual(gain(source,a,4.99,5),.8,delta=.3)
        self.assertAlmostEqual(gain(source,a,19.99,20),5.9,delta=.3)
        self.assertAlmostEqual(gain(source,b,19.99,20),8.1,delta=.3)

    def test_silence_short_tail_and_pause(self):
        for frames in [1, 233, 88001]:
            signal = array('h',[0])*frames
            read = self.render(signal)
            for name in lab.VARIANTS:
                self.assertEqual(read(name),signal)
        src = tone(2,0)+array('h',[0])*240000+tone(3,0)
        read = self.render(src)
        for name in lab.VARIANTS:
            out=read(name)
            self.assertEqual(out[96000:336000],src[96000:336000])
            self.assertAlmostEqual(gain(src,out,1.99,2),gain(src,out,7,7.01),delta=.05)

    def test_mono_matches_dual_mono_44100(self):
        signal = tone(6, 2,44100)
        read = self.render(signal,44100)
        ref={n:read(n) for n in lab.VARIANTS}
        both = array("h",[0])*(2*len(signal))
        both[::2]=both[1::2]=signal
        read=self.render(both,44100,2)
        for name in lab.VARIANTS:
            out=read(name)
            self.assertEqual(out[::2],out[1::2])
            self.assertEqual(out[::2],ref[name])

    @unittest.skipUnless((lab.STATE/'fixtures'/'01-river-quiet.wav').exists(), 'run --demo first')
    def test_demo_speech_channel_layouts(self):
        with wave.open(str(lab.STATE/'fixtures'/'01-river-quiet.wav'),'rb') as file:
            left = array('h', file.readframes(6*48000))
            right = array('h', file.readframes(6*48000))
        for rate in (44100,48000):
            # Interpret the same samples at each rate for exact channel comparisons.
            read = self.render(left,rate)
            mono = {name:read(name) for name in lab.VARIANTS}
            stereo = array('h',[0])*(2*len(left))
            stereo[::2] = stereo[1::2] = left
            read = self.render(stereo,rate,2)
            for name in mono:
                self.assertEqual(read(name)[::2],mono[name])
            stereo[1::2] = right
            self.render(stereo,rate,2)
            path = self.root/'stereo.wav'
            with wave.open(str(path),'wb') as out:
                out.setparams((2,2,rate,0,'NONE','not compressed'))
                out.writeframes(stereo.tobytes())
            reference, _ = measure(path,[])
            estimate, peak = re.search(r'scan-a estimate=(\S+) peak=(\S+)',self.log).groups()
            self.assertAlmostEqual(float(estimate),reference['lufs'],delta=.3)
            self.assertAlmostEqual(float(peak),reference['peak'],delta=.3)

    def test_stereo_link_and_recovery(self):
        rate=48000
        base=tone(16,0)
        signal=array('h',[0])*(len(base)*2)
        signal[::2]=signal[1::2]=base
        start=rate*13
        for i in range(start-24,start+24):
            signal[2*i]=round(base[i]*15.8)
        read=self.render(signal,rate,2)
        for name in lab.VARIANTS:
            out=read(name)
            self.assertLessEqual(max(map(abs,out)),29205)
            right=out[1::2]
            if name.startswith("live"):
                self.assertLess(rms(right[start-24:start+24]),rms(right[start-2400:start-2352])*.7)
                self.assertAlmostEqual(gain(base,right,13.5,13.55),gain(base,right,12,12.05),delta=.2)

    def test_pipeline_meter_and_output(self):
        wav=self.root / 'sample.wav'
        with wave.open(str(wav),'wb') as f:
            f.setparams((1,2,48000,0,'NONE','not compressed'))
            f.writeframes(tone(8,0).tobytes())
        ep=lab.analyze(wav,self.root/'results',{'segments':[dict(start=1,end=7,kind='host',label='Speech')]})
        self.assertEqual(len(ep['tracks']),7)
        original=ep['tracks']['original']
        self.assertAlmostEqual(original['lufs'],-24.1,delta=.15)
        self.assertAlmostEqual(original['host'],-24.1,delta=.15)
        self.assertAlmostEqual(ep['tracks']['scan-a']['lufs'],-16,delta=.2)
        for t in ep['tracks'].values():
            self.assertLessEqual(t['peak'],-1)
            self.assertEqual(len(t['points']),80)
        self.assertEqual(json.loads((self.root/'results'/ep['id']/'episode.json').read_text()), ep)
        self.assertEqual(lab.analyze(wav,self.root/'results',{'segments':ep['segments']})['id'],ep['id'])

    def test_long_pause_has_no_short_term_reading(self):
        wav = self.root/'pause.wav'
        with wave.open(str(wav),'wb') as out:
            out.setparams((1,2,48000,0,'NONE','not compressed'))
            out.writeframes((tone(4)+array('h',[0])*240000+tone(4)).tobytes())
        _, points = measure(wav,[])
        self.assertIsNone(points[85])
        self.assertIsNotNone(points[126])

    def test_reference_peak_and_meter(self):
        for rate in (44100,48000):
            for pattern in ([19500,19500,-19500,-19500],[1,-1], [20,-20]):
                signal = array('h',pattern)*(2*rate//len(pattern))
                signal[0] = signal[-1] = 0
                self.render(signal,rate)
                wav = self.root/'reference.wav'
                with wave.open(str(wav),'wb') as out:
                    out.setparams((1,2,rate,0,'NONE','not compressed'))
                    out.writeframes(signal.tobytes())
                reference, _ = measure(wav,[])
                estimate, peak = re.search(r'scan-a estimate=(\S*) peak=(\S+)',self.log).groups()
                self.assertAlmostEqual(float(peak),reference['peak'],delta=.3)
                if reference['lufs'] is None:
                    self.assertEqual(estimate,'')
                else:
                    self.assertAlmostEqual(float(estimate),reference['lufs'],delta=.3)
                if pattern[0]==19500:
                    self.assertGreater(float(peak),20*math.log10(19500/32768)+2)

    def test_bad_input(self):
        wav=self.root / 'not-audio.wav'
        wav.write_bytes(b'bad file')
        with self.assertRaises(ValueError):
            lab.analyze(wav,self.root/'results')
        self.assertFalse(list((self.root/'results').glob('*/episode.json')))


if __name__ == '__main__':
    unittest.main()
