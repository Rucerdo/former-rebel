# Changes

## 0.1.10

Press **Install** once after updating: the library that goes in the game folder has changed.

- **The game works without internet** (#16). It asks Windows whether there is a network and, without one, it stopped with BRAVO-08 before entering, even though everything it needs is on your own computer.
- **A weapon that arrives while you aim no longer sticks to your face** (#17). In Gun Game, the next weapon came up through the view for a moment, and with some of them, such as the AA-12, it stayed there until you stopped aiming.
- **A new cheat: health per kill** (#18), from 15 % to all of it. As the others, only for matches on your own computer.

## 0.1.9

Press **Install** once after updating: the library that goes in the game folder has changed, and the launcher looks at your copy of the game.

- **The launcher says when your copy of the game is not complete.** With files missing or cut short, the game starts just the same and draws things without textures.
- **The pistols of Gun Game work as soon as you get them** (#15). At 15 kills the weapon was put away, and only came back after dying.
- **The endless magazine no longer asks you to reload** (#13).
- **What each mode is about is next to the list of modes** (#12), and no longer over the character.
- **The error screens of the game leave a note in `local_client.log`**: the code, and what the game says to itself about it (#16).

## 0.1.8

There is no need to press **Install** again if you come from 0.1.7.

- **The match no longer cuts with DELTA-08 when a bot throws a device while it turns.** The game leaves the match if something appears with an angle beyond half a turn, and bots could go a little over it.
- **A broken device stops at once** (#11). The turret went on standing, and shooting, after "Turret destroyed". Now the game draws how each device breaks, and it is gone.
- **Bots stay out of the walls** (#11). The map that they walk by goes into some of them: now they go round, also in a fight.
- **Another map in each match** (#9), with **Random map** in **Play**. The game does not load again.
- **Nobody waits alone** (#9). Playing on your own, the next match begins after the scene of the best player, without the screen with the cards over an empty place; **F** goes on at once.
- **The Play page uses the width of the window** (#9): modes on one side and options on the other, without scrolling.
- **A new cheat: speed** (#10), 1.25, 1.5 or 2 times faster. As the others, only for matches on your own computer.

## 0.1.7

Press **Install** once after updating: the library that goes in the game folder has changed.

- **Cheats**, for whoever wants to practise in peace (#7): a magazine that never runs out, and less damage, down to none. They are in **Play**, both off, and only work in the matches on your own computer: never on another server, nor on one that you open for others.
- **A new match begins from zero** (#5). In Free For All, the score of the previous match stayed until the first kill. Without warm-up, the scoreboard was not cleared in any mode.
- **You stand on the ground during the warm-up** (#8). The character waited for the match to begin with the arms of somebody who is falling.
- **The voice that reads the menus aloud is quiet while the match loads** (#8). It read a setup screen that this project skips. Once inside, it reads as always for whoever uses it.
- The launcher says what Low, Medium and High change in the announcer: only how loud it is (#6).

## 0.1.6

Press **Install** once after updating: the library that goes in the game folder has changed.

- **Weapons and characters are there from the start.** The game used to read each one from the disk when somebody took it out for the first time, and again each character at every respawn. Now it gets them ready while the match loads.
- **Gun Game: the next weapon is in your hands at once**, and it shoots at once. Before, your hands were empty for a moment at every level.

## 0.1.5

There is no need to press **Install** again if you come from 0.1.3 or 0.1.4.

New, made by this project and not by the original game, so they are **alpha** and marked apart in the list of modes (#4):

- **Free For All.** Everybody against everybody: the first to 30 kills wins.
- **Gun Game.** Each kill gives you the next of 18 weapons. A melee kill also takes one from the rival.
- **Infected.** Whoever falls changes sides, until nobody is left or the time is over. The last survivor is marked for everybody.

Also new:

- **An announcer of the kills**, for whoever wants it: Double kill, Headshot, Unstoppable... It is off until you choose a volume in the launcher, which then downloads the voice. You can also put your own sounds in `state/sounds`. The voice is by **VoiceBosch** (CC BY-SA 4.0).

Fixed:

- **Shotguns hurt.** Only one pellet of each shot counted.
- **Light machine guns hurt.** With more than 127 bullets in the magazine, the shots did not count. Those that go through several bodies were also lost.
- **Bullets take what they should.** The server could count the same bullet twice, so many weapons took double. Rivals now stand more than in 0.1.4.
- **Whoever jumps off the map dies**, on every map. Before, you stayed at the bottom.
- **Coming back after dying no longer freezes** until the whole place has loaded.
- In the second match in a row, the bots came out all at once and then again somewhere else. Now each one comes out once.
- The first setup screen of the game no longer shows at every start.

## 0.1.4

- **The weapons of the armory show again.** In 0.1.3 the list to choose one was empty.
- The P90 has its 3D model and its picture. It never had them.
- If you come from 0.1.2 or earlier, press **Install** again. From 0.1.3 there is no need.

## 0.1.3

Part of what is new has only been checked partially but patching and checking takes time without your support hehe: tell us about anything that goes wrong.

**After updating, press Install again**: there are new lists, those of the emojis and of the final scenes, and the picture of the smoke grenade. It takes a few minutes.

- **No more going back to the base.** After dying, the server could take you to your spawn when you had already been walking for up to nine seconds, if you had been aiming, sprinting or using something. Now it places you at once and only once.
- **Nor out of nowhere.** When two shots hit you at the same instant and the second one killed you, the game did not find out: you went on playing for a few seconds, without anybody seeing you, and then you were taken to the base. Now it always finds out.
- **Your level and your statistics**, in **Profile**: kills, deaths, headshots, best streak, your weapons and your latest matches. At the end of each match you see what it has given. They are only kept on your computer and unlock nothing.
- **The pictures of the game come with the installation**, unless you choose **Without them**. They take 1.2 GB more; the page says so before starting.
- **Random map** stays chosen: each time you press Play or Change match, another map of the mode comes out, until you choose one (#4).
- What each mode is about also shows when you leave the mouse on it (#4).
- If the game cuts a match, `state/run_game.log` says why, and the notes of the match before are kept (`*.previous.log`).
- **Devices break.** Turrets, Spiderbots and drones now show how they are destroyed and go away: the game did not believe the health that the server told it. Bullets that pass through one always count.
- **Bots are more like people.** Each has its own character. Badly hurt or with an empty magazine, they take cover and come back when they are well; they wait for you where you have gone out of sight, go for whoever brings down a teammate, look aside on the way, reload when nobody is looking, and shoot at the devices of the rivals.
- **Bots do not go through walls.** To go from one floor to another beside it, they jumped without looking at what was in between, and one in three times it was a wall. Now they only jump where a person fits: over a low wall or through a window.
- **Red marks round the sight** show where the shots that hit you come from.
- **What each faction has all the time works.** The bullets of the Cleaners set on fire; DedSec makes another grenade 15 seconds after throwing one, and the others get theirs back when they respawn; devices do not see the Wolves; those of Echelon do not give themselves away when they shoot; the Highwaymen shoot and reload faster with each kill; Libertad heals whoever is near; and GS-Kommando has a helmet against hits in the head. It is the same for the bots.
- **The minimap shows the rivals who shoot**, for a second, unless they have a silencer.
- **Smoke grenade.** It can be chosen in your own loadouts. Bots do not see through it.
- The screen shows how many you have brought down without dying.
- **The best player of the match has their scene at the end**, with one of 48 animations on the stage of each map. On the results, each player can give an emoji to somebody of their team, and the bots do it too. The summary now has the kills, deaths, assists and points of everybody.
- Healing your team, stopping damage with a shield and breaking the devices of the rivals give points, with their notice on the screen.
- The bubble of the AEGIS shows the hits that it takes.
- **The melee attack hurts**: 70, or 140 with the Hidden Blade of the Assassins held down.
- The death screen has its countdown, and the emoji you answer with shows beside that kill for everybody. The buttons to choose it have their pictures. Bots answer too.
- **No more jerks.** The server told the game a wrong time with every movement, and the game kept correcting itself: it has been so since the first version. The bots and the other players also move smoothly now, at the pace the game expects, whatever the connection does. And when the game takes the whole processor, the server no longer falls behind: it goes first, and writing its log no longer makes the match wait.
- Drones and other small devices can be shot down: hits on them did not count. The game now shows the health each device has left.
- The drones that fly are only stopped by walls: they used to end where nobody can walk.
- Turrets and drones turn to whom they see, warn, take aim and then fire, with their own shots and sound. The incendiary drone leaves fire on its way, the Stolas flies round and dodges, the mine warns before it jumps, and the Spiderbot walks with its owner.
- What the game itself puts on the map (a grenade, a dropped weapon, a mine) is now the same object for the server. Before, the server never answered it and put another one, so things could stay there or not react.
- Shock Punch and Shuriken do something: the first stuns those in front of you and breaks their devices, the second hits the first one in its way.
- EMPs, Lockout and the Spiderbot break the devices of the rivals, except the mines and drones that fly to somebody, which only stop for a while.
- The abilities of the factions work as in the game. Many did nothing, or began on pressing the key: now they leave your hand, and begin where they land, with their own lights, sound and countdown, and everybody sees them.
- Each one does what it should. Among others: the Firebomb sets fire to the ground around you, the Cherry Bomb disorients, the Spiderbot leaves whoever is near without abilities, the turret stays until it is broken, and Digital Ghillie Suit, Intel Suit, BioVida Boost, El Remedio, barriers, wires and mines have their real reach and duration.
- Hijack takes the device of a rival you aim at and makes it yours. If there is none, it comes back sooner.
- Ultras: the Purifier burns, the shotgun and the bubble of the AEGIS work, the Flash Shield blinds whoever is in front, the Apple of Eden takes you to the rival you aim at, and Lockout leaves the rivals without abilities.
- **The abilities, compared one by one with the scripts and the sheets of the game:**
  - Grenades fall where the game says, and count their time from there. The sticky one stays on whoever it hits. The mine takes two seconds to work, jumps before it explodes, and goes away if its owner dies. The flash hardly blinds whoever looks elsewhere. Blasts also hurt the devices of the rivals.
  - An EMP ends the abilities that are under way, and the Lockout the Ultras too. The Lockout spreads from whoever uses it.
  - BioVida Boost heals those near when it is used, wherever they go, until they are hit. Medico Supremo gives more health than usual to those inside, and nobody dies while they put it down.
  - The Killstar keeps firing: before, the game put it away after five seconds. It takes 120 with each shot, is paid with health and heals when it stops. The Saw Launcher works: its saws go through people and bounce, weaker each time.
  - The bubble of the AEGIS is no longer there twice, and its shotgun fires when you fire. The Intel Suit warns whoever it detects. The defence stops abilities in the air too, but not through walls. Bullets do not break the Shock Wire: blows, blasts and EMPs do.
  - The other players see the saws and the grenades of the M79, not only who fires them. Saws climb steps and slopes, and bounce on anything higher.
  - The mine hurts less whoever crouches or slides. The bubble of the AEGIS takes much less from the Purifier and the Killstar. Bringing somebody down with the Hidden Blade starts the time of Eagle Vision again.
  - Putting the Killstar away without firing no longer leaves you unable to heal by yourself.
  - Fire goes on burning for a while, is seen on the screen, and nobody heals by themselves meanwhile. Healing by yourself starts after 4 seconds, and is faster.
- An ability comes back counting from when its effect ends, and one that you ready and put away is not lost.

Thanks to the **BattleCat** team: playing on their version helped us find improvements for ours, in gameplay and in network code.

Licence: the project is now under the GNU GPL, version 3, instead of CC BY-NC-SA 4.0. It can be mixed with other programs under that licence.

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
