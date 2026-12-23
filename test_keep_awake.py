import os
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import podcastsToShokz


class KeepMacAwakeTest(unittest.TestCase):
    def test_starts_caffeinate_for_this_process_and_stops_it_afterward(self):
        process = Mock()
        process.poll.return_value = None
        with (
            patch("podcastsToShokz.os.path.isfile", return_value=True),
            patch("podcastsToShokz.os.access", return_value=True),
            patch("podcastsToShokz.subprocess.Popen", return_value=process) as popen,
        ):
            with podcastsToShokz.keep_mac_awake():
                popen.assert_called_once_with(
                    ["/usr/bin/caffeinate", "-i", "-m", "-s", "-w", str(os.getpid())],
                    stdout=podcastsToShokz.subprocess.DEVNULL,
                    stderr=podcastsToShokz.subprocess.DEVNULL,
                )
                process.terminate.assert_not_called()
        process.terminate.assert_called_once()
        process.wait.assert_called_once()

    def test_job_still_runs_when_caffeinate_is_missing(self):
        ran = []
        with (
            patch("podcastsToShokz.os.path.isfile", return_value=False),
            patch("podcastsToShokz.subprocess.Popen") as popen,
        ):
            with podcastsToShokz.keep_mac_awake():
                ran.append(True)
        self.assertEqual(ran, [True])
        popen.assert_not_called()

    def test_job_still_runs_when_caffeinate_cannot_start(self):
        ran = []
        with (
            patch("podcastsToShokz.os.path.isfile", return_value=True),
            patch("podcastsToShokz.os.access", return_value=True),
            patch("podcastsToShokz.subprocess.Popen", side_effect=OSError("nope")),
        ):
            with podcastsToShokz.keep_mac_awake():
                ran.append(True)
        self.assertEqual(ran, [True])

    def test_cli_keeps_the_mac_awake_for_prepare_copy_and_trim(self):
        text = Path(podcastsToShokz.__file__).read_text()
        source = text[text.index('if __name__ == "__main__":') :]
        self.assertIn("with keep_mac_awake():", source)


if __name__ == "__main__":
    unittest.main()
