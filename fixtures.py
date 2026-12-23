"""Make original local listening fixtures with macOS say and FFmpeg.

Run python3 fixtures.py OUTPUT_DIR [--limit N]. No audio leaves the machine.
Keep the resulting WAVs fixed across comparisons. Installed voice versions and
FFmpeg builds can change the synthesized sound. Without say, the script makes
marked test tones for exercising the pipeline, unsuitable for listening tests.
"""

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from array import array
from pathlib import Path
from typing import NamedTuple

RATE = 48000


class Part(NamedTuple):
    kind: str
    label: str
    seconds: int
    lufs: float = 0
    voice: str = ""
    text: str = ""


def host(seconds, level, voice, text, label="Host"):
    return Part("host", label, seconds, level, voice, text)


RIVER = (
    "At five this morning, a piano came down the river. An upright, painted green, "
    "sitting in the middle of a perfectly dry rowing boat. I was halfway through "
    "my first cup of coffee. I put it down and ran along the bank. At the bridge "
    "I caught up with a man on a bicycle. He had a coil of rope over his shoulder "
    "and a piano stool on the back. I asked him if he needed any help. "
    "Only if you can play, he said. Our wedding starts in twenty minutes."
)
RIVER_TAKE = host(36, -24, "Samantha", RIVER)

