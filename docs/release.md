# Making a release

A release is the cart, `COMplete FPS (2026) (Homebrew).tgc`, and its colour pack for the
COMplete emulator, `COMplete FPS (2026) (Homebrew).gcpack`, attached to a GitHub release tagged
with its version (`0.1.0`), as Ants vs Marbles' are. The level creator is not packaged: it
works on this repo's `art/`, `maps/` and `tools/`, so it is built from source (README, "The
level creator").

## Steps

1. Write the version's section at the top of `CHANGELOG.md`: `## VERSION (date)`, what's new
   for players first, then the known limits.
2. Commit everything, on `main`.
3. `python tools/release.py`: runs every test (`tools/check.py`), then writes
   `out/release/COMplete FPS (2026) (Homebrew).tgc`, its colour pack (`.gcpack`, made for
   that cart: `tools/colour.py`) and `out/release/notes.md` (the version's CHANGELOG section,
   how to play, and the name to install the pack as), and prints the cart's size and CRC32.
4. Play it in COMplete's window from the open BIOS, as the README says a player would: the
   title, a level to its exit, the intermission, EXTRA RAM on and off, and co-op with Tools,
   Link play, Play both here.
5. Tag the commit with the version and push the tag: `git tag 0.1.0`, `git push origin 0.1.0`.
6. Publish the release on that tag, with the notes and the cart:

   ```
   gh release create 0.1.0 "out/release/COMplete FPS (2026) (Homebrew).tgc" "out/release/COMplete FPS (2026) (Homebrew).gcpack" --title 0.1.0 --notes-file out/release/notes.md
   ```

   GitHub names the attached files `COMplete.FPS.2026.Homebrew.tgc` and `.gcpack`.

## The repo's page

- **Social preview** (Settings, General, Social preview): `docs/social-preview.png`, drawn by
  `python tools/social.py` from `docs/images/`. Draw it again when the features change.
- **About**: the description, and the topics `game-com`, `tiger-game-com`, `homebrew`,
  `raycaster`, `sm8521`, `assembly`.
