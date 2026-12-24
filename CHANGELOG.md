# Changes

## Not released yet

- 26 more maps, 32 in all, for every mode they were made for. On going to a map of another part of the game, it closes and opens again by itself.
- Zone Control on Midway uses its real order: two zones, then one, then two.
- After dying you come back near your team and away from the rivals, at the points each map has for that.
- The ultra charges with the rules of the game: kills, assists, breaking devices and playing for the objective, instead of filling on its own in a minute.
- The ultra of Echelon lasts its 10 seconds: the game cut it halfway.
- The edge of the capture zones is drawn on the ground.
- Bots no longer glide down from high places, stop in the middle of a jump or stay on top of things.
- The installer no longer fails while reading the game on computers where Windows has Control Flow Guard on for Python (#1).
- The library placed in the game folder only works with this game: any other program that tries to load it is refused.
- The installer no longer writes a copy of the running program to disk. It reads from the open game only the 1.3 MB it needs, uses them in memory and closes the game, also if something fails. The copy that 0.1.0 left is deleted.
- The pictures and weapons of the launcher are prepared when installing, instead of opening the files of the game each time: they show at once, and take about 1.2 GB.
- After updating, the launcher asks to prepare the game again: press **Install**. It takes about five minutes.

## 0.1.0

First version.

- Three modes on six maps, alone with bots or with others on a server that any of you runs.
- Launcher with installer, armory, factions and profile, and a window to run a server.
- In English, Spanish, French, German, Italian and Brazilian Portuguese.
- The launcher says when there is a new version and installs it.
