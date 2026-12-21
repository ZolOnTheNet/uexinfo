"""Meilleur lot de contrats de transport pour un vaisseau (règle pure, testée).

Parmi les offres lues (`ocr/contract_watch.OffersBoard`), choisir celles qui rapportent le plus
en tenant dans la soute : somme des SCU ≤ capacité, au plus `max_destinations` lieux de livraison
distincts (le vrai coût d'un lot : plusieurs contrats vers la même station n'en font qu'une), au
plus 10 contrats (limite du jeu), caisses de la mission pas plus grandes que la plus grande caisse
que le vaisseau peut charger. Sac à dos 0/1 sur les SCU (programmation dynamique), refait pour
chaque groupe possible de destinations quand le plafond de destinations s'applique.

Un contrat par destination (`one_per_destination`) : deux contrats du lot ne livrent jamais le
même lieu, ni un lieu où va déjà un contrat pris (`busy`). Contournement du bug Alpha 5.0
STARC-226529 : avec plusieurs contrats vers la même destination, l'ascenseur de fret refuse
toute la livraison (« contracted resources that can't be accepted »).

SCU d'une offre : le total des livraisons lu dans le détail (exact) ; sinon le maximum du
catalogue scmdb (`scu_max`, estimé, pris au plus grand pour ne jamais dépasser la soute).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from itertools import combinations

MAX_CONTRACTS = 10          # contrats acceptés à la fois dans le jeu (« ACCEPTED (0/10) »)
_MAX_GROUPS = 2000          # groupes de destinations essayés au plus (au-delà : les plus fréquentes)


def place_key(name: str) -> str:
    """Lieu de livraison comparable malgré l'OCR : « Shallow Fields Station above Crusader's L4… »
    et « Shallow Fields above Crusader » → « shallow fields »."""
    base = re.split(r"\s+above\s+|\s+at\s+", name or "", maxsplit=1, flags=re.I)[0]
    base = re.sub(r"\bstation\b|[^\w\s-]", " ", base, flags=re.I)
    return " ".join(base.lower().split())


@dataclass
class LotItem:
    """Une offre candidate."""
    key: tuple
    title: str
    reward: int
    scu: int | None             # SCU retenus pour la soute (exact ou estimé), None si inconnus
    exact: bool = False         # SCU lus dans le détail de l'offre
    container: int | None = None  # plus grande caisse de la mission (SCU)
    pickups: list[str] = field(default_factory=list)
    drops: list[str] = field(default_factory=list)

    @property
    def per_scu(self) -> float:
        """aUEC par SCU transporté."""
        return self.reward / self.scu if self.scu else 0.0

    @property
    def dest_keys(self) -> frozenset:
        """Destinations de l'offre ; inconnues (détail non lu) : une destination propre à l'offre."""
        keys = {place_key(d) for d in self.drops if place_key(d)}
        return frozenset(keys) if keys else frozenset({f"?{self.title}|{self.reward}"})


@dataclass
class Lot:
    """Résultat : offres choisies, totaux, et offres écartées avec leur raison."""
    items: list[LotItem]
    capacity: int
    left_out: list[tuple[LotItem, str]] = field(default_factory=list)

    @property
    def scu(self) -> int:
        """SCU occupés par le lot."""
        return sum(i.scu or 0 for i in self.items)

    @property
    def reward(self) -> int:
        """Gain total du lot."""
        return sum(i.reward for i in self.items)

    @property
    def estimated(self) -> bool:
        """Vrai si au moins une offre du lot a des SCU estimés (catalogue, détail non lu)."""
        return any(not i.exact for i in self.items)

    @property
    def pickups(self) -> list[str]:
        """Lieux de collecte du lot, sans doublon, dans l'ordre d'apparition."""
        return list(dict.fromkeys(p for i in self.items for p in i.pickups))

    @property
    def destinations(self) -> list[str]:
        """Lieux de livraison distincts du lot (nom lu le premier) ; « ? » par offre au détail non lu."""
        seen: dict[str, str] = {}
        for i in self.items:
            if not i.drops:
                seen[f"?{i.title}|{i.reward}"] = "?"
            for d in i.drops:
                seen.setdefault(place_key(d), d)
        return list(seen.values())


def _knapsack(cands: list[LotItem], cap: int, kmax: int) -> tuple[int, int, tuple]:
    """(gain, SCU, indices) du meilleur choix : SCU ≤ cap, kmax offres au plus ; à gain égal, le moins de SCU."""
    # même résultat, moins de calcul : pas plus d'offres que de candidates, pas plus de SCU que
    # leur total (une soute de 1 440 SCU pour 3 offres de 8 SCU : 24 colonnes au lieu de 1 441)
    kmax = min(kmax, len(cands))
    cap = min(cap, sum(int(it.scu) for it in cands))
    best = [[(0, 0, ())] * (cap + 1) for _ in range(kmax + 1)]
    for idx, it in enumerate(cands):
        w, v = int(it.scu), int(it.reward)
        for k in range(kmax, 0, -1):
            prev, row = best[k - 1], best[k]
            for c in range(cap, w - 1, -1):
                g, s, sel = prev[c - w]
                cand = (g + v, s + w, sel + (idx,))
                cur = row[c]
                if cand[0] > cur[0] or (cand[0] == cur[0] and cand[1] < cur[1]):
                    row[c] = cand
    return max((best[k][cap] for k in range(kmax + 1)), key=lambda t: (t[0], -t[1]))


def _one_per_destination(cands: list[LotItem], cap: int, kmax: int) -> tuple[int, int, tuple]:
    """Comme `_knapsack`, mais deux offres choisies n'ont aucune destination commune.

    Offres à une destination : au plus une par lieu (sac à dos par groupes). Offres à plusieurs
    destinations (plus rares) : chaque ensemble d'entre elles sans lieu commun est essayé, les
    lieux qu'il occupe sont retirés aux autres."""
    singles: dict = {}
    multis: list[int] = []
    for i, it in enumerate(cands):
        keys = it.dest_keys
        if len(keys) == 1:
            singles.setdefault(next(iter(keys)), []).append(i)
        else:
            multis.append(i)
    subsets: list[tuple] = [()]
    for i in multis:
        for sub in list(subsets):
            if len(subsets) >= _MAX_GROUPS:
                break
            if not any(cands[i].dest_keys & cands[j].dest_keys for j in sub):
                subsets.append(sub + (i,))
    best = (0, 0, ())
    for sub in subsets:
        w = sum(int(cands[j].scu) for j in sub)
        if w > cap or len(sub) > kmax:
            continue
        used = frozenset().union(*(cands[j].dest_keys for j in sub))
        groups = [idx for k, idx in singles.items() if k not in used]
        g, sc, sel = _group_knapsack(cands, groups, cap - w, kmax - len(sub))
        res = (g + sum(int(cands[j].reward) for j in sub), sc + w, sel + sub)
        if (res[0], -res[1]) > (best[0], -best[1]):
            best = res
    return best


