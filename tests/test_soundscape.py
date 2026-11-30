import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
import wave
from unittest.mock import Mock, patch

import pico2d as p

from game import Game
from menu import Application, Settings
import soundscape as audio


class SoundscapeTests(unittest.TestCase):
    def setUp(self):
        for name in ("load_image", "load_font"):
            loader = patch.object(p, name)
            self.addCleanup(loader.stop)
            loader.start().return_value.configure_mock(w=192, h=157)
        self.app = Application(SimpleNamespace(brightness=1, music_volume=60,
                                                effects_volume=70, save=Mock(return_value=True)))

    def test_music_follows_original_play_search_chase_and_ending(self):
        self.assertEqual(audio.music_state(self.app), ("title", 0, 1))
        self.app.activate()
        game = self.app.game
        self.assertEqual(audio.music_state(self.app), ("stealth", 0, 1))
        game.guard.state = "search"
        self.assertEqual(audio.music_state(self.app)[1], .4)
        game.guard.state = "chase"
        self.assertEqual(audio.music_state(self.app)[1], 1)
        self.app.pause()
        self.assertEqual(audio.music_state(self.app)[2], .27)
        self.app.parent_screen = "pause"
        self.app.screen = "settings"
        self.assertEqual(audio.music_state(self.app)[2], .27)
        game.next_room = "ending"
        self.app.screen = "play"
        self.assertEqual(audio.music_state(self.app)[0], "ending")

    def test_stolen_documents_switch_to_the_escape_track_until_the_ending(self):
        from gallery import Gallery
        from restoration import Restoration
        gallery = self.app.game = Gallery(Restoration(Game()))
        self.app.show("play")
        self.assertEqual(audio.music_state(self.app)[0], "stealth")
        gallery.campaign.alarm = True
        self.assertEqual(audio.music_state(self.app), ("escape", 0, 1))
        gallery.next_room = "ending"
        self.assertEqual(audio.music_state(self.app)[0], "ending")
        with wave.open(str(audio.ASSETS / "music-escape.wav")) as track:
            self.assertEqual((track.getframerate(), track.getnchannels()), (44100, 2))
            self.assertAlmostEqual(track.getnframes() / 44100, 32, places=2)

    def test_settings_persist_independent_volumes_and_reject_invalid_values(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/"settings.json"
            path.write_text(json.dumps({"brightness": 2, "music_volume": False,
                                        "effects_volume": 103}), encoding="utf-8")
            settings = Settings(path)
            self.assertEqual((settings.brightness, settings.music_volume, settings.effects_volume), (2, 60, 70))
            settings.music_volume, settings.effects_volume = 0, 40
            self.assertTrue(settings.save())
            loaded = Settings(path)
            self.assertEqual((loaded.music_volume, loaded.effects_volume), (0, 40))

    def test_audio_sliders_handle_keyboard_mouse_and_mute(self):
        self.app.screen = "settings"
        self.app.selected = 1
        self.app.settings.music_volume = 10
        self.app.handle_event(SimpleNamespace(type=p.SDL_KEYDOWN, key=p.SDLK_LEFT))
        self.assertEqual(self.app.settings.music_volume, 0)
        self.assertEqual(self.app.settings.effects_volume, 70)
        x, y, w, h = self.app.buttons()[2]
        self.app.handle_event(SimpleNamespace(type=p.SDL_MOUSEBUTTONDOWN, button=p.SDL_BUTTON_LEFT,
                                             x=x+w-41, y=719-y-h//2))
        self.assertEqual(self.app.settings.effects_volume, 80)

    def test_silent_tension_keeps_playing_and_crossfade_does_not_restart_on_chase(self):
        self.app.activate()
        sample = SimpleNamespace(wav=object(), set_volume=Mock())
        with (patch.object(audio, "audio_ready", return_value=True),
              patch.object(p, "load_wav", return_value=sample),
              patch.object(p, "Mix_ReserveChannels"), patch.object(p, "Mix_Volume") as volume,
              patch.object(p, "Mix_HaltChannel") as halt,
              patch.object(p, "Mix_PlayChannel", return_value=1) as play,
              patch.object(p, "Mix_Playing", return_value=1)):
            mixer = self.app.audio
            mixer.update(.05, self.app)
            starts = play.call_count
            halt.reset_mock()
            for _ in range(5):
                mixer.update(.05, self.app)
            self.assertNotIn(unittest.mock.call(2), halt.call_args_list)
            self.app.game.guard.state = "chase"
            mixer.update(.5, self.app)
            self.assertEqual(play.call_count, starts)
            self.assertGreater(mixer.gains[2], 0)
            self.app.settings.music_volume = 0
            mixer.update(.1, self.app)
            self.assertEqual(volume.call_args_list[-3:], [unittest.mock.call(i, 0) for i in range(3)])
            mixer.close()

    def test_no_audio_device_is_supported_without_loading_files(self):
        with patch.object(audio, "audio_ready", return_value=False), patch.object(p, "load_wav") as load:
            self.app.audio.update(1, self.app)
            audio.play_effect("paper")
            self.app.audio.close()
            load.assert_not_called()

    def test_effects_use_separate_channels_and_respect_mute(self):
        sample = SimpleNamespace(wav=object(), set_volume=Mock())
        with (patch.dict(audio._effects, {"paper": sample}),
              patch.object(audio, "audio_ready", return_value=True),
              patch.object(p, "Mix_ReserveChannels"),
              patch.object(p, "Mix_PlayChannel", return_value=4) as play,
              patch.object(p, "Mix_Volume") as volume):
            audio.set_effects_volume(50)
            audio.play_effect("paper")
            self.assertEqual(volume.call_args.args[0], 4)
            audio.set_effects_volume(0)
            audio.play_effect("paper")
            self.assertEqual(play.call_count, 1)
        audio.set_effects_volume(70)

    def test_shipped_stems_have_identical_loop_lengths_and_clean_boundaries(self):
        formats = []
        for name in ("stealth", "tension"):
            with wave.open(str(audio.ASSETS / f"music-{name}.wav"), "rb") as source:
                formats.append((source.getnchannels(), source.getframerate(), source.getnframes()))
                first = source.readframes(1)
                source.setpos(source.getnframes()-1)
                self.assertEqual(first, source.readframes(1))
        self.assertEqual(formats[0], formats[1])
        self.assertEqual(formats[0][:2], (2, 44100))
