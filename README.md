# RLCraft player updates

Keeps your RLCraft profile up to date with the extra mods and settings for our server. Works on Windows with CurseForge
or Prism Launcher.

## How to update

1. Close Minecraft.
2. Download **[Update-RLCraft.cmd](https://github.com/justinrissler/rlcraft-updates/releases/download/updater/Update-RLCraft.cmd)**
   and keep it somewhere handy. You only download it once.
3. Double-click it. Windows may warn you because it came from the internet. To continue, choose **Run**, or
   **More info** and then **Run anyway**.
4. The first time, type the number of the profile you use for our server.

Do the same whenever the server tells you in chat that you have updates.

## What it does

- Installs or updates the mods in [manifest.json](manifest.json), and changes the settings listed there. If you change
  one of those settings yourself, the next update sets it back.
- Leaves your other mods, settings, worlds and keys alone.
- Checks every download before it changes anything. Old files are moved to the `updater-backup` folder in your profile.
- Always runs the newest version of [updater.ps1](updater.ps1), which you can read here.

If a modpack update removes something, run the updater again. The server may not notice that by itself.

**What you get now:** a key for your grappling hook (Left Alt, works from anywhere in your inventory or a worn tool
belt), a key to open the backpack you're wearing (End, unless you changed it), quick stack and favorites buttons, the chat
message about updates, and the Warrior, a companion who follows you and comments on what happens. Call him with a Dragon
Orb: an ender pearl in the middle, gold ingots on the four sides and glowstone dust in the corners. He only appears once
the server has the mod too. There is also the Large Backpack, with 54 slots instead of 36: a normal backpack in the middle,
diamonds on the four sides and dragon bones in the corners.

The Season Dial is a grandfather clock that speeds up the current season until it ends. It works once the server has the mod
too. Your recipe book (JEI) shows how to make it, and its tooltip says which item starts it in each season. Look at it to see
the season and the time left.

Terra Music plays the Terraria soundtrack to match where you are and what you're fighting. The updater keeps the mod itself
up to date. The music files aren't included: they stay in the `music` folder of your profile, which the updater never touches.

Terra Sounds plays Terraria's sound effects for mining, fighting, doors, menus and more. It reads them from your own Terraria
install (Steam or GOG), so nothing changes if it can't find Terraria's sounds.

Simple Tomb keeps your items in a grave when you die. You can't join our server without it, so the updater installs it from
its official CurseForge download.

**On Mac or Linux:** put the jars linked in [manifest.json](manifest.json) in your `mods` folder, and make the listed
changes in the `config` files by hand.

**If something goes wrong:** send a picture of the updater's window to the server owner.

## For the server owner

To try a build on this PC first, through the same updater but without sending it to anyone:

```powershell
python tools/try_mod.py path\to\mod-1.2.3.jar
```

To send players a new mod or version:

```powershell
python tools/publish_mod.py path\to\mod-1.2.3.jar
```

It uploads the jar as a release and edits `manifest.json`. Run the tests, then commit and push; that push is what sends
it to players. GitHub can take five minutes to show it.

- **A settings change:** add it to `configs` in `manifest.json` and raise `update` by one. A setting's `path` is its
  sections and name, joined by `|`. If players may not have the setting yet, add its type letter, such as `"add": "S"`.
- **Optional mods:** add `--optional --about "What it does."`, and each player is asked once.
- **Other people's mods:** don't upload them unless their license allows it. Add an entry with the official download
  address instead.
- **Players' first download, `Update-RLCraft.cmd`:** it only fetches and runs `updater.ps1`, so it should rarely change.
  If it does, run `gh release upload updater Update-RLCraft.cmd --clobber`; players have to download it again.
- **Everything here is public.** Never add passwords, the server's address or its files.

Test with `python tests/test_updater.py`. It uses throwaway profiles and takes a few seconds.
