# Level Check

_Scope: @bee_

_Last updated: 2026-12-23_

[**Try Level Check in your browser →**](https://mxbaylee.github.io/episode-loudness/)

Can a podcast player make switching shows less jarring without flattening the story? Compare three automatic loudness adjustments with the same untreated audio. Start with **Hear transition**, then switch between **Original**, **A** and **B** at the same listening volume.

This independent experiment relates to [AntennaPod #2187](https://github.com/AntennaPod/AntennaPod/issues/2187). The issue still carries **Needs: Decision** as of December 23, 2026. We recognize that AntennaPod asks contributors to wait for approval before starting feature work. This repository contains an isolated listening experiment. It makes no changes to the app and implies no upstream endorsement.

## Listen to the peak test

[Open **One tap, then many**](https://mxbaylee.github.io/episode-loudness/?mode=peaks#04-peak-test.wav) at low volume. Press play, then switch between **A**, **A+3** and **A+6**. At 0:12 the voice repeats 4 dB louder with frequent taps. Does the voice dip between taps? Choose **Net gain** to see when the limiter acts.

Each version scans the same clip. A+3 and A+6 allow up to 3 or 6 dB more gain than A when loud peaks would otherwise hold the entire clip down. They share A’s −16 LUFS target and limiter. The labels describe maximum allowances. Some clips sound identical.

Choose **Peak test** on your own recording or a suggested episode. **Hear transition** applies the selected version to both clips. **Blind test** compares the three peak settings in random pairs and saves votes separately from Full scan and Live. The tap example uses synthetic speech and short percussion, a listening illustration of the [desktop measurements](BENCHMARKS.md#peak-protection-experiment).

## Suggested episodes

[Open the suggestions](https://mxbaylee.github.io/episode-loudness/#suggested) and load PBS and Seattle Now to try a 7.1 LU change. Select **Original** and **Hear transition**. Reverse the order and try A or B at the same volume. The preview plays six seconds from each opening. The measurements below cover the full first minute.

| Podcast | Episode | Opening LUFS |
|---|---|---:|
| PBS News Hour | [December 18 full episode](https://www.pbs.org/newshour/show/december-18-2026-pbs-news-hour-full-episode) | −25.1 |
| Morningstar · The Long View | [Ben Henry-Moreland on year-end tax moves](https://the-long-view.simplecast.com/episodes/ben-henry-moreland-the-best-tax-moves-depend-on-the-year-youre-having-0_lKEz4w) | −22.6 |
| KUOW · Seattle Now | [Remembering KL Shannon](https://omny.fm/shows/seattle-now/in-loving-memory-of-organizing-giant-kl-shannon) | −18.0 |

I sampled three full PBS News Hour openings and six openings from each of the other two shows on December 23, 2026. FFmpeg measured integrated loudness over 60 seconds with mono counted twice. These are examples of a cross-show difference. Dynamic ads, regional edits and episode introductions can change the readings. They do not establish the level of an entire show or a person's voice.

For PBS and Seattle Now, **Load opening** asks the publisher's delivery network directly for up to 2 MiB. Morningstar's feed host did not consistently allow cross-origin playback from Pages. Use **Open MP3**, save the episode, then choose the saved file. The request can reach ad or analytics providers. The recordings are never hosted here. If a link expires or your browser blocks a request, follow the publisher link and use Open audio with your own copy.

## Try your own shows

Choose **Open audio** twice. Select two podcasts, then press **Hear transition**. The browser processes up to the first minute of each in a worker. Only the two latest imports stay in memory. Use MP3 for long episodes. Other browser-supported mono or stereo clips must fit within five minutes and 32 MiB. MP3 decoding reads up to 3 MiB from the start, so unusually large cover art or an unsupported decoder may require trimming first.

- Audio, file names and votes stay on your device. Reload to clear imported audio. Votes, optional aliases and random clip IDs persist in browser storage and can be exported as JSON. GitHub Pages serves the static app and synthetic examples.
- **Full scan** sees the whole available clip. **Live** starts from scratch with each recording and can use only the audio heard so far. It simulates a stream. Both conditions target −16 LUFS. Compare methods within each condition.
- The proposal leaves listening volume to the operating system. Automatic gain applies only to podcast samples. The demo player slider is for auditioning. It cannot control other apps.
- A completed scan can correct the first word, whereas a progressive estimate has to learn from the opening. A hybrid could use a scan for available downloads and progressive estimates otherwise. Progressive-only remains a simpler option if storage, battery or maintenance cost outweighs the opening benefit.
- The hosted examples use eSpeak NG on original text and a generated music bed. Browser audio is decoded to 48 kHz PCM and processed by the same Java sources compiled with [TeaVM](https://teavm.org/). Browser measurements use that engine. The desktop lab below adds an independent meter, longer trials and full episodes.

## Build the static demo

Use JDK 21, Gradle 8.14.3, Node.js 20+, Python 3.10+, FFmpeg and eSpeak NG. The [Pages workflow](.github/workflows/pages.yml) builds in a fresh checkout. Only the contents of the freshly generated build/site directory belong on the static host. Keep the local state directory private.

```sh
gradle clean engine
node tests/parity.cjs
python3 -m browser.site
python3 -m http.server 8000 --directory build/site --bind 127.0.0.1
```

The parity test compares every output sample of all eight adjusted versions against the JVM, including both peak allowances from the standalone benchmark, on a mono 48 kHz and stereo 44.1 kHz signal. Its tolerance is one 16-bit PCM count. See the [TeaVM license](browser/licenses/TeaVM-LICENSE.txt) and [notices](browser/licenses/TeaVM-NOTICE.txt) for the browser runtime.

## Desktop listening lab

Double-click **Level Check.command** in Finder or run `./level-check --demo --open`. Keep the terminal running. The studio opens at [127.0.0.1:8765](http://127.0.0.1:8765/). Ctrl+C stops the local server.

1. Start at a comfortable low volume. In [A piano on the river](http://127.0.0.1:8765/#01-river-quiet.wav), choose **Original** and **Hear transition**. The same speaker returns 12 dB louder. Repeat with **A** and **B**. Try **Reverse**. The preview plays up to six seconds of each first marked host passage, or each file opening for imports.
2. Try [The night ferry](http://127.0.0.1:8765/#03-night-ferry.wav). Switch versions while listening. Jump between the theme and the host at 12 seconds. Does the more audible voice justify the louder music?
3. Choose **Full scan** for the downloaded case or **Live** for the streamed case. Live renders the episode in order, then lets you seek through that result. It simulates the audio available during uninterrupted playback. It does not simulate network delays or a fresh controller after seeking.
4. Use **Open audio** for your own podcast. The original is the decoded PCM reference. Download the selected WAV and CSV from **Compare versions**. For private recordings, the host field stays blank because the tool has no host labels.
5. For a listening session, go straight to **Blind test** before studying measurements. Select an alias and setup. Listen to both samples before voting, enter wanted adjustments (zero if none), flag artifacts and rate all three pairs. Every algorithm appears on each side once. The next round reverses sides and shuffles the pairs. Votes and aliases stay in this browser profile at this origin. Export all rounds as JSON. Use separate profiles for independent listeners or finish each round before switching listeners.

## Podcast benchmark

Read the [real-podcast and Android results](BENCHMARKS.md). To evaluate different shows, put each show's local MP3s in a separate folder. Provide at least two shows and use recordings longer than two minutes. Folder names identify the shows. Run one of these commands for first-two-minute excerpts or complete files.

```sh
python3 podcast_benchmark.py /path/to/shows/*/*.mp3
python3 podcast_benchmark.py --entire /path/to/shows/*/*.mp3
```

The runner writes local CSVs under `state/podcasts/openings` or `state/podcasts/complete`. Pass `--output` to keep another set. Compare openingHash values to verify that two decodes begin with identical PCM. The runner reads the full file even when scoring an excerpt, and temporary renders are removed between files. Nothing is uploaded.

## Peak protection experiment

[Compare four ways to handle loud peaks](BENCHMARKS.md#peak-protection-experiment) while keeping A’s integrated loudness estimate fixed. The browser’s Peak test includes the current cap and both bounded alternatives. The target-only comparison runs on desktop.

With JDK 21, Python 3.10+ and FFmpeg installed, run any of the following from the repository root. The first two commands use the same local folder layout as the podcast benchmark. The last two use generated recordings. On macOS the fixture generator uses system voices. Check the fixture manifest before interpreting speech results on other systems.

```sh
python3 peak_trial.py /path/to/shows/*/*.mp3
python3 peak_trial.py --entire /path/to/shows/*/*.mp3
python3 fixtures.py state/fixtures
python3 peak_trial.py --fixtures state/fixtures
```

Results stay under `state/peaks` in `openings`, `complete` or `fixtures`. Choose another directory with `--output`. The fixture run also creates a `stress` subdirectory with scores for one click and repeated clicks. Temporary audio is removed after each recording. With at least three shows, `omit_one_show.csv` gives the change versus the cap when leaving each show out. Positive numbers mean smaller gaps or errors. Each podcast must have a measurable opening and second minute. A missing measurement or adjusted true peak at or above −1 dBTP stops the run.

## Desktop measurements

Local run on December 23 with 12 generated episodes and seven macOS voices. All 72 adjusted files passed the independent peak check. The same recording appears at two levels. The numbers describe controlled signals without human preference data.

| Condition | Method | Median host error (LU) | Median program error (LU) | Worst opening jump (LU) | Highest peak (dBTP) |
|---|---|---:|---:|---:|---:|
| Control | Original | 6.00 | 1.15 | 11.9 | −2.1 |
| Full scan | A · Integrated | 2.05 | 0.00 | 12.7 | −2.0 |
| Full scan | B · Typical | 0.48 | 0.45 | 12.6 | −2.0 |
| Full scan | C · Compressed | 1.90 | 0.00 | 9.4 | −2.0 |
| Live | A · Integrated | 2.63 | 1.00 | 12.8 | −1.5 |
| Live | B · Typical | 1.08 | 0.65 | 13.0 | −1.5 |
| Live | C · Compressed | 2.20 | 0.75 | 8.9 | −1.5 |

**B improved synthetic host matching.** Within each condition it cleared the proposed numerical thresholds against A for median host improvement (at least 1 LU), worst transition regression and median program regression (at most 1 LU each). It still left large opening jumps and failed to settle in 10 of 22 host passages in each condition. On The night ferry, full-scan B moved the host to −16.1 LUFS but raised the entire episode to −9 LUFS. C changed some deliberate contrasts by 3.7 LU even after a full scan. Keep C as a diagnostic.

Feedback is optional. In a future approved AntennaPod PR, reviewers can [compare openings in the browser](https://mxbaylee.github.io/episode-loudness/#suggested) or build the PR and try the same queue with matching off and on. Keep system volume fixed. Helpful reports include the episode, timestamp, playback speed, route and whether you reached for the volume buttons. Listen for intrusive intros, pumping and lost dynamics. No headcount or vote threshold applies. Phone playback, Android lifecycle, resource use and cross-app listening still require separate verification.

## Android processor benchmark

The [Android cost workflow](.github/workflows/android-cost.yml) runs the individual algorithms on an API 35 x86-64 emulator. To repeat on an authorized test device with Android 14 or newer, set ANDROID_HOME and ANDROID_SERIAL, then run `android/run.sh` with JDK 21, SDK platform 36 and build-tools 36.0.0. The script loads a temporary DEX through adb, runs under ART and removes its temporary files. No app install, audio playback or network input is required on the device.

Each channel layout and workload gets a fresh process, one 30-second warm-up and three 30-second trials. They exercise the same deterministic mix of harmonics, quiet sections, silence and sudden peaks. Each block holds 100 ms of 48 kHz audio. Compare CPU milliseconds per 30 seconds and p95 wall time per block. Memory columns cover approximate Java heap change during setup, runtime allocation counters, process PSS and peak RSS. Copy includes the common buffers. Peak RSS includes the runtime and test signal. The shared meter maintains both histograms even when A only requests integrated loudness.

Scan measures analysis including peak estimation. Fixed playback isolates a shared −3 dB correction for A and B, with compression added for C. Live includes estimation, activity gating, gain and limiting. The harness omits decoding, disk I/O, actual player buffers and audio routing. It cannot establish device battery life, startup delay or underruns.

## Reproduce

This checkout uses Python 3.10+ with the standard library, JDK 21+, FFmpeg and ffprobe (tested with 9.1, including the fd protocol and ebur128 filter), and a modern browser. The launcher looks for JDK 21 on macOS. Set JAVA_HOME if needed. The demos use local macOS say voices. On systems without say the generator substitutes tones suitable only for pipeline testing.

```sh
./level-check --demo --no-serve
python3 -m unittest discover -s tests -v
./level-check --benchmark --no-serve
./level-check --open "/path/to/episode.mp3"
```

The first run synthesizes sources and caches renders. Rerunning the benchmark uses the same source WAVs. Software and installed voices can change the generated recordings. Keep the manifest and WAVs together across comparisons. Episode JSON includes source and engine hashes.

- **A** uses integrated K-weighted loudness with overlapping 400 ms blocks, absolute and relative gates, and 0.1 LU histogram bins. Mono is counted as dual mono.
- **B** uses the median of eligible three-second windows one second apart. It uses A until three windows qualify. Music also counts.
- **C** uses a linked 2:1 soft-knee compressor followed by A. Its 50 ms RMS detector uses the louder channel, a −18 dBFS threshold, 6 dB knee, 20 ms attack and 300 ms release.
- All aim for −16 LUFS with at most 12 dB boost. The standard scan caps constant gain at −2 dBTP of predicted output. The peak test varies that allowance. Live waits one active second then moves up at most 1 dB/s or down 3 dB/s. Gain freezes during inactivity. All outputs use a linked 5 ms look-ahead limiter at −1.5 dBTP with 4× interpolation. FFmpeg independently meters quantized output with silence padding for the peak check. The runner rejects reported peaks at or above −1.0 dBTP to allow for rounding.
- Each trace shows end-of-interval time, estimate, desired correction for the next interval, applied gain, compression, limiter gain, deepest limiter gain in the interval, three-second loudness and total gain. Net gain sums the three simultaneous adjustments. CSV resolution is 100 ms with a final partial interval. Charts thin long series and omit unavailable loudness.

## Read the score files

`state/benchmark/` contains five CSVs. Compare methods within each condition. Lower absolute error means closer to −16 LUFS.

- **summary** reports medians and worst cases. The host score takes the absolute error of each host segment lasting at least three seconds, then the median within each episode, then the median across episodes. The player shows median host loudness in LUFS.
- **episodes** reports each program, including the median error for host portions lasting at least three seconds inside seconds 20–30. Empty means no eligible passage.
- **hosts** reports each passage. Settling time counts from its onset to the end of the first three-second window within 2 LU of target whose readings stay in range for another five seconds. A marked host passage is the proxy for steady speech.
- **transitions** reports signed jumps for every adjacent demo pair in both directions. The opening metric joins the first 300 active 10 ms frames of the first host passage using the same original signal mask for every method (RMS above −55 dBFS). The listening preview preserves pauses.
- **contrasts** reports level changes between successive labeled passages, skipping silence, and the difference from the unprocessed contrast.

## Desktop storage and boundaries

Use trusted local recordings. The service listens on loopback, uses no remote assets and accepts same-origin uploads up to 1 GiB. The first audio stream must be mono or stereo and between one second and three hours. Decoding keeps 44.1 or 48 kHz and resamples other rates to 48 kHz. FFmpeg runs as an external process. No FFmpeg code or recorded audio is bundled.

`state/fixtures/` contains the source demos. `state/episodes/<id>/` holds each decoded original, six renders, traces and measurements. A stereo hour at 48 kHz needs about 4.5 GiB for seven uncompressed WAVs. Files persist locally until removed. Stop the server before removing unwanted generated episode folders. Keep source files elsewhere. The browser stores votes separately. All audio, state and build products are excluded from Git.

## License

The original code in this repository, including the [Java loudness engine](src/), is released into the public domain under [the Unlicense](LICENSE). You can copy, modify and distribute it without attribution.

Third-party software and podcast recordings retain their own terms. See the [TeaVM license](browser/licenses/TeaVM-LICENSE.txt) and [notices](browser/licenses/TeaVM-NOTICE.txt) for the browser runtime.
