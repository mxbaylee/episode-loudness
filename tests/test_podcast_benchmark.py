import copy
import tempfile
import unittest
from pathlib import Path

import lab
import podcast_benchmark as study


def case(show, opening):
    tracks = {}
    for stem in lab.STEMS:
        tracks[stem] = dict(lufs=-17, peak=-2, segments=[opening, -18, -14])
        if stem.startswith("scan-"):
            tracks[stem].update(gain=1.0, estimate=-21.0)
    return dict(show=show, title="test", seconds=120, rate=48000, channels=2,
                pcmHash=f"{show}-{opening}", tracks=tracks)


class PodcastBenchmark(unittest.TestCase):
    def test_cross_show_pairs_and_absolute_error(self):
        cases = [case('one', -10), case('two', -22), case('two', -14)]
        results, details = study.summarize(cases)
        self.assertEqual(len(details), 21)
        for row in results:
            self.assertEqual(row['pairs'], 2)
            self.assertEqual(row['median_jump'], 8)
            self.assertEqual(row['worst_jump'], 12)
            self.assertEqual(row['opening_error'], 6)
            self.assertEqual(row['second_minute_error'], 2)

    def test_duplicate_missing_and_peak_guard(self):
        a = case('one', -20)
        b = copy.deepcopy(a)
        b['show'] = 'two'
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            study.summarize([a, b])
        b = case('two', -22)
        b['tracks']['live-c']['peak'] = -1
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, 'peak'):
                study.save([a, b], Path(tmp))
        b['tracks']['original']['segments'][0] = None
        with self.assertRaisesRegex(ValueError, 'Missing'):
            study.summarize([a, b])

    def test_only_a_shared_headroom_limit_counts(self):
        item = case('one', -10)
        self.assertTrue(study.agreement(item))
        item['tracks']['scan-b']['estimate'] = -17
        self.assertFalse(study.agreement(item))
        item['tracks']['scan-b'].update(estimate=-39, gain=12)
        self.assertFalse(study.capped(item['tracks']['scan-b']))
