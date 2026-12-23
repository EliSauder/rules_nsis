import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
import winreg

from python.runfiles import Runfiles


INSTALLER = Runfiles.Create().Rlocation(sys.argv.pop(1))


class ModifyInstallerTest(unittest.TestCase):
    def test_modify_and_legacy_refusal(self):
        test_id = str(uuid.uuid4())
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp) / "install"
            setup = root / ".rules_nsis" / "setup.exe"
            common = ["/S", f"/TESTID={test_id}"]

            def run(executable, *args, directory=None):
                command = subprocess.list2cmdline([str(executable), *common, *args])
                if directory is not None:
                    command += f" /D={directory}"
                return subprocess.run(command, capture_output=True, text=True, timeout=120)

            try:
                setup.parent.mkdir(parents=True)
                setup.write_text("existing user data", encoding="utf-8")
                result = run(INSTALLER, directory=root)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(setup.read_text(encoding="utf-8"), "existing user data")
                self.assertFalse((root / "first" / "README.md").exists())
                setup.unlink()
                setup.parent.rmdir()

                result = run(INSTALLER, "/O:install_settings.port=9000", directory=root)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue((root / "first" / "README.md").is_file())
                self.assertFalse((root / "second" / "README.md").exists())
                self.assertTrue(setup.is_file())
                sentinel = root / "user-data.txt"
                sentinel.write_text("keep", encoding="utf-8")

                result = run(setup, "/MODIFY", "/COMPONENTS=+modify_second,-modify_first",
                             "/O:install_settings.port=9001")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertFalse((root / "first" / "README.md").exists())
                self.assertTrue((root / "second" / "README.md").is_file())
                self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep")
                shortcut = root / "links" / "Modify test.lnk"
                self.assertTrue(shortcut.is_file())

                result = run(setup, "/MODIFY", "/O:install_settings.port=9002",
                             "/O:shortcuts.enabled=0")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertFalse((root / "first" / "README.md").exists())
                self.assertTrue((root / "second" / "README.md").is_file())
                registry_details = []
                for registry_view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
                    for child in ("Components", "Shortcuts\\modify_second", "Options"):
                        try:
                            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                                f"Software\\Modify Test\\{child}\\{test_id}",
                                                0, winreg.KEY_READ | registry_view) as key:
                                values = [winreg.EnumValue(key, i)
                                          for i in range(winreg.QueryInfoKey(key)[1])]
                                registry_details.append((registry_view, child, values))
                        except FileNotFoundError:
                            pass
                self.assertFalse(shortcut.exists(), f"{result.stdout}\n{registry_details}")

                base = r"Software\Modify Test"
                for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
                    try:
                        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, f"{base}\\{test_id}",
                                             0, winreg.KEY_ALL_ACCESS | view)
                        break
                    except FileNotFoundError:
                        continue
                else:
                    self.fail("Product registry key not found")
                with key:
                    self.assertEqual(winreg.QueryValueEx(key, "ComponentStateVersion")[0], "1")
                    winreg.DeleteValue(key, "ComponentStateVersion")
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, f"{base}\\Options\\{test_id}",
                                    0, winreg.KEY_READ | view) as options:
                    self.assertEqual(winreg.QueryValueEx(options, "install_settings.port")[0], 9002)
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, f"{base}\\Components\\{test_id}",
                                    0, winreg.KEY_READ | view) as components:
                    self.assertEqual(winreg.QueryValueEx(components, "modify_first")[0], "0")
                    self.assertEqual(winreg.QueryValueEx(components, "modify_second")[0], "1")
                uninstall_key = (
                    r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
                    rf"\{{6A0A9D2D-90A0-4BBB-AC3E-D6AC09747424}}\{test_id}"
                )
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, uninstall_key,
                                    0, winreg.KEY_READ | view) as registration:
                    self.assertEqual(winreg.QueryValueEx(registration, "NoModify")[0], 0)
                    self.assertEqual(winreg.QueryValueEx(registration, "ModifyPath")[0],
                                     f'"{setup}" /MODIFY')

                result = run(setup, "/MODIFY", "/COMPONENTS=+modify_first,-modify_second")
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse((root / "first" / "README.md").exists())
                self.assertTrue((root / "second" / "README.md").is_file())
                self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep")
            finally:
                uninstaller = root / "Uninstall.exe"
                if uninstaller.exists():
                    copied_uninstaller = pathlib.Path(temp) / "Uninstall.exe"
                    shutil.copy(uninstaller, copied_uninstaller)
                    command = subprocess.list2cmdline([str(copied_uninstaller), *common])
                    result = subprocess.run(command + f" _?={root}", capture_output=True,
                                            text=True, timeout=120)
                    self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
