"""Runs updater.ps1 on throwaway profiles, with a local folder in place of GitHub. Windows only.

    python tests/test_updater.py
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import publish_mod  # noqa: E402

QUARK = '''# comment with a { brace
management {
    B:"Chest buttons"=false
    B:"Ctrl-click an item to favorite it. Favorited items aren't stored by the other features here"=false
    B:"Store to chests"=false

    "store to chests" {
        B:"Invert button"=false
    }

    "chest buttons" {
        S:"Dropoff Enabled Blocks" <
            minecraft:chest
         >
        S:"Forced GUIs" <
         >

        deposit {
            B:Enabled=false
            I:"X Position"=-18
        }

        smart_deposit {
            B:Enabled=true
        }

        restock {
            B:Enabled=false
        }

        extract {
            B:Enabled=false
        }

        sort {
            B:Enabled=false
        }
    }
}
other {
    B:"Chest buttons"=false
    S:name=caf\xe9
}
'''
QUARK_DONE = QUARK
for _old in ('B:"Chest buttons"', 'other features here"', 'B:"Store to chests"', 'B:"Invert button"'):
    QUARK_DONE = QUARK_DONE.replace(_old + "=false", _old + "=true", 1)
QUARK_DONE = QUARK_DONE.replace("B:Enabled=false", "B:Enabled=true", 3).replace(
    "minecraft:chest\n", "minecraft:chest\n            quark:custom_chest\n            quark:custom_chest_trap\n")

BACKPACKS = '''general {
    server {
        B:"Enable Machine Interaction"=false

        # If enabled, allows players to open their own equipped backpack
        B:"Enable Self Interaction"=false
    }

    client {
        B:"Enable Self Interaction"=false
    }
}
'''
BACKPACKS_DONE = BACKPACKS.replace('Self Interaction"=false', 'Self Interaction"=true', 1)
CONFIGS = ["config/quark.cfg", "config/wearablebackpacks.cfg"]
NAMES = "config/warriorcompanion/settings.cfg"  # not in the throwaway profiles, so the updater makes it
NAMES_NEW = 'server {\n    S:"%s"=%s\n}\n'.replace("server", '"server"')


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="updater test ")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.manifest = json.loads((ROOT / "manifest.json").read_text("utf-8"))
        self.manifest.update(mods=[], update=1)
        self.game = self.make_profile("Our server")

    def make_profile(self, name, parent="curseforge/minecraft/Instances", quark=QUARK):
        game = self.root / "home" / parent / name
        (game / "mods").mkdir(parents=True)
        (game / "config").mkdir()
        (game / "mods/grapplemod-1.12.2-v12.3.jar").write_bytes(b"grapple")
        (game / "mods/other-1.0.jar").write_bytes(b"other")
        (game / "config/quark.cfg").write_bytes(quark.encode("latin-1"))
        (game / "config/wearablebackpacks.cfg").write_bytes(BACKPACKS.encode())
        return game

    def add_mod(self, version="1.0.1", name="testmod", **extra):
        file = f"{name}-{version}.jar"
        data = f"{name} {version}".encode()
        (self.source / file).write_bytes(data)
        self.manifest["mods"].append({
            "id": name, "version": version, "name": name.title(), "about": "It is nice.", "optional": False,
            "file": file, "url": self.source.as_uri() + "/" + file,
            "sha256": hashlib.sha256(data).hexdigest(), "replaces": [name + "-*.jar"], **extra})

    def run_updater(self, *answers, profile=None, code=0):
        (self.source / "manifest.json").write_text(json.dumps(self.manifest), "utf-8")
        home = self.root / "home"
        env = {**os.environ, "USERPROFILE": str(home), "APPDATA": str(home / "appdata")}
        command = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "updater.ps1"),
                   "-Source", self.source.as_uri() + "/", "-StateFolder", str(self.root / "state")]
        if profile:
            command += ["-ProfilePath", str(profile)]
        result = subprocess.run(command, input="".join(a + "\n" for a in answers), env=env, text=True,
                                capture_output=True, timeout=50)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout

    def jars(self, game=None):
        return sorted(p.name for p in ((game or self.game) / "mods").iterdir())

    def quark(self):
        return (self.game / "config/quark.cfg").read_bytes().decode("latin-1")

    def marker(self):
        file = self.game / "config/rlcraft-updates.txt"
        return file.read_text() if file.exists() else None

    def backups(self):
        return sorted(p.relative_to(self.game / "updater-backup").as_posix().split("/", 1)[1]
                      for p in (self.game / "updater-backup").rglob("*") if p.is_file())


class UpdaterTest(Case):
    def test_first_run_then_up_to_date(self):
        self.add_mod()
        out = self.run_updater("1")
        self.assertIn("Done.", out)
        self.assertEqual(self.jars(), ["grapplemod-1.12.2-v12.3.jar", "other-1.0.jar", "testmod-1.0.1.jar"])
        self.assertEqual(self.quark(), QUARK_DONE)
        self.assertEqual((self.game / "config/wearablebackpacks.cfg").read_bytes(), BACKPACKS_DONE.encode())
        self.assertEqual(self.marker(), "1")
        self.assertEqual(self.backups(), CONFIGS)
        # The second run remembers the profile and changes nothing
        out = self.run_updater("")
        self.assertIn("already up to date", out)
        self.manifest["update"] = 12
        self.run_updater("")
        self.assertEqual(self.marker(), "12")
        self.assertEqual(self.backups(), CONFIGS)

    def test_replaces_old_versions_only(self):
        for name in ("testmod-1.0.0.jar", "testmod-0.9.jar", "testmodextra-1.jar", "testmod-0.1.jar.disabled"):
            (self.game / "mods" / name).write_bytes(name.encode())
        self.add_mod()
        self.run_updater(profile=self.game)
        self.assertEqual(self.jars(), ["grapplemod-1.12.2-v12.3.jar", "other-1.0.jar", "testmod-0.1.jar.disabled",
                                       "testmod-1.0.1.jar", "testmodextra-1.jar"])
        self.assertEqual(self.backups(), CONFIGS + ["mods/testmod-0.9.jar", "mods/testmod-1.0.0.jar"])

    def test_removes_duplicate_when_new_version_is_there(self):
        self.add_mod()
        (self.game / "mods/testmod-1.0.1.jar").write_bytes(b"testmod 1.0.1")
        (self.game / "mods/testmod-1.0.0.jar").write_bytes(b"old")
        self.run_updater(profile=self.game)
        self.assertNotIn("testmod-1.0.0.jar", self.jars())
        self.assertIn("testmod-1.0.1.jar", self.jars())

    def test_repairs_damaged_jar(self):
        self.add_mod()
        (self.game / "mods/testmod-1.0.1.jar").write_bytes(b"cut off")
        self.run_updater(profile=self.game)
        self.assertEqual((self.game / "mods/testmod-1.0.1.jar").read_bytes(), b"testmod 1.0.1")

    def test_bad_download_changes_nothing(self):
        self.add_mod(name="good")
        self.add_mod(sha256="0" * 64)
        (self.game / "mods/good-0.1.jar").write_bytes(b"old")
        before = self.jars()
        out = self.run_updater(profile=self.game, code=1)
        self.assertIn("did not download correctly", out)
        self.assertIsNone(self.marker())
        self.assertEqual(self.jars(), before)
        self.assertEqual(self.quark(), QUARK)

    def test_missing_download_changes_nothing(self):
        self.add_mod()
        (self.source / "testmod-1.0.1.jar").unlink()
        self.assertIn("Could not download", self.run_updater(profile=self.game, code=1))
        self.assertEqual(self.quark(), QUARK)

    def test_failure_halfway_is_undone(self):
        self.add_mod(name="first")
        self.add_mod()
        (self.game / "mods/first-0.1.jar").write_bytes(b"old")
        (self.game / "mods/testmod-1.0.1.jar").mkdir()  # makes the second install fail
        before = self.jars()
        self.run_updater(profile=self.game, code=1)
        self.assertEqual(self.jars(), before)
        self.assertEqual((self.game / "mods/first-0.1.jar").read_bytes(), b"old")
        self.assertEqual(self.quark(), QUARK)

    def test_waits_for_minecraft_to_close(self):
        self.add_mod()
        with open(self.game / "mods/other-1.0.jar", "rb"):
            out = self.run_updater("", "q", profile=self.game)
        self.assertEqual(out.count("Minecraft is open"), 2)
        self.assertNotIn("testmod-1.0.1.jar", self.jars())

    def test_unknown_config_is_left_alone_but_mods_update(self):
        text = QUARK.replace('B:"Invert button"=false', "")
        (self.game / "config/quark.cfg").write_bytes(text.encode("latin-1"))
        self.add_mod()
        out = self.run_updater(profile=self.game, code=1)
        self.assertIn("Invert button", out)
        self.assertIsNone(self.marker())
        self.assertIn("testmod-1.0.1.jar", self.jars())
        self.assertEqual(self.quark(), text)

    def test_missing_settings_are_added(self):
        wanted = next(c for c in self.manifest["configs"] if c["file"] == NAMES)["set"]
        self.assertEqual([w["path"] for w in wanted], ["server|name", "server|bruteName"])
        first, second = (NAMES_NEW % (w["path"].split("|")[1], w["value"]) for w in wanted)
        self.assertIn("is now", self.run_updater(profile=self.game))
        file = self.game / NAMES
        self.assertEqual(file.read_bytes().decode(), first + second)
        self.assertIn("already up to date", self.run_updater(profile=self.game))
        # From before the second one existed, with Windows line endings
        old = "client {\n    B:showName=true\n}\n\nserver {\n    I:idleSeconds=240\n    S:name=Warrior\n}\n".replace("\n", "\r\n")
        file.write_bytes(old.encode())
        self.run_updater(profile=self.game)
        self.assertEqual(file.read_bytes().decode(), old.replace("Warrior", wanted[0]["value"]) + second.replace("\n", "\r\n"))
        self.assertIn(NAMES, self.backups())

    def test_a_new_settings_file_is_taken_away_when_something_fails(self):
        later = {"name": "Later", "file": "config/later.cfg", "set": [{"path": "a|b", "value": "1", "add": "I"}]}
        self.manifest["configs"].append(later)
        (self.game / "config/later.cfg").mkdir()  # can't be written
        self.run_updater(profile=self.game, code=1)
        self.assertFalse((self.game / NAMES).exists())
        self.assertEqual(self.quark(), QUARK)

    def test_windows_line_endings_are_kept(self):
        (self.game / "config/quark.cfg").write_bytes(QUARK.replace("\n", "\r\n").encode("latin-1"))
        self.run_updater(profile=self.game)
        self.assertEqual(self.quark(), QUARK_DONE.replace("\n", "\r\n"))

    def test_optional_mod_is_asked_once(self):
        self.add_mod(optional=True)
        self.add_mod(name="wanted", optional=True)
        self.assertIn("Optional: Testmod.", self.run_updater("1", "", "n", "y"))
        self.assertIn("wanted-1.0.1.jar", self.jars())
        self.assertNotIn("testmod-1.0.1.jar", self.jars())
        self.assertNotIn("Optional:", self.run_updater(""))
        self.run_updater("c", "1", "y", "y")
        self.assertIn("testmod-1.0.1.jar", self.jars())

    def test_picker_lists_only_matching_profiles_and_finds_prism(self):
        prism = self.make_profile("rl/.minecraft", parent="appdata/PrismLauncher/instances")
        (prism.parent / "instance.cfg").write_text("name=Prism pack\n")
        (prism / "logs").mkdir()
        (prism / "logs/latest.log").write_text("x")
        vanilla = self.make_profile("Vanilla")
        (vanilla / "mods/grapplemod-1.12.2-v12.3.jar").unlink()
        self.add_mod()
        out = self.run_updater("9", "1")
        self.assertIn("1. Prism pack  [Prism", out)
        self.assertIn("2. Our server  [CurseForge", out)
        self.assertNotIn("Vanilla", out)
        self.assertIn("testmod-1.0.1.jar", self.jars(prism))
        self.assertNotIn("testmod-1.0.1.jar", self.jars())

    def test_cancel_and_wrong_folder(self):
        self.assertIn("Cancelled", self.run_updater(""))
        self.assertIn("not an RLCraft profile", self.run_updater(profile=self.root, code=1))
        self.assertEqual(self.quark(), QUARK)

    def test_unsafe_or_newer_lists_are_refused(self):
        self.add_mod(file="../evil.jar")
        self.assertIn("Bad file name", self.run_updater(profile=self.game, code=1))
        self.manifest["mods"][0].update(file="testmod-1.0.1.jar", url="http://example.com/a.jar")
        self.assertIn("Bad address", self.run_updater(profile=self.game, code=1))
        self.manifest["format"] = 2
        self.assertIn("newer updater", self.run_updater(profile=self.game, code=1))
        self.assertEqual(self.quark(), QUARK)


class PublishTest(Case):
    def test_entry_and_manifest(self):
        jar = self.root / "testmod-1.2.0.jar"
        with zipfile.ZipFile(jar, "w") as z:
            z.writestr("mcmod.info", json.dumps([{"modid": "testmod", "name": "Test Mod", "version": "1.2.0"}]))
        entry = publish_mod.make_entry(jar)
        self.assertEqual(entry["replaces"], ["testmod-*.jar"])
        self.assertEqual(entry["url"].rsplit("/", 2)[1:], ["testmod-1.2.0", "testmod-1.2.0.jar"])
        manifest = {"update": 4, "mods": [{"id": "a"}, {"id": "testmod", "version": "1.1"}, {"id": "b"}]}
        publish_mod.update_manifest(manifest, entry)
        self.assertEqual([m["id"] for m in manifest["mods"]], ["a", "testmod", "b"])
        self.assertEqual(manifest["mods"][1]["version"], "1.2.0")
        self.assertEqual(manifest["update"], 5)
        with self.assertRaises(SystemExit):
            publish_mod.make_entry(jar.rename(self.root / "testmod-1.3.0.jar"))


class ManifestTest(unittest.TestCase):
    def test_changes_raise_the_update_number(self):
        old = subprocess.run(["git", "show", "origin/main:manifest.json"], cwd=ROOT, capture_output=True, text=True)
        if old.returncode:
            self.skipTest("nothing published yet")
        old, new = json.loads(old.stdout), json.loads((ROOT / "manifest.json").read_text("utf-8"))
        if old != new:
            self.assertGreater(new["update"], old["update"], "raise \"update\" in manifest.json")


def run_one(test):
    result = unittest.TestResult()
    test.run(result)
    return test.id().split(".", 1)[1], [text for _, text in result.failures + result.errors]


if __name__ == "__main__":
    tests = [t for suite in unittest.defaultTestLoader.loadTestsFromModule(sys.modules["__main__"]) for t in suite]
    with ThreadPoolExecutor(4) as pool:  # each test has its own folders
        results = list(pool.map(run_one, tests))
    for name, problems in results:
        print("FAIL" if problems else "ok  ", name, *problems)
    failed = sum(bool(problems) for _, problems in results)
    print(f"{len(results) - failed} of {len(results)} passed")
    sys.exit(bool(failed))
