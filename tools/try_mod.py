"""Install a mod build on this PC through the real updater, without sending it to players.

    python tools/try_mod.py path/to/mod-1.2.3.jar [-ProfilePath FOLDER]

It runs updater.ps1 with a local copy of manifest.json that has this jar in it, so uncommitted manifest changes are
tried too. Anything after the jar goes to the updater. Running Update-RLCraft.cmd puts the published version back.
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from publish_mod import ROOT, make_entry, update_manifest


def main(jar, *updater_args):
    jar = Path(jar)
    manifest = json.loads((ROOT / "manifest.json").read_text("utf-8"))
    number = manifest["update"]
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder).resolve()
        shutil.copy(jar, source)
        entry = make_entry(jar)
        entry["url"] = f"{source.as_uri()}/{jar.name}"
        update_manifest(manifest, entry)
        manifest["update"] = number  # so that the real update is still announced on this PC
        (source / "manifest.json").write_text(json.dumps(manifest), "utf-8")
        return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                               str(ROOT / "updater.ps1"), "-Source", source.as_uri() + "/", *updater_args]).returncode


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1].startswith("-"):
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
