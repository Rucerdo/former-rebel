"""Two parts of the launcher do not share the name of a style by accident: the second one would undo the first (it hid the weapons of the armory in 0.1.3)."""

import os
import re

import paths

with open(os.path.join(paths.ROOT, "launcher", "web", "style.css"), encoding="utf-8") as f:
    names = re.findall(r"(?<!,)\n(\.[\w-]+) \{", f.read())
twice = {x for x in names if names.count(x) > 1}
assert len(names) > 50 and not twice, twice
print("good")