def _group_knapsack(cands: list[LotItem], groups: list[list[int]], cap: int, kmax: int) -> tuple[int, int, tuple]:
    """Sac à dos où chaque groupe d'offres (indices dans `cands`) donne une offre au plus."""
    kmax = min(kmax, len(groups))
    cap = max(0, min(cap, sum(max(int(cands[i].scu) for i in g) for g in groups) if groups else 0))
    best = [[(0, 0, ())] * (cap + 1) for _ in range(kmax + 1)]
    for g in groups:
        prev = [row[:] for row in best]            # une offre du groupe au plus : on part d'avant lui
        for idx in g:
            it = cands[idx]
            w, v = int(it.scu), int(it.reward)
            for k in range(kmax, 0, -1):
                src, row = prev[k - 1], best[k]
                for c in range(cap, w - 1, -1):
                    gg, sc, sel = src[c - w]
                    cand = (gg + v, sc + w, sel + (idx,))
                    cur = row[c]
                    if cand[0] > cur[0] or (cand[0] == cur[0] and cand[1] < cur[1]):
                        row[c] = cand
    return max((best[k][cap] for k in range(kmax + 1)), key=lambda t: (t[0], -t[1]))


def best_lot(items: list[LotItem], capacity: int, max_count: int = MAX_CONTRACTS,
             max_container: int | None = None, max_destinations: int | None = None,
             forced=(), excluded=(), one_per_destination: bool = False,
             busy=()) -> Lot:
    """Lot au gain maximal tenant dans `capacity` SCU, `max_count` contrats au plus (limite du jeu)
    et `max_destinations` lieux de livraison distincts au plus (None = sans limite).

    À gain égal, le lot qui occupe le moins de SCU. `max_container` : plus grande caisse
    chargeable par le vaisseau (None = pas de contrôle). `forced` / `excluded` : clés des offres
    que le joueur garde dans le lot ou en retire ; les gardées passent d'abord (dans l'ordre de
    `items`) tant qu'elles tiennent, le calcul complète avec ce qui reste.
    `one_per_destination` : un contrat par lieu de livraison au plus, `busy` compris (noms des
    lieux où livre déjà un contrat pris) — contournement du bug Alpha 5.0 STARC-226529.
    """
    forced, excluded = set(forced), set(excluded)
    busy = frozenset(k for k in (place_key(b) for b in busy) if k) if one_per_destination else frozenset()
    left_out: list[tuple[LotItem, str]] = []
    cands: list[LotItem] = []
    kept: list[LotItem] = []
    for it in items:
        if it.key in excluded:
            left_out.append((it, "exclue par toi"))
        elif not it.reward:
            left_out.append((it, "montant inconnu"))
        elif not it.scu:
            left_out.append((it, "SCU inconnus (clique l'offre pour lire son détail)"))
        elif max_container and it.container and it.container > max_container:
            left_out.append((it, f"caisses de {it.container} SCU, le vaisseau en charge {max_container} au plus"))
        elif it.scu > capacity:
            left_out.append((it, f"{it.scu} SCU, plus que la soute ({capacity})"))
        elif max_destinations and len(it.dest_keys) > max_destinations:
            left_out.append((it, f"{len(it.dest_keys)} destinations à elle seule (plafond {max_destinations})"))
        elif it.dest_keys & busy:
            left_out.append((it, _one_reason(it.dest_keys & busy, "un contrat pris")))
        else:
            (kept if it.key in forced else cands).append(it)

    cap, kmax = max(0, int(capacity)), max(0, int(max_count))
    fixed: list[LotItem] = []
    fkeys: frozenset = frozenset()
    for it in kept:
        keys = fkeys | it.dest_keys
        if one_per_destination and it.dest_keys & fkeys:
            left_out.append((it, "gardée, mais " + _one_reason(it.dest_keys & fkeys, "une autre gardée")))
            continue
        if int(it.scu) > cap or kmax < 1 or (max_destinations and len(keys) > max_destinations):
            left_out.append((it, "gardée, mais ne tient plus (soute, 10 contrats ou destinations)"))
            continue
        fixed.append(it)
        cap, kmax, fkeys = cap - int(it.scu), kmax - 1, keys

    if one_per_destination:
        for it in [c for c in cands if c.dest_keys & fkeys]:
            cands.remove(it)
            left_out.append((it, _one_reason(it.dest_keys & fkeys, "une offre gardée")))
    solve = _one_per_destination if one_per_destination else _knapsack
    n = (max_destinations - len(fkeys)) if max_destinations else None
    universe = sorted({k for it in cands for k in it.dest_keys} - fkeys,
                      key=lambda k: -sum(k in it.dest_keys for it in cands))
    if n is None or len(universe) <= n:
        top = solve(cands, cap, kmax)
        chosen = [cands[i] for i in top[2]]
    else:
        # chaque groupe de N destinations (avec celles des offres gardées) : les offres qui n'en
        # sortent pas, puis le sac à dos
        while n < len(universe) and _ncr(len(universe), n) > _MAX_GROUPS:
            universe = universe[:-1]                       # trop de lieux : les plus rares sont laissés
        top, chosen, done = (0, 0, ()), [], set()
        for group in combinations(universe, n):
            g = set(group) | fkeys
            sub = [it for it in cands if it.dest_keys <= g]
            key = frozenset(id(it) for it in sub)
            if not sub or key in done:
                continue
            done.add(key)
            res = solve(sub, cap, kmax)
            if (res[0], -res[1]) > (top[0], -top[1]):
                top, chosen = res, [sub[i] for i in res[2]]
    for it in cands:
        if it not in chosen:
            why = "ne tient plus dans la soute"
            if max_destinations:
                why += f" ou ajouterait trop de destinations (plafond {max_destinations})"
            if one_per_destination:
                why += " ou livre le même lieu qu'une offre du lot (un contrat par destination)"
            left_out.append((it, why))
    chosen = fixed + chosen
    chosen.sort(key=lambda i: -i.per_scu)
    return Lot(chosen, int(capacity), left_out)


def _one_reason(keys, who: str) -> str:
    """Raison d'une offre écartée par la règle « un contrat par destination »."""
    return f"{who} livre déjà {', '.join(sorted(keys))} (un contrat par destination, bug 5.0)"


def _ncr(n: int, r: int) -> int:
    """Nombre de groupes de r éléments parmi n."""
    from math import comb
    return comb(n, r)