# The durations are fixed in seconds. Levels are integrated LUFS with mono
# counted twice. Host labels refer to the speaker even in dramatic passages.
EPISODES = [
    ("river-quiet", "A piano on the river · Quiet",
     "A quiet opening. Compare the same take in the next episode.",
     [RIVER_TAKE]),
    ("river-loud", "A piano on the river · Loud",
     "The same recording, 12 dB louder.",
     [RIVER_TAKE._replace(lufs=-12)]),

    ("night-ferry", "The night ferry",
     "A long musical opening gives way to a much quieter host.",
     [Part("intro", "Theme music", 12, -12),
      host(28, -23, "Daniel",
           "The last ferry leaves at six. So why is there a light in the ticket office at midnight? "
           "Tonight I knocked on the door. A woman in a blue coat waved me inside. "
           "On the floor, eleven small dogs were fast asleep. Every winter, she said, "
           "the shelter runs out of beds. The dogs get the best view of the harbour. "
           "In the morning, they watch the boats come in.")]),

    ("seed-library", "The seed library",
     "A bright sponsor break interrupts a soft interview introduction.",
     [host(12, -21, "Moira",
           "At our village library, the smallest drawer in the catalogue is full of beans. "
           "You take six home in a paper envelope. There's no due date.",
           "Host before ad"),
      Part("ad", "Sponsor break", 11, -10, "Karen",
           "Today's show is brought to you by Pocket Orchard. Give your balcony a lemon tree! "
           "Order by Friday and we'll throw in a tiny watering can."),
      host(15, -21, "Moira",
           "By September, you bring six beans back. Well, that's the idea. "
           "Last year the librarian planted a row of her own. "
           "By October we had to find another drawer. And then another.", "Host returns")]),

    ("roof", "Above the bakery",
     "The guest speaks much more softly than the interviewer.",
     [host(9, -14, "Tessa",
           "My guest sleeps above the busiest bakery in town. "
           "What time does the first batch of bread wake you up?", "Question"),
      Part("guest", "Quiet guest", 18, -27, "Rishi",
           "It never does. I can sleep through the mixing and the trays and the delivery vans. "
           "But on a Monday the bakery is closed. At four in the morning, "
           "that sudden quiet wakes me up like an alarm clock."),
      host(10, -14, "Tessa",
           "So I brought a microphone along on Sunday. "
           "If we can capture that first batch, we might just save your Monday mornings.", "Reply")]),

    ("wall", "The voice in the wall",
     "A narrator drops to a whisper, holds a pause and returns to full voice.",
     [host(10, -16, "Daniel",
           "When I was eight, the wall behind my bed began to talk. "
           "Every evening, just as I turned out the light, I heard this.", "Narrator"),
      host(12, -29, "Whisper",
           "Move a little closer. Can you hear me now? "
           "When the big hand reaches twelve, tap twice. I'll be waiting.", "Whisper"),
      Part("silence", "Held breath", 3),
      host(13, -16, "Daniel",
           "I tapped twice. My sister burst out laughing in the room next door. "
           "She had spent the entire afternoon threading a garden hose through the air vent.",
           "Narrator returns")]),

    ("platform", "Platform seven",
     "A station announcement cuts across a quiet field report.",
     [host(19, -24, "Karen",
           "I've come to platform seven to record the smallest sound in the station. "
           "There's a little brass clock above the tea stall. Just before the minute hand moves, "
           "the clock makes a soft click. The hand is about to move. Listen closely.",
           "Quiet report"),
      Part("guest", "Loud announcement", 5, -9, "Daniel",
           "Attention please! The train at platform seven is ready to depart!"),
      host(12, -24, "Karen",
           "Well, there's always next minute. The man at the tea stall has offered me a chair. "
           "He says this could take all morning.", "Report resumes")]),

    ("light", "Count the flashes",
     "Two five-second gaps separate quiet passages. Listen for any gain jump.",
     [host(9, -24, "Moira",
           "On the headland, my father taught me to tell the lighthouses apart. "
           "One flash, then count the dark.", "First flash"),
      Part("silence", "Darkness", 5),
      host(9, -24, "Moira",
           "Five seconds. That was the old north light. "
           "Now watch the far end of the bay. Wait for the pair.", "Second flash"),
      Part("silence", "Darkness", 5),
      host(10, -24, "Moira",
           "There they are. Two quick flashes. I still count them on my way home, "
           "even when I know exactly where I am.", "Last flash")]),

    ("market", "The closing bell",
     "A gentle start builds to a deliberately loud market call.",
     [host(12, -25, "Rishi",
           "By six in the evening, the flower market is almost empty. "
           "One seller is still arranging roses. He waits until the clock strikes.", "Quiet setup"),
      host(11, -18, "Rishi",
           "Then he takes a breath, climbs onto an empty crate, "
           "and calls out to the people walking home from the station.", "Build"),
      host(12, -10, "Rishi",
           "Last roses of the day! Take a dozen for a friend! "
           "Take a dozen for yourself! Take the whole lot and I'll carry them home for you!",
           "Market call")]),

    ("music-box", "A box of rain",
     "Music fills most of this episode, with two short spoken passages.",
     [host(8, -22, "Tessa",
           "My neighbour built a music box from bicycle parts. "
           "She calls this little tune, Rain on a Tin Roof.", "Introduction"),
      Part("music", "Music box", 22, -14),
      host(9, -22, "Tessa",
           "The last note comes from a spoon hitting a wheel. "
           "She let me turn the handle all the way home.", "Closing thought")]),

    ("map", "The missing island",
     "A brief, loud musical cue opens a steady, quiet monologue.",
     [Part("intro", "Short sting", 2, -11),
      host(34, -23, "Karen",
           "There was an island on the map in my classroom. You could just cover it "
           "with the tip of a pencil. Every summer I asked my mother if we could go there. "
           "When I turned ten she finally came to the school to see this island for herself. "
           "She stood on a chair, reached up to the map, and peeled off a tiny blue sticker. "
           "That summer we went camping by the lake. I took the sticker with me.")]),

    ("bench", "The travelling bench",
     "A steady voice near the target provides a reference for subtle changes.",
     [host(36, -16, "Daniel",
           "There's a bench in our park that moves about a foot every day. "
           "On Monday it's by the fountain. By Friday it's halfway to the gate. "
           "This morning I sat on it and waited. At ten, three people arrived with sketchbooks. "
           "Would I mind lifting my end just a little? They were drawing the same oak tree "
           "from a different angle every day for a year. "
           "I helped them move the bench. In return they gave me a pencil and a place in the shade.")]),
]


