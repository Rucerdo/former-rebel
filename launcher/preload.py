"""The models that the game gets ready while a match loads: weapons, their attachments and the characters.
Left alone it asks for each one when somebody takes it out for the first time, and lets go of a character as soon as nobody uses it, to read it again at the next
respawn. That is why weapons and bodies used to show up late.
The game has a list of its own for this in each mode ("myPreloadAssets"; only the one with the bomb fills it in). Our library adds these to it (client/local_client.cpp).
"""

import paths

FILE = paths.state("models.txt")
SKELETONS = [f"pegasus/graph objects/character/{x}.mgraphobject" for x in ("tal_skeleton_male_player", "tal_skeleton_female_player")]
SKELETONS += [f"pegasus/graph objects/character/battlecat_skeleton_{x}display_character.mgraphobject" for x in ("", "female_")]
MOST = 400  # of the ones that fit in client/local_client.cpp


def wanted():
    """names of files, without repeating them: first the characters, which are what everybody sees"""
    from server import attachments, cosmetics, equipment, loadouts, tables, weapons

    guns, parts = tables.load("weapons"), tables.load("attachments")
    e = attachments.selection()
    outfits = [u for L in equipment.CLOTHING.values() for u in L] + list((e.get("outfits") or {}).values())
    found = SKELETONS + [cosmetics.OUTFITS.get(u, {}).get("model") for u in outfits]
    own = loadouts.fetch()
    for u, w in guns.items():
        if not w["playable"]:
            continue
        found.append(w["model"])
        fitted = {a for n in (None, *range(len(weapons.OFFICIAL_LOADOUTS))) for a, _ in attachments.official(u, n)}
        fitted |= {a for x in own for k, f in (("weapon", "fittings"), ("secondary", "fittings2")) if x[k] == u for a in x[f]}
        fitted |= set(((e.get("fittings") or {}).get(u) or {}).values())
        found += sorted(parts[a]["model"] or "" for a in fitted if a in parts)
        found.append(cosmetics.SKINS.get(cosmetics.skin(e, u), {}).get("model"))
    once = {name.lower(): name for name in reversed(found) if name}
    return list(reversed(once.values()))[:MOST]


def write():
    """-> the file with one name per line, for the library. "" if there is none: then the game does as it always did"""
    try:
        names = wanted()
        with open(FILE, "w", encoding="ascii", newline="\n") as f:
            f.writelines(name + "\n" for name in names)
        print("models ahead of time:", len(names), flush=True)
        return FILE
    except (SystemExit, OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print("models: not ahead of time,", repr(error), flush=True)
        return ""


if __name__ == "__main__":
    print(write())
