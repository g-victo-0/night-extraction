"""Render original, deterministic music. Requires NumPy only when rebuilding assets.

Five 16-bit stereo WAVs; the stealth and tension stems share a 48-second grid.
The escape track plays after the documents are taken: 120 BPM, 32 seconds,\nwith a soft siren wail over driving bass and drums.
No external recordings, samples or runtime synthesis dependencies.
"""
from pathlib import Path
import json
import wave

import numpy as np


RATE = 44100
BEAT = .75  # 80 BPM, 4/4
BAR = BEAT * 4
LENGTH = BAR * 16
OUT = Path(__file__).resolve().parents[1] / "assets/sound"
RNG = np.random.default_rng(2401)
# D minor, Bb major7, G minor9, A suspended: restrained nocturnal harmony.
CHORDS = ((50, 57, 62, 65, 69), (46, 53, 57, 62, 65),
          (43, 50, 57, 58, 62), (45, 52, 57, 62, 64))


def note(midi, duration, voice):
    t = np.arange(round(duration * RATE)) / RATE
    f = 440 * 2 ** ((midi - 69) / 12)
    if voice == "felt":
        signal = sum(weight * np.sin(2 * np.pi * f * ratio * t) * np.exp(-t * decay)
                     for ratio, weight, decay in ((1, 1, 1.3), (2.002, .24, 2.7),
                                                   (3.997, .09, 4.1), (7, .018, 9)))
        signal *= (1 - np.exp(-t * 150)) * np.exp(-t * .32)
    elif voice == "pad":
        signal = (np.sin(2*np.pi*f*t + .006*np.sin(t*2))
                  + .24*np.sin(2*np.pi*f*2*t + .15)
                  + .13*np.sin(2*np.pi*f*.998*t))
        signal *= np.minimum(1, t/.7) * np.minimum(1, (duration-t)/1.2)
    elif voice == "bass":
        signal = (np.sin(2*np.pi*f*t) + .18*np.sin(2*np.pi*f*2*t))
        signal *= (1-np.exp(-t*35))*np.exp(-t*1.9)
    elif voice == "pluck":
        signal = (np.sin(2*np.pi*f*t) + .20*np.sin(2*np.pi*f*3*t))
        signal *= (1-np.exp(-t*220))*np.exp(-t*7)
    elif voice == "tick":
        noise = RNG.normal(0, 1, len(t))
        signal = (noise - np.roll(noise, 1)) * .22 * np.exp(-t*85)
        signal *= np.minimum(1, t*1600)
    else:  # soft low drum, not a sharp metronome
        phase = 2*np.pi*(48*t + 26*(1-np.exp(-t*23))/23)
        signal = np.sin(phase)*np.exp(-t*16)*(1-np.exp(-t*550))
    return signal * np.minimum(1, np.maximum(0, (duration-t)/.025))


def add(track, time, midi, duration, gain, pan=0, voice="felt"):
    samples = note(midi, duration, voice)
    weights = np.sqrt(np.array([(1-pan)/2, (1+pan)/2]))
    samples = samples[:, None] * weights * gain
    start = round(time*RATE) % len(track)
    count = min(len(samples), len(track)-start)
    track[start:start+count] += samples[:count]
    if count < len(samples):
        track[:len(samples)-count] += samples[count:]


def space(track, wet=.2):
    dry = track.copy()
    for seconds, gain, flip in ((.173, .34, True), (.293, .27, False),
                                (.419, .20, True), (.631, .14, False), (.937, .08, True)):
        tail = np.roll(dry, round(seconds*RATE), axis=0)
        track += tail[:, ::-1] * wet * gain if flip else tail * wet * gain
    track -= track.mean(axis=0)
    return track


def write(name, data, target_rms=.105):
    data = space(data, .60 if name != "music-tension" else .28)
    # Correct the tiny sample-boundary offset without fading the entire loop out.
    edge = np.linspace(0, 1, 1024)
    curve = edge * edge * (3 - 2 * edge)
    data[-1024:] += curve[:, None] * (data[0] - data[-1])
    rms = float(np.sqrt(np.mean(data**2)))
    data *= min(target_rms/max(rms, .000001), .76/max(float(np.max(np.abs(data))), .000001))
    pcm = np.round(np.clip(data, -.98, .98)*32767).astype('<i2')
    with wave.open(str(OUT/(name+'.wav')), 'wb') as result:
        result.setparams((2, 2, RATE, 0, 'NONE', 'not compressed'))
        result.writeframes(pcm.tobytes())
    return {"seconds": round(len(data)/RATE, 3), "peak_dbfs": round(20*np.log10(np.max(np.abs(data))), 2),
            "rms_dbfs": round(20*np.log10(np.sqrt(np.mean(data**2))), 2),
            "loop_step": round(float(np.max(np.abs(data[0]-data[-1]))), 6)}


def siren(seconds, low=560, high=820, period=2.0, gain=.055):
    """A soft wailing siren: a sine that glides up and down, panned slowly side to side.

    Kept below 1 kHz with only a faint second harmonic so it reads as an alarm without
    the piercing edge of a real siren.
    """
    t = np.arange(round(seconds * RATE)) / RATE
    sweep = .5 - .5 * np.cos(2 * np.pi * t / period)
    frequency = low + (high - low) * sweep
    phase = 2 * np.pi * np.cumsum(frequency) / RATE
    tone = np.sin(phase) + .12 * np.sin(2 * phase)
    # Breathe with the sweep so the top of each wail is the loudest point.
    tone *= gain * (.55 + .45 * sweep)
    pan = .5 * np.sin(2 * np.pi * t / (period * 4))
    left, right = np.sqrt((1 - pan) / 2), np.sqrt((1 + pan) / 2)
    return np.stack((tone * left, tone * right), axis=1)


