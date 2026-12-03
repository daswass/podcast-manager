import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from episode_ledger import EpisodeLedger, prune_local_archive, refresh_needs_copy
from episode_pipeline import prepare_plan, run_prepare, run_sync, sync_plan


def episode(episode_id=7, title="Episode"):
    return {
        "id": episode_id,
        "title": title,
        "enclosureUrl": f"https://cdn.example/{episode_id}.mp3",
        "datePublished": 1000 + episode_id,
    }


def feed(num_episodes=1):
    return [("Huberman Lab", {"id": 10, "category": "BioHack", "num_episodes": num_episodes, "force_latest": 0})]


class PlanTest(unittest.TestCase):
    def test_sync_copies_a_sliced_file_without_downloading(self):
        self.assertEqual(sync_plan({"sliced": True, "sliced_path": "/ready.mp3", "downloaded": True, "original_path": "/raw.mp3"}), "copy_sliced")

    def test_sync_trims_a_download_that_is_not_sliced(self):
        self.assertEqual(sync_plan({"downloaded": True, "original_path": "/raw.mp3", "sliced": False}), "trim_and_copy")

    def test_sync_downloads_when_nothing_is_stored(self):
        self.assertEqual(sync_plan(None), "download_trim_copy")

    def test_prepare_skips_a_finished_slice(self):
        self.assertEqual(prepare_plan({"sliced": True, "sliced_path": "/ready.mp3"}), "skip")

    def test_forced_slice_reprocesses_an_existing_sliced_download(self):
        entry = {"downloaded": True, "original_path": "/raw.mp3", "sliced": True, "sliced_path": "/ready.mp3"}
        self.assertEqual(prepare_plan(entry, {"force_slice_latest": True}), "slice")

    def test_prepare_slices_an_existing_download(self):
        self.assertEqual(prepare_plan({"downloaded": True, "original_path": "/raw.mp3", "sliced": False}), "slice")

    def test_prepare_downloads_music_without_planning_a_slice(self):
        music = {"slice": False}
        self.assertEqual(prepare_plan(None, music), "download")
        self.assertEqual(
            prepare_plan({"downloaded": True, "original_path": "/raw.mp3", "sliced": False}, music),
            "skip",
        )


