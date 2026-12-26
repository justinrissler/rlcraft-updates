"""Put a mod jar into the player updates.

    python tools/publish_mod.py path/to/mod-1.2.3.jar [--about TEXT] [--optional]

Uploads the jar as a GitHub release and points manifest.json at it, replacing the entry for the same mod.
It also raises the update number, which is how our server knows who is behind. It doesn't commit: check `git diff`, then commit and push manifest.json. Players get it from that push on.
Only for our own mods, or mods whose license allows sharing. For others, add an entry by hand with the official address.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

REPO = "justinrissler/rlcraft-updates"
ROOT = Path(__file__).resolve().parent.parent


def make_entry(jar, about="", optional=False):
    info = json.loads(zipfile.ZipFile(jar).read("mcmod.info"), strict=False)
    info = (info["modList"] if isinstance(info, dict) else info)[0]
    version = info["version"]
    if "$" in version or version not in jar.name:
        sys.exit(f"The version in mcmod.info ({version}) doesn't match the file name {jar.name}")
    # id and version are what a joining client reports to the server
    return {
        "id": info["modid"],
        "version": version,
        "name": info["name"],
        "about": about,
        "optional": optional,
        "file": jar.name,
        "url": f"https://github.com/{REPO}/releases/download/{info['modid']}-{version}/{jar.name}",
        "sha256": hashlib.sha256(jar.read_bytes()).hexdigest(),
        "replaces": [jar.name[:jar.name.index(version)] + "*.jar"],
    }


def update_manifest(manifest, entry):
    ids = [mod["id"] for mod in manifest["mods"]]
    if entry["id"] in ids:
        manifest["mods"][ids.index(entry["id"])] = entry
    else:
        manifest["mods"].append(entry)
    manifest["update"] += 1


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("jar", type=Path)
    parser.add_argument("--about", default="", help="one line shown to players for an optional mod")
    parser.add_argument("--optional", action="store_true", help="ask each player whether they want it")
    args = parser.parse_args()
    if not re.fullmatch(r"[\w.+-]+\.jar", args.jar.name) or re.search(r"-(dev|selftest|sources)\b", args.jar.name):
        sys.exit(f"This doesn't look like a jar for players: {args.jar.name}")

    entry = make_entry(args.jar, args.about, args.optional)
    tag = f"{entry['id']}-{entry['version']}"
    # A published version never changes: this fails if the release exists
    subprocess.run(["gh", "release", "create", tag, str(args.jar), "--repo", REPO, "--latest=false",
                    "--title", f"{entry['name']} {entry['version']}",
                    "--notes", "Installed by the updater. See the README."], check=True)
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run(["gh", "release", "download", tag, "--repo", REPO, "--dir", folder], check=True)
        if hashlib.sha256((Path(folder) / args.jar.name).read_bytes()).hexdigest() != entry["sha256"]:
            sys.exit("The uploaded jar differs from the local one. manifest.json was not changed.")

    file = ROOT / "manifest.json"
    manifest = json.loads(file.read_text("utf-8"))
    update_manifest(manifest, entry)
    file.write_text(json.dumps(manifest, indent=2) + "\n", "utf-8", newline="\n")
    print(f"{tag} is uploaded and in manifest.json. Commit and push it to send it to players.")


if __name__ == "__main__":
    main()
