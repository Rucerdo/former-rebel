# Third-party parts

## Included

**three.js** (`launcher/web/lib`), MIT licence, Copyright © 2010-2024 three.js authors. Its licence is in [LICENSE_three.txt](launcher/web/lib/LICENSE_three.txt).

**upc_r2** by ServerEmus: the result codes of the platform interface in `client/local_client.cpp` follow this project.

> MIT License
>
> Copyright (c) 2025 Server emulators
>
> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

## Learnt from others

**BattleCat**, another community project that brings the game back. We played on their server and read the one they publish, under the GNU GPL, version 3. That is how we noticed these parts of the original game that we were missing, and how their messages are laid out:

- what each faction has all the time, and the rivals who shoot on the minimap;
- the smoke grenade;
- the counter of rivals brought down without dying;
- the scene of the best player at the end, its emojis, and the figures of each player in the summary;
- the points for healing, for stopping damage and for breaking devices, and the hits on the bubble of the AEGIS;
- details of the abilities, comparing theirs with ours: what the script of the mine, the flash grenade and the Killstar waits for, what an EMP ends, how fast the Lockout spreads, and some times and distances.

What is here was written for this project, with the figures, scripts and places that each player's own copy of the game brings, and none of their code or data files is included. Thank you for sharing it.

## Downloaded by the installer

From PyPI, each under its own licence: capstone, cryptography, lz4, numpy, pillow, unicorn, zstandard, and the Zig compiler (`ziglang`), which is erased after building the library.

Unicorn is under the GNU GPL, version 2, and this project under version 3. So that they can be used together, these files can also be used under the [GNU GPL](https://www.gnu.org/licenses/), version 2 or any later one:

- `paths.py`, and in `gamefiles/`: `__init__.py`, `bv2.py`, `emulator.py`, `guard.py`, `image.py`, `level.py`, `memory.py`, `messages.py` and `wire.py`.
- Everything in `tests/`.

It only runs while installing, in a process of its own, and in those tests. The launcher, the server and the helper do not load it.
