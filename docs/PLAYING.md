# Playing

## Installing

1. Double-click `Former Rebel.bat`.
2. If the game is not found by itself, press **Choose folder** and pick the one where it is installed.
3. Press **Install**. It downloads the Python components that are missing and a 100 MB compiler that is erased at the end, builds the local library and the certificates, copies five files into the game, opens and closes the game once to read it, and prepares the maps. It takes a few minutes.

The pictures of the game and the weapons in 3D are taken from your own copy when installing: about four minutes more, and 1.2 GB in the folder `assets`. They are only for you: do not share that folder. If you would rather not have them, choose **Installation → Pictures of the game → Without them**: the launcher shows names instead, and what there was is erased. You can get them later in the same place.

To undo it: **Installation → Uninstall**, and then delete the folder of the project and `%LOCALAPPDATA%\FormerRebel`.

## Updating

When there is a new version, the launcher shows it at the top. Press it to see what changes and to install it: it takes a few seconds and the launcher opens again. Settings, loadouts and what was read from the game stay. If the new version needs to prepare something again, **Install** says so.

- Close the game and the server first.
- **Installation → Look for new versions** turns the check off.
- By hand: download the ZIP of the new release and unzip it over the folder of the project.
- The files of the previous version are kept in `state/previous_version`.

## The launcher

- **Play:** mode, map, bots, warm-up and duration. **PLAY** takes a little over a minute and goes straight into the match.
- **Armory:** weapons with their skins and attachments, in 3D if you have the pictures. The official loadouts only take changes of attachments and skin; your own ten are put together from scratch.
- **Factions:** character, outfit and ability.
- **Profile:** name, avatar and language, and your level and statistics, which stay on your computer.

With the match open, skins and outfits change at once; weapons, attachments and faction, when you respawn. **Change match** moves to another mode or map without restarting; for some maps the game closes and opens again by itself, and the launcher says so before.

With **Random map**, each match is on a different one, without loading the game again. If you play on your own against bots, the next match begins right after the best player is shown; press **F** to go on at once.

### Cheats

In **Play**, for matches on your own computer against bots. They are off until you choose them, and they count from the next match you start.

- **Magazine → Never runs out:** it holds hundreds of bullets more and fills up by itself.
- **Damage you take:** 75 %, 50 %, 25 % or none.
- **Health per kill:** 15 %, 25 %, 50 % or all of it, at once.
- **Speed:** 1.25, 1.5 or 2 times faster.

They never work on somebody's server, nor on one that you open for others.

## Joining somebody's server

In **Play → On another server**, type the address and the password they gave you. The mode, the map and the bots are set by that server. **Look for servers** shows the ones announced on a master server, if somebody gave you the address of one.

Only join servers of people you trust: see [SECURITY.md](../SECURITY.md).

To play on a server opened on your own computer, use the address shown in its **Match** page (`127.0.0.2` when it only admits this computer).

## Modes

| Mode | How to win | Time |
|---|---|---|
| Domination | Three zones, each one you hold gives points. A zone of the rivals has to be cleared first; more teammates inside are quicker. First to 750 | 10 min |
| Occupy | One zone that moves every minute, for whoever is in it alone. The clock stops while somebody holds it. First to 250 | 5 min |
| Zone Control | One side attacks five zones in order, the other defends them; then they change sides. Up to three teammates take a zone faster, and each one taken adds time. The attack does not end while somebody is on a zone. Whoever gets further wins; with everything taken by both, whoever was quicker | 3 min each attack |
| Team Deathmatch | No zones: each rival brought down is a point. First to 100 | 10 min |
| Hot Shot | Whoever falls leaves a bounty on the ground. A rival's gives a point to whoever picks it up; a teammate's is only taken away from the others. With three in one life you become the Hot Shot: each is worth three, and you leave three when you fall. First to 125 | 10 min |
| Capture the Flag | Take the flag of the rivals to your base. It only counts with yours at home; touch yours on the ground to send it back. The time over does not end it while a flag is out. First to 4 | 10 min |
| Escort | The attackers take a vehicle along a path by staying beside it, quicker the more they are; with a defender there it stops, and left alone for 20 seconds it goes back. Each stop adds time and brings both teams closer. Then the teams change sides, and whoever gets further wins; with the whole path done by both, whoever was quicker | 5 min each attack |
| Tilt | The same vehicle, starting in the middle: each team pushes it towards the other's side. Whoever takes it further wins | 10 min |
| Team Elimination | Rounds with one life. Leave the rivals without anybody, or touch the trophy that appears after 65 seconds. First to 4 rounds; three draws end the match | 90 s each round |
| Bomb! | Rounds with one life, taking turns to attack. Whoever steps on the detonator carries it, and plants it in 5 seconds beside one of the two terminals; it explodes after 40. Defusing it takes 7. Hold the key, or just stand still beside the terminal. First to 6 rounds | 2 min each round |

