import pathlib
import subprocess
import sys
import tempfile
import unittest

from python.runfiles import Runfiles


RUNFILES = Runfiles.Create()
HARNESS = pathlib.Path(RUNFILES.Rlocation(sys.argv.pop(1)))
PAYLOAD = pathlib.Path(RUNFILES.Rlocation(sys.argv.pop(1)))


class UninstallerPayloadProbeTest(unittest.TestCase):
    def test_uninstaller_can_offer_components_and_install_embedded_payload(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as destination:
            uninstaller = pathlib.Path(temp) / "Uninstall.exe"
            output = pathlib.Path(temp) / "harness.out"
            payload = pathlib.Path(destination) / "payload.txt"
            result = subprocess.run(
                [str(HARNESS), "/S", f"/harness_uninstaller={uninstaller}", f"/output={output}"],
                capture_output=True,
                text=True,
                timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(uninstaller.is_file())

            command = (
                subprocess.list2cmdline([
                    str(uninstaller),
                    "/S",
                    f"/PROBE_DIR={destination}",
                    f"/output={output}",
                ])
                + f" _?={temp}"
            )
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(payload.is_file(), result.stdout + result.stderr)
            self.assertEqual(payload.read_bytes(), PAYLOAD.read_bytes())


if __name__ == "__main__":
    unittest.main()