def escape_track():
    """Escape music after the documents are taken: siren, driving bass and heavy drums."""
    beat = .5
    bar_length = beat * 4
    length = round(RATE * bar_length * 16)
    track = np.zeros((length, 2), dtype=np.float64)
    for bar in range(16):
        chord = CHORDS[bar % 4]
        at = bar * bar_length
        root = chord[0] - 12
        # Sixteenth-note bass gallop: low root with an octave pick-up.
        for j in range(16):
            pitch = root if j % 4 != 3 else root + 12
            add(track, at + j * beat / 4, pitch, .16, .13 if j % 4 == 0 else .08, 0, 'bass')
        # Low drums on every beat, doubled at the end of each bar.
        for j in (0, 1, 2, 3, 3.5):
            add(track, at + j * beat, 0, .4, .2 if j in (0, 2) else .14, 0, 'drum')
        for j in range(8):
            add(track, at + j * beat / 2 + .004, 0, .08, .05 if j % 2 else .03, .3, 'tick')
        # Low stabs keep the minor harmony without adding high frequencies.
        for j, pitch in enumerate(chord[1:3]):
            add(track, at, pitch - 12, bar_length * .45, .05, -.3 + .6 * j, 'pad')
        if bar % 4 == 3:
            # Tom roll into the next phrase.
            for j in range(6):
                add(track, at + 3 * beat + j * beat / 6, 0, .2, .08 + j * .02, -.3 + j * .12, 'drum')
    # One wail per bar, locked to the loop so it repeats seamlessly.
    track += siren(length / RATE, period=bar_length)
    return track


def main():
    OUT.mkdir(exist_ok=True)
    beds = {name: np.zeros((round(RATE*LENGTH), 2), dtype=np.float64)
            for name in ('music-title', 'music-stealth', 'music-tension')}
    motif = ((74, 69, 65, 64), (74, 77, 72, 69), (70, 69, 65, 62), (69, 64, 62, 61))
    for bar in range(16):
        chord_index = (bar//2) % 4
        chord = CHORDS[chord_index]
        at = bar*BAR
        for name in ('music-title', 'music-stealth'):
            track = beds[name]
            if bar % 2 == 0:
                for j, pitch in enumerate(chord[1:]):
                    add(track, at, pitch, BAR*2+1.4, .048, (j-1.5)*.32, 'pad')
            add(track, at, chord[0]-12, 2.5, .11 if name=='music-stealth' else .07, 0, 'bass')
            if name=='music-title':
                for j, pitch in enumerate(motif[chord_index]):
                    add(track, at+j*BEAT+(.018 if j%2 else 0), pitch, 3.4,
                        .10 if j in (0, 2) else .064, -.22+j*.14)
                if bar%2==1:
                    add(track, at+2.5*BEAT, chord[2]+12, 2.7, .035, .35)
            else:
                for j in range(4):
                    pitch = chord[(j+bar)%3+1]+12
                    add(track, at+(j+.5)*BEAT, pitch, 1.25,
                        .035 if j%2 else .048, (-1 if j%2 else 1)*.3, 'pluck')
                if bar%2==0:
                    add(track, at+BEAT, motif[chord_index][0], 3.6, .044, -.2)
                add(track, at+2*BEAT, chord[0]-12, 1.3, .055, 0, 'bass')
        tension = beds['music-tension']
        for j in range(8):
            add(tension, at+j*BEAT/2, chord[0] if j%2==0 else chord[1], .65,
                .085 if j%2==0 else .045, (-1 if j%2 else 1)*.14, 'pluck')
            add(tension, at+j*BEAT/2+.008, 0, .13, .09 if j%2 else .05, .4, 'tick')
        for j in (0, 2):
            add(tension, at+j*BEAT, 0, .4, .115, -.12, 'drum')
        if bar%2==1:
            add(tension, at+3*BEAT, chord[3]+12, 1.7, .037, -.45)
    report = {name: write(name, data, .078 if name=='music-tension' else .105)
              for name, data in beds.items()}
    ending = np.zeros((round(RATE*24), 2), dtype=np.float64)
    for bar, chord in enumerate(((50,57,62,65), (46,53,57,62), (43,50,57,62), (50,57,62,66))*2):
        for j, pitch in enumerate(chord):
            add(ending, bar*BAR+j*.12, pitch, 4, .08, -.4+j*.24)
        if bar%2==0:
            add(ending, bar*BAR+BEAT*2, chord[-1]+12, 3.6, .065, .16)
    report['music-ending'] = write('music-ending', ending, .10)
    # Rendered last so the shared noise generator gives the earlier tracks the same samples.
    report['music-escape'] = write('music-escape', escape_track(), .12)
    (OUT/'soundtrack.json').write_text(json.dumps({"bpm": 80, "escape_bpm": 120, "sample_rate": RATE,
        "composer": "Original procedural score for Night Extraction", "tracks": report},
        ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
