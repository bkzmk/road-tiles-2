"""Town signs that nobody has mapped, and the names on blank ones.

At the edge of a town the speed limit changes between the town rule and the rural rule. Where the map has such a change
on a road, a town sign stands within 60 m in 74 to 87 % of the cases (counted in Swabia, December 2026); the others are
nearly always signs that are missing in the map. Signs made here carry "est":"yes".
"""
import math
import re
from collections import defaultdict

MAIN = {"primary", "secondary", "tertiary", "unclassified", "residential"}
SIZE = {"city": 4, "town": 2.5, "village": 1, "hamlet": .4, "suburb": .5}  # how far a place reaches, relative
SAME_SIGN_M = 250      # a mapped sign this close is the sign of this town border
CLEAR = 1.3            # the second nearest place must be this much farther away, or the sign stays without a name
PLACE_M = 4000
HOUSES, HOUSES_M = 4, 120
M = 111320.0


def metres(a, b):
    return math.hypot((a[0] - b[0]) * M, (a[1] - b[1]) * M * math.cos(math.radians(a[0])))


def side_of_border(tags):
    """T/t inside a town (by rule / by a plain 50 or less), R rural rule, r100, r70 ... by a plain limit, "" unknown."""
    rule = " ".join(tags.get(k, "") for k in ("maxspeed:type", "source:maxspeed", "zone:traffic"))
    limit = tags.get("maxspeed", "")
    if "urban" in rule or "living" in rule or "zone" in rule.lower():
        return "T"
    if "rural" in rule:
        return "R"
    if limit in ("50", "30"):
        return "t"
    return "r" + limit if limit in ("100", "70", "60") else ""


BORDERS = {("T", "R"), ("T", "r100"), ("T", "r70"), ("T", "r60"), ("t", "r100"), ("t", "r70")}


class Grid:
    def __init__(self, step=.02):
        self.step, self.cells = step, defaultdict(list)

    def _key(self, p):
        return math.floor(p[0] / self.step), math.floor(p[1] / self.step)

    def add(self, p, value=None):
        self.cells[self._key(p)].append((p, value))

    def near(self, p, radius):
        reach = math.ceil(radius / (self.step * M * .6))
        a, b = self._key(p)
        for i in range(a - reach, a + reach + 1):
            for j in range(b - reach, b + reach + 1):
                for q, value in self.cells.get((i, j), ()):
                    d = metres(p, q)
                    if d <= radius:
                        yield d, q, value


class Towns:
    def __init__(self):
        self.ends = defaultdict(list)  # node id -> [(side, [points from the node on])]
        self.places = Grid(.04)
        self.signs = Grid(.01)

    def way(self, w, points):
        kind = w.tags.get("highway")
        if kind not in MAIN or w.tags.get("junction") in ("roundabout", "circular"):
            return
        side = side_of_border(w.tags)
        # the few points next to each end are enough to look 80 m into the road
        self.ends[w.nodes[0].ref].append((side, points[:12]))
        self.ends[w.nodes[-1].ref].append((side, points[:-13:-1]))

    def name(self, p):
        found = sorted((d / SIZE[kind], name) for d, _, (kind, name) in self.places.near(p, PLACE_M))
        if not found:
            return None
        other = next((d for d, name in found if name != found[0][1]), math.inf)
        return found[0][1] if other >= CLEAR * found[0][0] else None

    @staticmethod
    def _along(points, far):
        for a, b in zip(points, points[1:]):
            d = metres(a, b)
            if d >= far:
                return a[0] + (b[0] - a[0]) * far / d, a[1] + (b[1] - a[1]) * far / d
            far -= d
        return points[-1]

    def estimated(self, houses_near):
        """Yield (lat, lon, name or None, compass course into the town) for every border without a mapped sign."""
        for ways in self.ends.values():
            if len(ways) != 2:
                continue
            (s1, p1), (s2, p2) = ways
            if (s1, s2) in BORDERS:
                inside, outside = p1, p2
            elif (s2, s1) in BORDERS:
                inside, outside = p2, p1
            else:
                continue
            at = inside[0]
            if any(True for _ in self.signs.near(at, SAME_SIGN_M)):
                continue
            into = self._along(inside, 80)
            if houses_near(into, HOUSES_M) < HOUSES:
                continue  # a slow stretch in the open country
            self.signs.add(at)  # one sign where several short pieces follow each other
            course = math.degrees(math.atan2((into[1] - at[1]) * math.cos(math.radians(at[0])), into[0] - at[0])) % 360
            yield at[0], at[1], self.name(into), round(course)


def clean(name):
    """Name as the launcher may show it: one line, no additions in brackets."""
    return re.sub(r"\s*\(.*?\)", "", name).strip() or None
