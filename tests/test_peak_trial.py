from array import array
import math
from pathlib import Path
import tempfile
import unittest
import wave

import lab
import peak_trial as trial
from metering import measure


class PeakTrial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        trial.compile_trial()

    def test_reference_matches_scan_a_and_stereo_recovery(self):
        for rate, channels in [(44100, 1), (48000, 2)]:
            with self.subTest(rate=rate), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                src = folder/'original.pcm'
                frames = 3 * rate + 17
                pattern = array('h', (round(2100 * math.cos(2 * math.pi * 500 * i / rate))
                                      for i in range(rate // 10)))
                data = array('h', [0]) * (frames * channels)
                for channel in range(channels):
                    data[channel::channels] = (pattern * 31)[:frames]
                data[channels * rate] = 32440
                src.write_bytes(data.tobytes())
                lab.render(src, rate, channels, folder)
                stats = trial.render(src, rate, channels)
                self.assertEqual((folder/'cap.pcm').read_bytes(), (folder/'scan-a.pcm').read_bytes())
                cap = stats['cap']
                self.assertEqual(cap['tenth'], 0)
                for policy, extra in [('plus3', 3), ('plus6', 6)]:
                    row = stats[policy]
                    self.assertAlmostEqual(row['gain'] - cap['gain'], extra, places=5)
                    self.assertAlmostEqual(row['max_reduction'], extra - 0.5, places=4)
                for policy, row in stats.items():
                    self.assertEqual(row['frames'], frames)
                    self.assertLessEqual(row['longest_one'], row['one'])
                    self.assertLessEqual(row['one'], row['tenth'])
                    pcm = folder/(policy+'.pcm')
                    lab.wav_from_raw(pcm, rate, channels, frames)
                    metrics, _ = measure(pcm.with_suffix('.wav'), [])
                    self.assertLess(metrics['peak'], -1)
                self.assertGreater(stats['target']['one'], 0)
                self.assertLess(stats['target']['tenth'], rate//2)
                if channels == 2:
                    with wave.open(str(folder/'target.wav'), 'rb') as f:
                        out = array('h', f.readframes(frames))
                    scale = 10**(stats['target']['gain']/20)
                    self.assertLess(out[2*rate+1], 2100*scale*0.7)
                    self.assertAlmostEqual(out[4*rate+1], 2100*scale, delta=1)

    def test_silent_tail_and_no_gain_needed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'input.pcm'
            path.write_bytes(bytes(74))
            for policy, row in trial.render(path, 44100, 1).items():
                self.assertEqual(row['frames'], 37)
                self.assertEqual(row['gain'], 0)
                self.assertEqual(row['tenth'], 0)
                self.assertEqual((path.parent/(policy+'.pcm')).read_bytes(), bytes(74))

    def test_summary_preserves_pairs_and_excludes_silence(self):
        def case(show, first):
            tracks = {name: dict(lufs=-16, peak=-2, segments=[first, None, -14])
                      for name in ['original', *trial.POLICIES]}
            return dict(rate=48000, show=show, title='test', tracks=tracks, seconds=120,
                        pcmHash=show+str(first))
        a, b, c = case('a', -16), case('b', -12), case('b', -14)
        with self.assertRaisesRegex(ValueError, 'distinct'):
            trial.summarize([a, a])
        summary, _ = trial.summarize([a, b, c])
        self.assertEqual(summary[1]['pairs'], 2)
        self.assertEqual(summary[1]['median_gap'], 3)
        d = case('c', -20)
        d['tracks']['plus3']['segments'][0] = -17
        changes = trial.leave_one_out([a, b, c, d])
        self.assertEqual(len(changes), 9)
        self.assertEqual([r['gap_improvement'] for r in changes if r['policy'] == 'plus3'], [3, 3, 0])
        b['tracks']['original']['segments'][0] = None
        with self.assertRaisesRegex(ValueError, 'Missing first three seconds'):
            trial.summarize([b])
        a['labels'] = [dict(kind=k, start=i*4, end=i*4+4)
                       for i, k in enumerate(['host', 'silence', 'host'])]
        a['tracks']['target']['segments'] = [-15, None, -14]
        row = trial.summarize([a])[0][-1]
        self.assertEqual(row['max_contrast_change'], 1)
        self.assertEqual(row['median_host_error'], 1.5)