def tune(seconds):
    """An original repeating electric piano figure with a soft bass pulse."""
    samples = array("f")
    melody = (76, 79, 83, 81, 76, 72, 74, 79, 74, 76, 79, 83, 81, 79, 76, 74)
    bass = (48, 45, 41, 43)
    beat = RATE // 2
    for note in range(seconds * 2):
        high = math.tau * 440 * 2 ** ((melody[note % 16] - 69) / 12)
        low = math.tau * 440 * 2 ** ((bass[note // 4 % 4] - 69) / 12)
        for frame in range(beat):
            t = frame / RATE
            env = min(1, t * 125, (0.5 - t) * 30)
            piano = math.sin(high * t + 0.4 * math.sin(2 * high * t))
            samples.append(env * (math.exp(-2 * t) * piano + 0.55 * math.sin(low * t)))
    if sys.byteorder != "little":
        samples.byteswap()
    return samples.tobytes()


def ffmpeg(args, output="f32le", data=None):
    result = subprocess.run(
        ["ffmpeg", "-nostdin", "-nostats", "-hide_banner", *args,
         "-ar", str(RATE), "-ac", "1", "-f", output, "pipe:1"],
        input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace"))
    return result.stdout, result.stderr.decode(errors="replace")


def speech(part):
    with tempfile.TemporaryDirectory() as directory:
        path = str(Path(directory) / "voice.aiff")
        subprocess.run(["say", "-v", part.voice, "-r", "155", "-o", path, part.text],
                       check=True)
        audio, _ = ffmpeg(["-i", path])
    tempo = len(audio) / (4 * RATE * part.seconds)
    if not 0.5 <= tempo <= 2:
        raise ValueError(f"Unexpected speech duration for {part.voice} in {part.label}")
    # Match the intended timeline without changing voice pitch. Taper the
    # edge to avoid a pop at the cut.
    return filter_pcm(audio, f"atempo={tempo},apad,atrim=end={part.seconds},"
                      f"afade=t=out:st={part.seconds - 0.04}:d=0.04")[0]


def filter_pcm(data, filters, output="f32le"):
    return ffmpeg(["-f", "f32le", "-ar", str(RATE), "-ac", "1", "-i", "pipe:0",
                   "-af", filters], output, data)


def master(data, crest):
    """Limit the source take once, before making any matched level variants."""
    # Drive the source only as far as needed to leave headroom for the loud
    # version. Meter the result with the same mono convention as the trial.
    drive = 0.0
    for _ in range(8):
        audio, log = filter_pcm(
            data, f"aresample={4 * RATE},volume={drive}dB,"
            f"alimiter=limit=0.75:release=25:level=0:latency=1,aresample={RATE},"
            "ebur128=peak=true:dualmono=1:framelog=verbose")
        level = float(re.search(r"I:\s+([-\d.]+) LUFS", log).group(1))
        peak = float(re.search(r"Peak:\s+([-\d.]+) dBFS", log).group(1))
        excess = peak - level - crest
        if excess <= 0 or math.isclose(excess, 0, abs_tol=1e-6):
            return audio, level
        drive += excess + 1
    raise RuntimeError(f"Could not master a source take with {crest} dB headroom")


def source_take(part, use_say):
    if not part.voice:
        return master(tune(part.seconds), 5)
    if use_say:
        return master(speech(part), min(10, -part.lufs - 2))
    hz = 240 + sum(map(ord, part.voice)) % 320
    raw, _ = ffmpeg(["-f", "lavfi", "-i", f"sine=f={hz}:r={RATE}:d={part.seconds}"])
    return master(raw, 10)


def generate(folder, limit):
    folder.mkdir(parents=True, exist_ok=True)
    use_say = bool(shutil.which("say"))
    if not use_say:
        print("say unavailable. Generating test tones instead of speech.", file=sys.stderr)
    manifest = []
    # Share one take between the matched pair, even if say varies between runs.
    river_take = source_take(RIVER_TAKE, use_say)
    for index, (slug, title, description, parts) in enumerate(EPISODES[:limit], 1):
        filename = f"{index:02d}-{slug}.wav"
        segments = []
        with wave.open(str(folder / filename), "wb") as wav:
            wav.setparams((1, 2, RATE, 0, "NONE", "NONE"))
            for part in parts:
                start = wav.tell() / RATE
                if part.kind == "silence":
                    pcm = bytes(2 * RATE * part.seconds)
                else:
                    audio, level = river_take if part.text == RIVER else source_take(part, use_say)
                    pcm, _ = filter_pcm(audio, f"volume={part.lufs - level}dB", "s16le")
                wav.writeframes(pcm)
                segments.append(dict(start=start, end=wav.tell() / RATE,
                                     label=part.label, kind=part.kind))
        voices = ", ".join(dict.fromkeys(p.voice for p in parts if p.voice))
        if not use_say:
            voices = "Test tones"
            description = "Speech replaced by tones. " + description
        manifest.append(dict(file=filename, title=title, description=description,
                             voice=voices, segments=segments))
        print(f"Generated {filename}", flush=True)
    data = json.dumps(manifest, indent=2, ensure_ascii=False)
    (folder / "manifest.json").write_text(data + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--limit", type=int, default=len(EPISODES),
                        choices=range(1, len(EPISODES) + 1))
    args = parser.parse_args()
    generate(args.output_dir, args.limit)