class PipelineTest(unittest.TestCase):
    def test_prepare_downloads_and_transcribes_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ledger = EpisodeLedger(root / "ledger.json")
            calls = {"download": 0, "transcribe": 0, "timing": []}

            def download(url, dest):
                calls["download"] += 1
                Path(dest).parent.mkdir(parents=True, exist_ok=True)
                Path(dest).write_bytes(b"audio")

            def transcribe(path):
                calls["transcribe"] += 1
                return [{"start": 0, "end": 1, "text": "sponsored by Acme"}]

            def render_sliced(info, source, dest, segments):
                Path(dest).parent.mkdir(parents=True, exist_ok=True)
                Path(dest).write_bytes(b"sliced")
                return 90.0

            deps = {
                "fetch_episodes": lambda info: [episode()],
                "download": download,
                "transcribe": transcribe,
                "render_sliced": render_sliced,
                "original_path": lambda info, ep: root / "original.mp3",
                "sliced_path": lambda info, ep: root / "sliced.mp3",
                "record_timing": lambda row: calls["timing"].append(row),
                "safe_title": lambda title: title,
            }
            finished = []
            deps["after_slice"] = lambda name, info, episode: finished.append(episode["id"])
            run_prepare(feed(), ledger, deps)
            run_prepare(feed(), ledger, deps)

            self.assertEqual(finished, [7])
            self.assertEqual(calls["download"], 1)
            self.assertEqual(calls["transcribe"], 1)
            self.assertEqual(len(calls["timing"]), 1)
            self.assertEqual(calls["timing"][0]["podcast"], "Huberman Lab")
            self.assertEqual(calls["timing"][0]["audio_seconds"], 90.0)
            self.assertGreaterEqual(calls["timing"][0]["transcribe_seconds"], 0)
            self.assertGreaterEqual(calls["timing"][0]["slice_seconds"], 0)
            stored = ledger.get(10, 7)
            self.assertTrue(stored["sliced"])
            self.assertFalse(stored["copied_sliced"])

    def test_prepare_passes_publisher_chapters_to_the_slicer(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ledger = EpisodeLedger(root / "ledger.json")
            seen = {}
            chapters = [{"startTime": 10, "title": "[Ad] Mats", "endTime": 40}]

            def download(url, dest):
                Path(dest).parent.mkdir(parents=True, exist_ok=True)
                Path(dest).write_bytes(b"audio")

            def render_sliced(info, source, dest, segments):
                seen["chapters"] = info.get("chapters")
                Path(dest).parent.mkdir(parents=True, exist_ok=True)
                Path(dest).write_bytes(b"sliced")
                return 30.0

            deps = {
                "fetch_episodes": lambda info: [episode()],
                "download": download,
                "transcribe": lambda path: [],
                "load_chapters": lambda episode: chapters,
                "render_sliced": render_sliced,
                "original_path": lambda info, ep: root / "original.mp3",
                "sliced_path": lambda info, ep: root / "sliced.mp3",
                "record_timing": lambda row: None,
                "safe_title": lambda title: title,
            }
            run_prepare(feed(), ledger, deps)
            self.assertEqual(seen["chapters"], chapters)

    def test_prepare_downloads_music_without_transcribing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ledger = EpisodeLedger(root / "ledger.json")
            calls = {"download": 0, "transcribe": 0, "trim": 0}
            music = [("Heldeep Radio", {"id": 10, "category": "Music", "num_episodes": 1, "force_latest": 0, "slice": False})]

            def download(url, dest):
                calls["download"] += 1
                Path(dest).parent.mkdir(parents=True, exist_ok=True)
                Path(dest).write_bytes(b"audio")

            def render_trimmed(info, source, dest):
                calls["trim"] += 1
                calls["info"] = info
                Path(dest).parent.mkdir(parents=True, exist_ok=True)
                Path(dest).write_bytes(b"trimmed")

            deps = {
                "fetch_episodes": lambda info: [episode()],
                "download": download,
                "transcribe": lambda path: calls.__setitem__("transcribe", calls["transcribe"] + 1),
                "render_sliced": lambda info, source, dest, segments: (_ for _ in ()).throw(AssertionError("music was sliced")),
                "render_trimmed": render_trimmed,
                "original_path": lambda info, ep: root / "original.mp3",
                "sliced_path": lambda info, ep: root / "sliced.mp3",
                "trimmed_path": lambda info, ep: root / "trimmed.mp3",
                "record_timing": lambda row: None,
                "safe_title": lambda title: title,
                "after_slice": lambda *args: (_ for _ in ()).throw(AssertionError("music was copied as a slice")),
            }
            run_prepare(music, ledger, deps)
            run_prepare(music, ledger, deps)

            self.assertEqual(calls["download"], 1)
            self.assertEqual(calls["transcribe"], 0)
            self.assertEqual(calls["trim"], 1)
            self.assertEqual(calls["info"]["category"], "Music")
            self.assertEqual(calls["info"]["podcast_name"], "Heldeep Radio")
            self.assertEqual(calls["info"]["episode_title"], "Episode")
            stored = ledger.get(10, 7)
            self.assertFalse(stored["sliced"])
            self.assertEqual(stored["trimmed_path"], str(root / "trimmed.mp3"))

    def test_force_slice_latest_removes_ads_from_the_newest_episode_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ledger = EpisodeLedger(root / "ledger.json")
            calls = {"sliced": [], "trimmed": []}
            shows = [("Up First", {
                "id": 10,
                "category": "News",
                "num_episodes": 2,
                "force_latest": 0,
                "slice": False,
                "force_slice_latest": True,
            })]

            def download(url, dest):
                Path(dest).parent.mkdir(parents=True, exist_ok=True)
                Path(dest).write_bytes(b"audio")

            def render_sliced(info, source, dest, segments):
                calls["sliced"].append(Path(dest).name)
                Path(dest).parent.mkdir(parents=True, exist_ok=True)
                Path(dest).write_bytes(b"sliced")
                return 10

            def render_trimmed(info, source, dest):
                calls["trimmed"].append(Path(dest).name)
                Path(dest).parent.mkdir(parents=True, exist_ok=True)
                Path(dest).write_bytes(b"trimmed")

            deps = {
                "fetch_episodes": lambda info: [episode(9, "New"), episode(8, "Old")],
                "download": download,
                "transcribe": lambda path: [],
                "render_sliced": render_sliced,
                "render_trimmed": render_trimmed,
                "original_path": lambda info, ep: root / f"original-{ep['id']}.mp3",
                "sliced_path": lambda info, ep: root / f"sliced-{ep['id']}.mp3",
                "trimmed_path": lambda info, ep: root / f"trimmed-{ep['id']}.mp3",
                "record_timing": lambda row: None,
                "safe_title": lambda title: title,
            }
            run_prepare(shows, ledger, deps)
            self.assertEqual(calls["sliced"], ["sliced-9.mp3"])
            self.assertEqual(calls["trimmed"], ["trimmed-8.mp3"])
            self.assertTrue(ledger.get(10, 9)["sliced"])
            self.assertFalse(ledger.get(10, 8)["sliced"])

    def test_sync_copies_sliced_audio_and_does_not_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sliced = root / "sliced.mp3"
            sliced.write_bytes(b"sliced-audio")
            drive = root / "drive"
            ledger = EpisodeLedger(root / "ledger.json")
            ledger.update(10, 7, downloaded=True, original_path=str(root / "raw.mp3"), sliced=True, sliced_path=str(sliced), copied_sliced=False, title="Episode")
            calls = {"download": 0, "trim": 0}

            def copy_file(src, dst):
                Path(dst).parent.mkdir(parents=True, exist_ok=True)
                Path(dst).write_bytes(Path(src).read_bytes())

            deps = {
                "fetch_episodes": lambda info: [episode()],
                "download": lambda url, dest: calls.__setitem__("download", calls["download"] + 1),
                "render_trimmed": lambda info, source, dest: calls.__setitem__("trim", calls["trim"] + 1),
                "copy_file": copy_file,
                "prune": lambda category_dir, podcast_name, keep: None,
                "original_path": lambda info, ep: root / "raw.mp3",
                "trimmed_path": lambda info, ep: root / "trimmed.mp3",
                "sliced_path": lambda info, ep: sliced,
                "drive_path": lambda info, ep: drive / "BioHack" / "Huberman Lab - Episode.mp3",
                "safe_title": lambda title: title,
            }
            run_sync(str(drive), feed(), ledger, deps)
            self.assertEqual(calls["download"], 0)
            self.assertEqual(calls["trim"], 0)
            self.assertEqual((drive / "BioHack" / "Huberman Lab - Episode.mp3").read_bytes(), b"sliced-audio")
            self.assertTrue(ledger.get(10, 7)["copied_sliced"])

    def test_sync_notes_the_episode_only_while_the_file_is_copying(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sliced = root / "sliced.mp3"
            sliced.write_bytes(b"sliced-audio")
            drive = root / "drive"
            ledger = EpisodeLedger(root / "ledger.json")
            ledger.update(10, 7, downloaded=True, original_path=str(root / "raw.mp3"), sliced=True, sliced_path=str(sliced), copied_sliced=False, title="Episode")
            notes = []
            seen_during_copy = []

            def copy_file(src, dst):
                seen_during_copy.append(list(notes))
                Path(dst).parent.mkdir(parents=True, exist_ok=True)
                Path(dst).write_bytes(Path(src).read_bytes())

            def note_copy(show, title):
                notes.append((show, title))

            deps = {
                "fetch_episodes": lambda info: [episode()],
                "download": lambda url, dest: None,
                "render_trimmed": lambda info, source, dest: None,
                "copy_file": copy_file,
                "note_copy": note_copy,
                "prune": lambda category_dir, podcast_name, keep: None,
                "original_path": lambda info, ep: root / "raw.mp3",
                "trimmed_path": lambda info, ep: root / "trimmed.mp3",
                "sliced_path": lambda info, ep: sliced,
                "drive_path": lambda info, ep: drive / "BioHack" / "Huberman Lab - Episode.mp3",
                "safe_title": lambda title: title,
            }
            run_sync(str(drive), feed(), ledger, deps)
            self.assertEqual(seen_during_copy, [[("Huberman Lab", "Episode")]])
            self.assertEqual(notes, [("Huberman Lab", "Episode"), (None, None)])

    def test_sync_clears_the_copy_note_when_the_copy_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sliced = root / "sliced.mp3"
            sliced.write_bytes(b"sliced-audio")
            ledger = EpisodeLedger(root / "ledger.json")
            ledger.update(10, 7, downloaded=True, original_path=str(root / "raw.mp3"), sliced=True, sliced_path=str(sliced), copied_sliced=False, title="Episode")
            notes = []

            def copy_file(src, dst):
                raise OSError("disk full")

            deps = {
                "fetch_episodes": lambda info: [episode()],
                "download": lambda url, dest: None,
                "render_trimmed": lambda info, source, dest: None,
                "copy_file": copy_file,
                "note_copy": lambda show, title: notes.append((show, title)),
                "prune": lambda category_dir, podcast_name, keep: None,
                "original_path": lambda info, ep: root / "raw.mp3",
                "trimmed_path": lambda info, ep: root / "trimmed.mp3",
                "sliced_path": lambda info, ep: sliced,
                "drive_path": lambda info, ep: root / "drive" / "episode.mp3",
                "safe_title": lambda title: title,
            }
            run_sync(str(root / "drive"), feed(), ledger, deps)
            self.assertEqual(notes, [("Huberman Lab", "Episode"), (None, None)])

    def test_sync_downloads_and_trims_when_the_episode_is_new(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            drive = root / "drive"
            ledger = EpisodeLedger(root / "ledger.json")
            calls = {"download": 0, "trim": 0}

            def download(url, dest):
                calls["download"] += 1
                Path(dest).parent.mkdir(parents=True, exist_ok=True)
                Path(dest).write_bytes(b"raw")

            def render_trimmed(info, source, dest):
                calls["trim"] += 1
                Path(dest).parent.mkdir(parents=True, exist_ok=True)
                Path(dest).write_bytes(b"trimmed")

            def copy_file(src, dst):
                Path(dst).parent.mkdir(parents=True, exist_ok=True)
                Path(dst).write_bytes(Path(src).read_bytes())

            music = [("Heldeep Radio", {"id": 10, "category": "Music", "num_episodes": 1, "force_latest": 0, "slice": False})]
            deps = {
                "fetch_episodes": lambda info: [episode()],
                "download": download,
                "render_trimmed": render_trimmed,
                "copy_file": copy_file,
                "prune": lambda category_dir, podcast_name, keep: None,
                "original_path": lambda info, ep: root / "raw.mp3",
                "trimmed_path": lambda info, ep: root / "trimmed.mp3",
                "sliced_path": lambda info, ep: root / "sliced.mp3",
                "drive_path": lambda info, ep: drive / "BioHack" / "Huberman Lab - Episode.mp3",
                "safe_title": lambda title: title,
            }
            run_sync(str(drive), music, ledger, deps)
            self.assertEqual(calls["download"], 1)
            self.assertEqual(calls["trim"], 1)
            self.assertEqual((drive / "BioHack" / "Huberman Lab - Episode.mp3").read_bytes(), b"trimmed")
            stored = ledger.get(10, 7)
            self.assertTrue(stored["downloaded"])
            self.assertFalse(stored["sliced"])

    def test_sync_slices_a_new_spoken_episode_before_copying_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            drive = root / "drive"
            ledger = EpisodeLedger(root / "ledger.json")
            calls = {"trim": 0}

            def download(url, dest):
                Path(dest).parent.mkdir(parents=True, exist_ok=True)
                Path(dest).write_bytes(b"raw")

            def render_sliced(info, source, dest, segments):
                Path(dest).parent.mkdir(parents=True, exist_ok=True)
                Path(dest).write_bytes(b"sliced")
                return 40

            def render_trimmed(info, source, dest):
                calls["trim"] += 1

            def copy_file(src, dst):
                Path(dst).parent.mkdir(parents=True, exist_ok=True)
                Path(dst).write_bytes(Path(src).read_bytes())

            deps = {
                "fetch_episodes": lambda info: [episode()],
                "download": download,
                "transcribe": lambda path: [],
                "render_sliced": render_sliced,
                "render_trimmed": render_trimmed,
                "record_timing": lambda row: None,
                "copy_file": copy_file,
                "prune": lambda category_dir, podcast_name, keep: None,
                "original_path": lambda info, ep: root / "raw.mp3",
                "trimmed_path": lambda info, ep: root / "trimmed.mp3",
                "sliced_path": lambda info, ep: root / "sliced.mp3",
                "drive_path": lambda info, ep: drive / "BioHack" / "Huberman Lab - Episode.mp3",
                "safe_title": lambda title: title,
            }
            run_sync(str(drive), feed(), ledger, deps)
            self.assertEqual(calls["trim"], 0)
            self.assertEqual((drive / "BioHack" / "Huberman Lab - Episode.mp3").read_bytes(), b"sliced")
            self.assertTrue(ledger.get(10, 7)["sliced"])
            self.assertTrue(ledger.get(10, 7)["copied_sliced"])

    def test_sync_names_the_stage_while_a_spoken_episode_is_prepared(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            drive = root / "drive"
            ledger = EpisodeLedger(root / "ledger.json")
            progress = []
            seen = {}

            def note_progress(show, title, stage):
                progress.append((show, title, stage))

            def transcribe(path):
                seen["transcribe"] = list(progress)
                return []

            def render_sliced(info, source, dest, segments):
                seen["slice"] = list(progress)
                Path(dest).parent.mkdir(parents=True, exist_ok=True)
                Path(dest).write_bytes(b"sliced")
                return 40

            def copy_file(src, dst):
                seen["copy"] = list(progress)
                Path(dst).parent.mkdir(parents=True, exist_ok=True)
                Path(dst).write_bytes(Path(src).read_bytes())

            deps = {
                "fetch_episodes": lambda info: [episode()],
                "download": lambda url, dest: Path(dest).write_bytes(b"raw"),
                "transcribe": transcribe,
                "render_sliced": render_sliced,
                "render_trimmed": lambda info, source, dest: None,
                "record_timing": lambda row: None,
                "copy_file": copy_file,
                "note_progress": note_progress,
                "prune": lambda category_dir, podcast_name, keep: None,
                "original_path": lambda info, ep: root / "raw.mp3",
                "trimmed_path": lambda info, ep: root / "trimmed.mp3",
                "sliced_path": lambda info, ep: root / "sliced.mp3",
                "drive_path": lambda info, ep: drive / "BioHack" / "Huberman Lab - Episode.mp3",
                "safe_title": lambda title: title,
            }
            run_sync(str(drive), feed(), ledger, deps)
            self.assertEqual(seen["transcribe"][-1], ("Huberman Lab", "Episode", "Transcribing"))
            self.assertEqual(seen["slice"][-1], ("Huberman Lab", "Episode", "Slicing"))
            self.assertEqual(seen["copy"][-1], (None, None, None))
            self.assertIn(("Huberman Lab", "Episode", "Downloading"), seen["transcribe"])

    def test_sync_replaces_a_trimmed_headphone_file_with_the_slice(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            drive = root / "drive"
            dest = drive / "BioHack" / "Huberman Lab - Episode.mp3"
            dest.parent.mkdir(parents=True)
            dest.write_bytes(b"earlier-trim")
            original = root / "raw.mp3"
            original.write_bytes(b"raw")
            ledger = EpisodeLedger(root / "ledger.json")
            ledger.update(
                10, 7,
                downloaded=True,
                original_path=str(original),
                sliced=False,
                copied_sliced=False,
                title="Episode",
            )

            def render_sliced(info, source, dest_path, segments):
                Path(dest_path).parent.mkdir(parents=True, exist_ok=True)
                Path(dest_path).write_bytes(b"sliced")
                return 40

            def copy_file(src, dst):
                Path(dst).parent.mkdir(parents=True, exist_ok=True)
                Path(dst).write_bytes(Path(src).read_bytes())

            deps = {
                "fetch_episodes": lambda info: [episode()],
                "download": lambda url, dest: None,
                "transcribe": lambda path: [],
                "render_sliced": render_sliced,
                "render_trimmed": lambda info, source, dest: (_ for _ in ()).throw(AssertionError("trimmed instead of sliced")),
                "record_timing": lambda row: None,
                "copy_file": copy_file,
                "prune": lambda category_dir, podcast_name, keep: None,
                "original_path": lambda info, ep: original,
                "trimmed_path": lambda info, ep: root / "trimmed.mp3",
                "sliced_path": lambda info, ep: root / "sliced.mp3",
                "drive_path": lambda info, ep: dest,
                "safe_title": lambda title: title,
                "last_run": 99999,
            }
            run_sync(str(drive), feed(), ledger, deps)
            self.assertEqual(dest.read_bytes(), b"sliced")
            self.assertTrue(ledger.get(10, 7)["copied_sliced"])

    def test_sync_leaves_an_episode_published_before_the_last_headphone_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            drive = root / "drive"
            ledger = EpisodeLedger(root / "ledger.json")
            calls = {"copy": 0}

            deps = {
                "fetch_episodes": lambda info: [episode()],
                "download": lambda url, dest: calls.__setitem__("copy", calls["copy"] + 1),
                "render_trimmed": lambda info, source, dest: calls.__setitem__("copy", calls["copy"] + 1),
                "copy_file": lambda src, dst: calls.__setitem__("copy", calls["copy"] + 1),
                "prune": lambda category_dir, podcast_name, keep: None,
                "original_path": lambda info, ep: root / "raw.mp3",
                "trimmed_path": lambda info, ep: root / "trimmed.mp3",
                "sliced_path": lambda info, ep: root / "sliced.mp3",
                "drive_path": lambda info, ep: drive / "BioHack" / "Huberman Lab - Episode.mp3",
                "safe_title": lambda title: title,
                "last_run": 99999,
            }
            self.assertTrue(run_sync(str(drive), feed(), ledger, deps))
            self.assertEqual(calls["copy"], 0)
            self.assertFalse((drive / "BioHack" / "Huberman Lab - Episode.mp3").exists())

    def test_sync_reports_when_a_show_cannot_be_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ledger = EpisodeLedger(root / "ledger.json")

            def fetch_episodes(info):
                raise OSError("Failed to resolve 'api.podcastindex.org'")

            deps = {
                "fetch_episodes": fetch_episodes,
                "download": lambda url, dest: None,
                "render_trimmed": lambda info, source, dest: None,
                "copy_file": lambda src, dst: None,
                "prune": lambda category_dir, podcast_name, keep: None,
                "original_path": lambda info, ep: root / "raw.mp3",
                "trimmed_path": lambda info, ep: root / "trimmed.mp3",
                "sliced_path": lambda info, ep: root / "sliced.mp3",
                "drive_path": lambda info, ep: root / "drive" / "episode.mp3",
                "safe_title": lambda title: title,
                "last_run": 0,
            }
            self.assertFalse(run_sync(str(root / "drive"), feed(), ledger, deps))

    def test_sync_leaves_a_file_that_is_already_on_the_headphones(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sliced = root / "sliced.mp3"
            sliced.write_bytes(b"sliced-audio")
            drive = root / "drive"
            dest = drive / "BioHack" / "Huberman Lab - Episode.mp3"
            dest.parent.mkdir(parents=True)
            dest.write_bytes(b"already-there")
            ledger = EpisodeLedger(root / "ledger.json")
            ledger.update(10, 7, downloaded=True, original_path=str(root / "raw.mp3"), sliced=True, sliced_path=str(sliced), copied_sliced=True, title="Episode")
            calls = {"copy": 0}

            deps = {
                "fetch_episodes": lambda info: [episode()],
                "download": lambda url, dest: None,
                "render_trimmed": lambda info, source, dest: None,
                "copy_file": lambda src, dst: calls.__setitem__("copy", calls["copy"] + 1),
                "prune": lambda category_dir, podcast_name, keep: None,
                "original_path": lambda info, ep: root / "raw.mp3",
                "trimmed_path": lambda info, ep: root / "trimmed.mp3",
                "sliced_path": lambda info, ep: sliced,
                "drive_path": lambda info, ep: dest,
                "safe_title": lambda title: title,
                "last_run": 0,
            }
            run_sync(str(drive), feed(), ledger, deps)
            self.assertEqual(calls["copy"], 0)
            self.assertEqual(dest.read_bytes(), b"already-there")
            self.assertTrue(ledger.get(10, 7)["copied_sliced"])

    def test_sync_replaces_the_headphone_file_after_new_processing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sliced = root / "sliced.mp3"
            sliced.write_bytes(b"sliced-audio")
            drive = root / "drive"
            dest = drive / "BioHack" / "Huberman Lab - Episode.mp3"
            dest.parent.mkdir(parents=True)
            dest.write_bytes(b"earlier-trim")
            ledger = EpisodeLedger(root / "ledger.json")
            ledger.update(10, 7, downloaded=True, original_path=str(root / "raw.mp3"), sliced=True, sliced_path=str(sliced), copied_sliced=False, title="Episode")

            def copy_file(src, dst):
                Path(dst).parent.mkdir(parents=True, exist_ok=True)
                Path(dst).write_bytes(Path(src).read_bytes())

            deps = {
                "fetch_episodes": lambda info: [episode()],
                "download": lambda url, dest: None,
                "render_trimmed": lambda info, source, dest: None,
                "copy_file": copy_file,
                "prune": lambda category_dir, podcast_name, keep: None,
                "original_path": lambda info, ep: root / "raw.mp3",
                "trimmed_path": lambda info, ep: root / "trimmed.mp3",
                "sliced_path": lambda info, ep: sliced,
                "drive_path": lambda info, ep: dest,
                "safe_title": lambda title: title,
                "last_run": 99999,
            }
            run_sync(str(drive), feed(), ledger, deps)
            self.assertEqual(dest.read_bytes(), b"sliced-audio")
            self.assertTrue(ledger.get(10, 7)["copied_sliced"])

    def test_sync_leaves_an_episode_the_listener_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            drive = root / "drive"
            dest = drive / "BioHack" / "Huberman Lab - Episode.mp3"
            ledger = EpisodeLedger(root / "ledger.json")
            calls = {"copy": 0}
            deps = {
                "fetch_episodes": lambda info: [episode()],
                "download": lambda url, dest: calls.__setitem__("copy", calls["copy"] + 1),
                "render_trimmed": lambda info, source, dest: calls.__setitem__("copy", calls["copy"] + 1),
                "copy_file": lambda src, dst: calls.__setitem__("copy", calls["copy"] + 1),
                "prune": lambda category_dir, podcast_name, keep: None,
                "original_path": lambda info, ep: root / "raw.mp3",
                "trimmed_path": lambda info, ep: root / "trimmed.mp3",
                "sliced_path": lambda info, ep: root / "sliced.mp3",
                "drive_path": lambda info, ep: dest,
                "drive_root": drive,
                "safe_title": lambda title: title,
                "last_run": 0,
                "removed": {"BioHack/Huberman Lab - Episode.mp3"},
            }
            run_sync(str(drive), feed(), ledger, deps)
            self.assertEqual(calls["copy"], 0)
            self.assertFalse(dest.exists())

    def test_needs_copy_flag_tracks_unsynced_slices(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ledger = EpisodeLedger(root / "ledger.json")
            flag = root / "needs_copy"
            ledger.update(10, 7, sliced=True, sliced_path=str(root / "sliced.mp3"), copied_sliced=False)
            refresh_needs_copy(ledger, flag)
            self.assertTrue(flag.exists())
            ledger.update(10, 7, copied_sliced=True)
            refresh_needs_copy(ledger, flag)
            self.assertFalse(flag.exists())

    def test_local_archive_keeps_two_weeks_and_the_newest_episode(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            now = 1_800_000_000
            day = 24 * 60 * 60
            old = now - 20 * day
            recent = now - 3 * day
            ledger = EpisodeLedger(root / "ledger.json")
            old_daily = root / "originals" / "1" / "old.mp3"
            recent_daily = root / "sliced" / "News" / "recent.mp3"
            only_old = root / "trimmed" / "Music" / "only.mp3"
            orphan = root / "comparisons" / "9" / "original.mp3"
            fresh_orphan = root / "trimmed" / "News" / "loose.mp3"
            for path in (old_daily, recent_daily, only_old, orphan, fresh_orphan):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"audio")
            ledger.update(1, 1, published=old, original_path=str(old_daily))
            ledger.update(1, 2, published=recent, sliced_path=str(recent_daily))
            ledger.update(2, 3, published=old, trimmed_path=str(only_old))
            os.utime(orphan, (old, old))
            os.utime(fresh_orphan, (now, now))
            (root / "needs_copy").write_text("1\n")
            timing = root / "timing.jsonl"
            old_at = datetime.fromtimestamp(old, timezone.utc).isoformat()
            recent_at = datetime.fromtimestamp(recent, timezone.utc).isoformat()
            timing.write_text(json.dumps({"at": old_at}) + "\n" + json.dumps({"at": recent_at}) + "\n")

            prune_local_archive(ledger, root, now=now)

            self.assertFalse(old_daily.exists())
            self.assertTrue(recent_daily.exists())
            self.assertTrue(only_old.exists())
            self.assertFalse(orphan.exists())
            self.assertTrue(fresh_orphan.exists())
            self.assertIsNone(ledger.get(1, 1))
            self.assertIsNotNone(ledger.get(1, 2))
            self.assertIsNotNone(ledger.get(2, 3))
            self.assertTrue((root / "needs_copy").exists())
            kept = [json.loads(line)["at"] for line in timing.read_text().splitlines()]
            self.assertEqual(kept, [recent_at])


if __name__ == "__main__":
    unittest.main()