### Modes of this project (alpha)

The original game does not have these: they are made by this project and still being tried out, so they can change. The texts of the game itself call them Team Deathmatch.

| Mode | How to win | Time |
|---|---|---|
| Free For All | Everybody against everybody. First to 30 kills | 10 min |
| Gun Game | Everybody against everybody, without abilities. Each kill with the weapon you carry gives you the next one, and whoever goes through all 18 wins. A melee kill also counts, and takes one from the rival | 10 min |
| Infected | One in every six starts infected, five seconds in. The infected have no bullets: they hurt by touching, and their melee attack brings down in one blow. Whoever falls changes sides. While they are few they stand more damage. The last survivor is marked for everybody. The survivors win if one of them lasts until the end | 4 min |

## Keys

| Key | What it does |
|---|---|
| E | Ability |
| Q | Ultra, once charged |
| G | Grenade, or the second ability if you carry both |
| F | Pick up a weapon from the ground. When dead, respawn (after 8 seconds you come back on your own) |
| Space | Jump. Running towards a high edge, climb |
| C, Z | When dead: change loadout, change faction |
| Tab | Scoreboard |

These are the default keys of the game.

## The announcer

On the **Installation** page of the launcher you can turn on a voice that announces your kills. It is off until you choose a volume; the first time, the launcher downloads it (5 MB) from the page of its author, [VoiceBosch](https://opengameart.org/content/warlord-video-game-announcer), who shares it under the licence [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). It sounds over the game, only for you. Low, Medium and High only change how loud it is: the lines are the same.

To use your own sounds, put them in the folder `state/sounds` as 16-bit `.wav` files with these names. Those you do not put keep the voice of the launcher.

| File | When |
|---|---|
| `first_blood` | The first kill of the match is yours |
| `double_kill`, `triple_kill`, `multi_kill`, `monster_kill` | Two, three, four, and five or more, each within 4 seconds of the one before |
| `rampage`, `dominating`, `unstoppable` | 5, 10 and 15 kills without dying; the last one again every five |
| `humiliation` | A melee kill |
| `revenge` | The one who brought you down last |
| `headshot`, `longshot` | In the head; from more than 30 metres |
| `last_one` | You are the last survivor in Infected |

## If something goes wrong

| What happens | What to do |
|---|---|
| The game closes while loading | Usually the graphics driver stopped responding; the launcher says so and tries again. Close other programs that use the graphics card, or lower the graphics settings |
| Things without textures, or without sound | Files of your copy of the game are missing or cut short; the launcher says how many. Copy the whole folder again from where you keep it. If the launcher says nothing, it is something else: open an issue with a screenshot and your graphics card |
| It stutters | The graphics memory is full. The launcher names the program that uses most of it |
| "Something is already using the ports…" | Another server or the game is still open. Ports: 80, 443, 8080, 9443, 11000–11002, 11010 and 11020 |
| "No server answers at…" | Wrong address, closed server, or a firewall on the other side |
| Windows does not allow writing | Close the launcher and open it with "Run as administrator" to install |
| Anything else | The folder `state` has the logs. Before sharing one, check that it has no names or addresses you do not want to publish. Never share the `.pem` files or `admin.token` |
