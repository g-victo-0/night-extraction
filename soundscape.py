"""State-driven music mixer and shared effects volume, using pico2d's SDL_mixer."""
from pathlib import Path

import pico2d as p


ASSETS = Path(__file__).parent / "assets/sound"
EFFECT_LEVELS = {"footstep": .16, "paper": .35, "discovery": .38,
                 "latch": .42, "bell": .52, "switch": .30, "alarm": .40, "shutter": .55, "press": .60}
_effects = {}
_effects_volume = 70


def audio_ready():
    return bool(p.SDL_WasInit(p.SDL_INIT_AUDIO) and p.Mix_QuerySpec(None, None, None))


def set_effects_volume(value):
    global _effects_volume
    _effects_volume = max(0, min(100, value))


def play_effect(name):
    if not _effects_volume or not audio_ready():
        return
    p.Mix_ReserveChannels(3)  # music A/B and a synchronized tension stem
    if name not in _effects:
        try:
            _effects[name] = p.load_wav(str(ASSETS / (name + ".wav")))
            _effects[name].set_volume(128)
        except (OSError, AttributeError, RuntimeError):
            _effects[name] = None
    sound = _effects[name]
    if sound is not None:
        channel = p.Mix_PlayChannel(-1, sound.wav, 0)
        if channel >= 0:
            p.Mix_Volume(channel, round(128 * EFFECT_LEVELS.get(name, .35) * _effects_volume/100))


def music_state(app):
    """Return track, tension and duck amount without touching the audio device."""
    game = app.game
    if game is None or app.screen == "title":
        return "title", 0.0, 1.0
    paused = app.screen == "pause" or (app.screen in ("settings", "controls")
                                       and app.parent_screen == "pause")
    duck = .27 if paused else .6 if game.modal_open else 1.0
    if game.next_room == "ending":
        return "ending", 0.0, duck
    if app.screen in ("capture", "game_over") or game.caught:
        return "stealth", 1.0, .48 if app.screen == "game_over" else duck
    if getattr(getattr(game, "campaign", None), "alarm", False):
        # Once the documents are gone the night turns into an escape.
        return "escape", 0.0, duck
    guards = [g for g in game.guards if g.active]
    tension = max((g.suspicion * .55 for g in guards), default=0.0)
    if any(g.state == "chase" for g in guards):
        tension = 1.0
    elif any(g.state == "search" for g in guards):
        tension = max(tension, .40)
    return "stealth", tension, duck


class Soundtrack:
    def __init__(self):
        self.track = None
        self.active = 0
        self.samples = {}
        self.failed = set()
        self.gains = [0.0, 0.0, 0.0]
        self.targets = [0.0, 0.0, 0.0]
        self.tension_running = False
        self.intensity = 0.0

    def sample(self, name):
        if name in self.failed:
            return None
        if name not in self.samples:
            try:
                self.samples[name] = p.load_wav(str(ASSETS / ("music-" + name + ".wav")))
                self.samples[name].set_volume(128)
            except (OSError, AttributeError, RuntimeError):
                self.failed.add(name)
                return None
        return self.samples[name]

    def start(self, name):
        music = self.sample(name)
        tension = self.sample("tension") if name == "stealth" else None
        if music is None:
            return
        channel = 1 - self.active
        p.Mix_HaltChannel(channel)
        p.Mix_Volume(channel, 0)
        if p.Mix_PlayChannel(channel, music.wav, -1) < 0:
            return
        self.active, self.track = channel, name
        self.gains[channel] = 0.0
        self.targets[1-channel] = 0.0
        if name == "stealth" and tension is not None:
            # Both loop files have the same tempo, sample count and harmonic grid.
            p.Mix_HaltChannel(2)
            p.Mix_Volume(2, 0)
            p.Mix_PlayChannel(2, tension.wav, -1)
            self.gains[2] = self.intensity = 0.0
            self.tension_running = True

    def update(self, dt, app):
        set_effects_volume(getattr(app.settings, "effects_volume", 70))
        if not audio_ready():
            return
        p.Mix_ReserveChannels(3)
        track, intensity, duck = music_state(app)
        if track != self.track:
            self.start(track)
        if self.track is None:
            return
        rate = 2.2 if intensity > self.intensity else .26
        step = dt * rate
        self.intensity += max(-step, min(step, intensity-self.intensity))
        self.targets[self.active] = duck
        self.targets[2] = self.intensity * duck * .82 if self.track == "stealth" else 0.0
        volume = max(0, min(100, getattr(app.settings, "music_volume", 60))) / 100
        for channel in range(3):
            target = self.targets[channel]
            step = dt / (1.3 if channel != 2 else .65)
            self.gains[channel] += max(-step, min(step, target-self.gains[channel]))
            p.Mix_Volume(channel, round(128 * .65 * volume * self.gains[channel]))
            if (channel != self.active and self.gains[channel] <= 0
                    and not (channel == 2 and self.track == "stealth")):
                p.Mix_HaltChannel(channel)
                if channel == 2:
                    self.tension_running = False
        # Keep the silent tension stem phase-aligned instead of restarting on chase.
        if self.track == "stealth" and self.tension_running and not p.Mix_Playing(2):
            # A zero-gain stem is intentionally left running while muted; this branch is
            # only for an audio-device interruption.
            self.track = None

    def close(self):
        if audio_ready():
            for channel in range(3):
                p.Mix_HaltChannel(channel)
        self.samples.clear()
        self.track = None


def close_effects():
    if audio_ready():
        for channel in range(3, p.Mix_AllocateChannels(-1)):
            p.Mix_HaltChannel(channel)
    _effects.clear()
