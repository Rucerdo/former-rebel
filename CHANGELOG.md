# Changes

## 0.1.2

**After updating, press Install again**: the new modes and the bots need more of what is on each map. It takes a few minutes.

Most of what is new has only been checked without the game: tell us about anything that goes wrong.

Playing:

- Seven new modes. On the 22 maps without Zone Control: **Team Deathmatch**, where each rival brought down is a point; **Hot Shot**, where only the bounties you pick up from the ground count; **Capture the Flag**; and **Bomb!**, in rounds with one life, taking turns to plant the detonator. On 15 of them, **Team Elimination**, also with one life, with a trophy that decides the round. On the 10 maps of Zone Control: **Escort**, with a vehicle to take along the map, and **Tilt**, with a vehicle that both teams push from the middle.
- Zones follow the rules of the game. A zone of the rivals has to be cleared before it can be taken, and gives nobody points meanwhile. It is quicker with more teammates inside, and quicker still once somebody has held it. What was done stays when you leave.
- Occupy: the zone opens 10 seconds after the start and is yours at once if you are alone in it. The next one shows, closed, 10 seconds before its turn, and the clock stops while somebody holds the zone.
- Zone Control is played in two rounds: the teams change sides, and the second attack has to get further or be quicker. When the time is over it goes on while the attackers are on a zone. Each zone is worth 100 points, and what is halfway counts.
- Zone Control: three teammates take a zone three times as fast, and leaving it no longer loses what was done.
- You come back sooner after dying: in Domination and Occupy, F works after about 2 seconds instead of 5. Without pressing it you come back on your own after 8 seconds, as in the game, and no longer after a minute. Each pick in the menus gives you 8 seconds more (#3).
- Bots move like players: they sprint, slide, jump, crouch and move sideways while they shoot, and their legs go where they go (#3). They turn round at a shot nearby, warn each other, get their health back after a while and defend a zone that is being taken. Some stay to guard, others come round the side.
- Bots see and shoot with the real walls of each map in between: they no longer hit you through a wall, and they do see you over a low one. Blasts are stopped by walls too, and what is thrown bounces on them.
- Bots shoot their weapon at its real rate, damage and magazine, and reload. Their aim starts wide and settles while they keep you in sight. Hard is now really hard.
- Abilities and grenades last, reach and hurt what they do in the game, and each ability takes its own time to come back. Among others: the frag waits 3.5 seconds, the EMP goes off where it lands and jams abilities and devices instead of freezing people, the incendiary drone leaves fire behind, three wires and two mines at a time, and devices have their real health.

Launcher:

- **Random map**, first in the list of maps, picks another one that fits the mode. The server window can shuffle its rotation (#3).
- With the new installer of Python and without version 3.13, the window closed at once without saying anything. Now it offers to install it and goes on by itself (#2).

## 0.1.1

**After updating, press Install again.** It takes a few minutes. To play together, everybody needs this version: it does not understand 0.1.0.

Playing:

- 26 more maps, 32 in all, for every mode they were made for. They have only been checked without the game: tell us about any that goes wrong. On going to a map of another part of the game, it closes and opens again by itself.
- The edge of the capture zones is drawn on the ground, also while nobody holds them.
- Zone Control on Midway uses its real order: two zones, then one, then two.
- After dying you come back near your team and away from the rivals, at the points each map has for that.
- The ultra charges with the rules of the game: kills, assists, breaking devices and playing for the objective, instead of filling on its own in a minute.
- The ultra of Echelon lasts its 10 seconds: the game cut it halfway.
- Bots no longer glide down from high places, stop in the middle of a jump or stay on top of things.

Installing:

- The installer no longer fails while reading the game on computers where Windows has Control Flow Guard on for Python (#1).
- The installer no longer writes a copy of the running program to disk. It reads from the open game only the 1.3 MB it needs, uses them in memory and closes the game, also if something fails. The copy that 0.1.0 left is deleted when installing.
- The library placed in the game folder only works with this game: any other program that tries to load it is refused.
- The pictures and 3D weapons of the launcher are now optional, and off until you ask for them in **Installation → Pictures of the game**. Without them it shows names. They are taken from your copy once (about four minutes and 1.2 GB) and the files of the game are not opened each time. Installing erases the ones 0.1.0 made, unless you ask for them first.
- The launcher no longer copies the fonts of the game: it uses those of Windows.

## 0.1.0

First version.

- Three modes on six maps, alone with bots or with others on a server that any of you runs.
- Launcher with installer, armory, factions and profile, and a window to run a server.
- In English, Spanish, French, German, Italian and Brazilian Portuguese.
- The launcher says when there is a new version and installs it.
