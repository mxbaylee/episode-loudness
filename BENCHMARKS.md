# Real podcast and Android measurements

_Scope: @bee_

_Last updated: 2026-12-23_

**Keep A as the baseline for further tests.** The typical-passage estimator B improved host loudness in the [synthetic trials](README.md#desktop-measurements). On real recordings the two methods often applied exactly the same gain, even with different estimates. Neither solved every opening jump. This is an independent experiment for [AntennaPod #2187](https://github.com/AntennaPod/AntennaPod/issues/2187). It does not measure an AntennaPod build.

## What prevented a better match?

Both scan algorithms reserve 2 dB of true-peak headroom. On **28 of 35** two-minute recordings that rule forced A and B to use the same gain. The rule can also turn a quiet recording down if one peak is already near full scale. For example, the first BBC excerpt was −16.3 LUFS with a +0.2 dBTP reconstructed peak. The scan reduced the level to −18.6 LUFS. Across The Long View, median loudness moved only from −21.1 to −20.7 LUFS.

The next useful experiment is to keep the estimator fixed and vary how isolated peaks constrain a scan. Compare the current constant correction with a version that lets the linked limiter catch occasional peaks. Retain the independent −1 dBTP guard. Measure how often the limiter acts, how far it turns the signal down and whether it changes deliberate contrasts. This alternative remains untested.

## Two-minute openings

Each error column is the median absolute difference from −16 LUFS in the indicated window, in LU. The gap columns compare the integrated first three seconds of two different shows. Smaller gaps mean more consistent openings. Compare A, B and C within each condition. The scan condition sees all 120 seconds and Live sees the audio in order. Neither score identifies a speaker.

| Condition | Method | 0–120 s error | 20–30 s error | 60–120 s error | Median opening gap | Worst gap | Highest peak, dBTP |
|---|---|---:|---:|---:|---:|---:|---:|
| Control | Original | 0.9 | 2.6 | 1.8 | 4.3 | 13.9 | +0.2 |
| Scan | A · Integrated | 2.0 | 2.2 | 2.2 | 3.6 | 13.9 | −2.0 |
| Scan | B · Typical | 2.0 | 2.2 | 2.2 | 3.8 | 14.5 | −2.0 |
| Scan | C · Compressed | 2.4 | 2.5 | 2.5 | 3.4 | 13.0 | −2.0 |
| Live | A · Integrated | 0.4 | 0.3 | 0.7 | 3.9 | 12.8 | −1.5 |
| Live | B · Typical | 0.4 | 0.4 | 0.7 | 3.9 | 12.8 | −1.4 |
| Live | C · Compressed | 0.4 | 0.2 | 0.6 | 3.6 | 11.9 | −1.5 |

- **Scan.** A reduced the median cross-show gap by 0.7 LU, but left 17 excerpts more than 2 LU quiet, up from 10 untreated. B increased the worst gap by 0.6 LU versus A.
- **Live.** A and B tied on median second-minute error. Relative to A, B improved that score by at least 1 LU on five clips and worsened it by at least 1 LU on two. Averages hide individual differences.
- **C.** Compression reduced some opening gaps but changes intended dynamics. Keep it as a diagnostic.
- **Checks.** All 210 normalized excerpts passed the independent peak check. The 525 unordered cross-show pairs reuse the same openings, including repeated intros. These are descriptive differences. They do not measure end-to-start autoplay, preferences or how often someone would adjust the volume.

### Sample and method

The set uses five consecutive episodes per feed, skipping the 15 episodes from the browser demo search. Dates below are publication dates in 2026. The December 23 RSS snapshot supplied the audio links. Ads and regional inserts can change on later requests.

| Feed | Dates | Median original LUFS | Shared peak cap |
|---|---|---:|---:|
| [PBS News Hour](https://www.pbs.org/newshour/feeds/rss/podcasts/show) · full episodes | Dec 11–17 | −22.4 | 5/5 |
| [The Long View](https://feeds.simplecast.com/5SEwkJYi) | Oct 13–Nov 10 | −21.1 | 5/5 |
| [Seattle Now](https://www.kuow.org/podcasts/seattlenow) | Dec 17–19 | −16.4 | 3/5 |
| [6 Minute English](https://podcasts.files.bbci.co.uk/p02pc9tn.rss) | Nov 19–Dec 17 | −16.4 | 5/5 |
| [Planet Money](https://feeds.npr.org/510289/podcast.xml) | Dec 9–23 | −16.9 | 5/5 |
| [Up First](https://feeds.npr.org/510318/podcast.xml) | Dec 19–23 | −17.0 | 5/5 |
| [Security Now](https://feeds.twit.tv/sn.xml) | Nov 24–Dec 22 | −15.6 | 0/5 |

All 35 decoded excerpts were distinct, with 27 stereo and eight mono at 44.1 kHz. Each version started from identical 16-bit PCM, with mono measured as dual mono. FFmpeg independently measured the resulting WAVs. Opening comparisons use elapsed time and include music, silence and ads. The synthetic benchmark separately measures annotated host passages and active speech. Its 1 LU host improvement rule cannot be evaluated with unlabeled passages.

[Run the comparison on local files](README.md#podcast-benchmark) or [try the browser demo](https://mxbaylee.github.io/episode-loudness/#suggested). Browser imports cover up to 60 seconds and use the engine’s own meter. No podcast audio is included here.

## Complete downloads

I also analyzed three complete episodes from the same sample. In each case, the decoded first 120 seconds matched the original excerpt byte for byte. The table shows integrated loudness in LUFS across the whole recording, with a target of −16 LUFS.

| Episode | Duration | Original | Scan A | Scan B | Scan C | Live A | Live B | Live C |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [6 Minute English](https://www.bbc.co.uk/programmes/p0pr6jv8) | 6m 51s | −17.6 | −19.8 | −19.8 | −20.5 | −17.1 | −15.9 | −16.8 |
| [Seattle Now](https://omny.fm/shows/seattle-now/friday-evening-headlines-71bed159-2b23-46a1-8554-1ac8525ed2e2) | 9m 53s | −15.0 | −16.0 | −15.7 | −16.8 | −15.5 | −15.0 | −15.7 |
| [Up First](https://www.npr.org/2026/12/23/nx-s1-6089894/trump-eisenkot-meeting-trumps-red-cross-hq-sale-holiday-travel-disruptions) | 13m 06s | −17.0 | −18.6 | −18.6 | −19.3 | −16.2 | −15.9 | −16.2 |

For 6 Minute English and Up First, the peak cap gave A and B the same correction as the two-minute scan. Both episodes ended up quieter than their originals. On Seattle Now, scanning the whole episode reduced gain by an additional 0.53 dB for A and 0.76 dB for B. All 18 processed downloads passed the independent peak check. Three short episodes leave the behavior on long interviews open.

## Standalone Android cost

Two [GitHub Actions attempts](https://github.com/mxbaylee/episode-loudness/actions/runs/51407798129) ran on fresh Android 15 (API 35) x86-64 emulators with two virtual cores. The Java processor ran on ART in a fresh process per workload and channel layout. Every process completed one warm-up and three measured passes of 30 seconds of deterministic synthetic PCM. That produced 108 measured trials across both runs, with matching output checksums across repetitions.

A and B used comparable CPU. A's simpler estimator remains a reasonable baseline. C needed more CPU and heap in every workload. On stereo cached playback, C took roughly 2.5 times the CPU of the shared A/B path. Small timing differences between A and B should be treated cautiously. The meter maintains the same histograms in both, and the emulator was subject to scheduling noise.

Each row summarizes six trials. CPU time is median thread CPU seconds per minute of audio. The interval is the observed minimum to maximum for stereo. Wall time is the median of per-trial 95th percentiles on 100 ms stereo blocks. Heap is the approximate median Java heap increase during processor setup, including common buffers.

| Workload | Mono CPU | Stereo CPU | Stereo CPU interval | Stereo p95, ms | Stereo heap, KiB |
|---|---:|---:|---:|---:|---:|
| Copy control | 0.001 | 0.001 | 0.001–0.002 | <0.01 | 128 |
| Scan A | 0.067 | 0.108 | 0.099–0.114 | 1.95 | 128 |
| Scan B | 0.064 | 0.106 | 0.100–0.109 | 1.29 | 144 |
| Scan C | 0.155 | 0.198 | 0.194–0.217 | 1.52 | 276 |
| Fixed A/B | 0.045 | 0.069 | 0.065–0.077 | 0.23 | 148 |
| Fixed C | 0.145 | 0.170 | 0.152–0.189 | 0.60 | 296 |
| Live A | 0.103 | 0.168 | 0.152–0.182 | 2.26 | 180 |
| Live B | 0.103 | 0.152 | 0.151–0.157 | 1.50 | 196 |
| Live C | 0.205 | 0.256 | 0.250–0.267 | 1.92 | 312 |

The highest individual wall time was 94.5 ms during mono background analysis and 27.1 ms for mono live C. Peak resident process memory reached about 120.5 MiB including ART, the benchmark and its signal buffers. Heap snapshots are coarse and include allocator effects. These figures do not establish a memory budget for an app.

[Reproduction instructions](README.md#android-processor-benchmark) cover the controlled input, timing boundaries and device runner. The next device checks need an integrated player, lower-end and recent phones, cold starts, actual playback buffer sizes, a 30-minute underrun test, contention, battery and route changes. No physical phone or player was measured.
