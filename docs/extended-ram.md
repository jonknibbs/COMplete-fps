# Extended RAM: the BIOS's store, and what using it risks

COMplete FPS has 1 KiB of RAM of its own, `F400-F7FF`, and 5 bytes of it are free. Co-op, and
anything bigger later, needs more. The only other RAM is `E000-F3FB`, the BIOS's
battery-backed store, which holds the Phone Book's entries. This note records what the
Phone Book was measured to take, a plan to use the store in tiers that the player turns on,
and the risks. The first tier, END, is built (`src/xram.s`; `docs/plan.md`, "EXTRA RAM"),
and co-op uses 151 of its 252 bytes (`src/coop.s`); the others are plans.

## What the store holds (measured 2026-12-20)

Measured in the emulator under the console's BIOS: entries typed into the Phone Book with
`gc-cli run --tap ... --type ...` (as the emulator's `bios-phone-book-typing` scenario does),
saved, and battery RAM dumped. Only RAM was read; nothing of the BIOS is in this repo.

- **Empty:** `E000-E003` is `F0 00 00 FF`, and `F3FC-F3FF` holds the signature `AA AA AA AA`.
- **An entry** follows the 3-byte header at `E000`: `F0`, its length, a byte that was `20`
  in every entry made, then the four fields, name, phone, address and note, each ending in
  `00`, then the length again (probably so the chain can be walked backwards). The chain
  ends with `FF`.
  - "Jon Smith", "555-1234", no address, no note: **25 bytes** (`F0 16 20 ... 00 00 16`):
    an entry takes its length and 3.
  - Every field full (name 18 characters, phone 18, address 36 over two lines, note 18):
    **98 bytes**, the most an entry can take.
  - An entry with a name only: about 8 bytes.
- **Capacity:** `E003-F3FB` is 5,113 bytes: about 52 full entries, or about 200 like the
  first one. (The header `F0 00 00` at `E000` reads as an entry of length 0.) Whether the Phone Book has its own limit on entries was not checked.

So on most consoles the store is nearly empty, and its top is free unless the Phone Book is
nearly full.

## The plan: tiers the player turns on

An option on the title screen, **EXTRA RAM**, set to OFF until the player changes it (OFF
at every start). Each
tier claims more of the store, counted down from just under the signature (`F3FB`), and
unlocks more of the game. At launch, and when the option is changed, the game walks the
chain to its `FF` and compares where it ends with the tier's lowest byte:

| Tier | The game's part of the store | Size | The Phone Book must end below it | Unlocks |
|---|---|---|---|---|
| OFF | none | 0 | | the game as it is: one player |
| END | `F300-F3FB` | 252 bytes | about 49 full entries or about 200 short ones | co-op over the link cable (the first to build) |
| HALF | `EA00-F3FB` | about 2.5 KiB | about 26 full entries or about 100 short ones | later: more monsters and sprites a level, bigger maps, ... |
| ALL | `E004-F3FB` | about 5 KiB | the store must be empty | later: everything |

- **The chain ends below the tier:** a notice says what it means (the Phone Book is not
  touched; the risk below if the console loses power), and A turns it on, B cancels. The
  game writes only past the chain's end.
- **It doesn't:** a warning screen says the Phone Book's entries reach the space this tier
  needs. A erases the Phone Book and turns the tier on; B keeps it and falls back to the
  largest tier that fits, or OFF. For ALL this always means erasing it, unless it's empty.
- **While it runs**, the game keeps `E000-E003` and the signature as they were, writes only
  its own part, and clears that part when it leaves (turned OFF, or Power, which now turns
  the console off through the BIOS's own power-off), so that what remains past the chain's
  `FF` is zeros.
- The tier chosen is remembered in the game's own RAM only (it is lost when the console is
  turned off); it is never inferred from what is in the store.

## The risks

1. **The BIOS's power-on check might read past the chain's end.** At a hard start the BIOS
   keeps battery RAM only if the store's chain and signature are whole, and otherwise clears
   all of it: the Phone Book, every game's saves and the high scores (Ants vs Marbles found
   this, kernel `4BE7`). If that check also wants the bytes after `FF` to be zero, then data
   the game leaves there (from turning the console off mid-game, or a crash) would wipe
   everything at the next hard start. **Not tested:**
   - The Power button's off and on doesn't run this check in the emulator. Tried with junk at
     `F3B0`, a broken chain end and a broken signature: all three survived, so this
     experiment can't tell the cases apart.
   - The check presumably runs only at a hard start (batteries in, or a reset), and
     `gc-cli` can't boot with battery RAM kept.
   - Ants vs Marbles fills all of `E004-F3FB` and its saves survive the Power button, which
     says nothing about a hard start either.
   - Clearing the game's part on leaving narrows the risk to a console that loses power or
     crashes with EXTRA RAM on; it doesn't remove it. The notice says so.
2. **Phone Book entries can be lost.** Only when the player chooses to: a tier that doesn't
   fit asks first, and B keeps them. But a player who presses A loses them for good. The
   warning must say so plainly, and there is no backup.
3. **The format is inferred, not known.** From two entries made in the emulator: the
   length's meaning, the `20` byte, and whether other BIOS apps (the Calendar's notes, say)
   add entries with other tags to the same chain were not checked. A walk that meets
   anything unexpected (a tag that isn't `F0`, a length that runs past `F3FB`, no `FF`)
   must treat the store as full: only OFF, or ALL after erasing with the player's say-so.
4. **The BIOS's Phone Book could write into the game's part.** Only while the Phone Book
   runs, which isn't while the game does, so the game's data is never at risk from it (it
   needs nothing kept between sessions). The reverse, the game writing into the Phone
   Book's part, is what the walk at launch prevents. It must be done again whenever a tier
   is turned on, since the player may have added entries since the last time.
5. **Real hardware may differ from the emulator.** Everything above was measured under the
   emulator running the console's BIOS. Before a release that uses any tier, check on a
   console (with its Phone Book backed up, as `../Ants vs Marbles Game.com/docs/hardware-checks.md`
   describes):
   - a Phone Book with entries survives a game session at END, a Power cycle, and a
     battery change;
   - the same with the game turned off mid-session;
   - A on the warning erases the Phone Book and the game plays.
6. **Other carts.** No commercial cart writes to `E000-F7FF`, so none expects anything there.
   Studio games and Ants vs Marbles use `E004-F3FB` whole (with the same warning), so after
   playing one of them the store is either empty or the player's.

## Testing it here

The scenarios `xram`, `xram-fits`, `xram-erase`, `xram-broken`, `xram-power` and `power`
(`docs/plan.md`, "EXTRA RAM"). Their stores are set up by the test carts (`STORE_FILL`,
`STORE_JUNK`), not typed into the Phone Book: an entry is only its tag, its length and its
bytes to the walk.
