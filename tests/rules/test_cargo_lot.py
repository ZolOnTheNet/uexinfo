"""Meilleur lot de contrats de transport pour une soute (rules/cargo_lot.py)."""
from uexinfo.rules.cargo_lot import LotItem, best_lot


def _it(title, reward, scu, exact=True, container=None, pickups=("Seraphim Station",)):
    return LotItem(key=(title, reward), title=title, reward=reward, scu=scu, exact=exact,
                   container=container, pickups=list(pickups))


# offres lues le 05/11 (montants et SCU du journal)
OFFERS = [
    _it("Cargo Transfer from Shuttered Facility", 188250, 29),
    _it("Junior Rank - Small Cargo Haul", 67000, 19),
    _it("Junior Rank - Small Cargo Haul", 55750, 19),
    _it("Rookie Rank - Direct Medium Cargo Haul", 50750, 111),
    _it("Rookie Rank - Direct Extra Small Cargo Haul", 49750, 10),
    _it("Rookie Rank - Small Cargo Haul", 42000, 8),
    _it("Rookie Rank - Direct Small Cargo Haul", 34750, 11),
]


def test_best_lot_fills_hold_for_max_reward():
    lot = best_lot(OFFERS, 96)
    assert lot.scu <= 96
    # tout sauf la Direct Medium (111 SCU > 96) : 7 offres → 6 tiennent (96 SCU)
    assert lot.scu == 96 and lot.reward == 188250 + 67000 + 55750 + 49750 + 42000 + 34750
    assert [why for _, why in lot.left_out] == ["111 SCU, plus que la soute (96)"]


def test_small_hold_keeps_best_combination():
    lot = best_lot(OFFERS, 40)
    assert lot.scu <= 40
    assert {i.title for i in lot.items} == {"Cargo Transfer from Shuttered Facility", "Rookie Rank - Direct Extra Small Cargo Haul"}


def test_contract_limit_and_container():
    many = [_it(f"O{i}", 1000 + i, 1) for i in range(12)]
    assert len(best_lot(many, 100).items) == 10                     # 10 contrats acceptés au plus
    assert len(best_lot(many, 100, max_count=3).items) == 3
    big = [_it("Grosses caisses", 90000, 32, container=8), _it("Petites", 20000, 8, container=2)]
    lot = best_lot(big, 64, max_container=4)
    assert [i.title for i in lot.items] == ["Petites"]
    assert "caisses de 8 SCU" in lot.left_out[0][1]


def test_unknown_scu_or_reward_left_out_and_estimate_flag():
    lot = best_lot([_it("Sans SCU", 50000, None), _it("Sans montant", 0, 10),
                    _it("Estimée", 30000, 16, exact=False)], 32)
    assert [i.title for i in lot.items] == ["Estimée"] and lot.estimated
    assert len(lot.left_out) == 2


def _d(title, reward, scu, *drops):
    return LotItem(key=(title, reward), title=title, reward=reward, scu=scu, exact=True,
                   pickups=["Seraphim Station"], drops=list(drops))


def test_destination_limit_counts_places_not_contracts():
    from uexinfo.rules.cargo_lot import place_key
    assert place_key("Shallow Fields Station above Crusader's L4 Lagrange point") == place_key("Shallow Fields above Crusader")
    offers = [
        _d("A", 60000, 10, "Shallow Fields Station above Crusader"),
        _d("B", 50000, 10, "Shallow Fields above Crusader", "Beautiful Glen Station"),
        _d("C", 45000, 10, "Beautiful Glen Station above Crusader"),
        _d("D", 70000, 10, "Ambitious Dream Station"),
        _d("E", 40000, 10, "Seraphim Station"),
    ]
    # sans plafond : tout (50 SCU)
    assert best_lot(offers, 100).reward == 265000
    # 2 destinations : A + B + C (2 lieux, 155 000) bat D + A (130 000)
    lot = best_lot(offers, 100, max_destinations=2)
    assert {i.title for i in lot.items} == {"A", "B", "C"} and len(lot.destinations) == 2
    # 1 destination : D seule (70 000) bat A seule (60 000)
    assert [i.title for i in best_lot(offers, 100, max_destinations=1).items] == ["D"]
    # offre à 2 destinations écartée sous un plafond de 1
    assert any("2 destinations à elle seule" in why for _, why in best_lot(offers, 100, max_destinations=1).left_out)


def test_unread_offer_counts_as_its_own_destination():
    offers = [_d("Lue", 30000, 10, "Seraphim Station"), _d("Non lue", 90000, 10)]
    lot = best_lot(offers, 100, max_destinations=1)
    assert [i.title for i in lot.items] == ["Non lue"]
    assert sorted(best_lot(offers, 100, max_destinations=2).destinations) == ["?", "Seraphim Station"]


def test_kept_offer_enters_the_lot_first_and_excluded_one_never():
    # 30 SCU : sans choix, Transfer (188 250, 29 SCU) seule ; gardée, la Direct Small (11 SCU)
    # passe d'abord et le calcul complète avec ce qui reste (19 SCU : 8 + 10 SCU, 91 750, mieux
    # que la Junior de 19 SCU à 67 000)
    assert [i.title for i in best_lot(OFFERS, 30).items] == ["Cargo Transfer from Shuttered Facility"]
    small = OFFERS[6]
    lot = best_lot(OFFERS, 30, forced={small.key})
    assert small in lot.items and lot.scu == 29
    assert lot.reward == 34750 + 42000 + 49750
    # exclue : jamais dans le lot, même si c'était la meilleure
    lot = best_lot(OFFERS, 30, excluded={OFFERS[0].key})
    assert OFFERS[0] not in lot.items
    assert (OFFERS[0], "exclue par toi") in lot.left_out


def test_kept_offers_that_no_longer_fit_are_reported():
    a, b = OFFERS[0], OFFERS[3]                      # 29 + 111 SCU
    lot = best_lot(OFFERS, 120, forced={a.key, b.key})
    assert a in lot.items and b not in lot.items
    assert any(it is b and why.startswith("gardée, mais ne tient plus") for it, why in lot.left_out)


def test_kept_offer_destinations_count_against_the_limit():
    offers = [_d("A", 60000, 10, "Shallow Fields Station"), _d("D", 70000, 10, "Ambitious Dream Station"),
              _d("E", 40000, 10, "Seraphim Station")]
    # 1 destination, E gardée : D et A (autres lieux) ne peuvent plus entrer
    lot = best_lot(offers, 100, max_destinations=1, forced={offers[2].key})
    assert [i.title for i in lot.items] == ["E"]
    # 2 destinations, E gardée : la meilleure autre (D) complète
    lot = best_lot(offers, 100, max_destinations=2, forced={offers[2].key})
    assert {i.title for i in lot.items} == {"E", "D"}


# ── Un contrat par destination (bug Alpha 5.0 STARC-226529) ─────────────────

def _to(title, reward, scu, *drops):
    return LotItem(key=(title, reward), title=title, reward=reward, scu=scu, exact=True,
                   pickups=["Lorville"], drops=list(drops))


SAME_PLACE = [
    _to("Fer", 87000, 87, "Everus Harbor"),
    _to("Stims", 60000, 24, "Everus Harbor above Hurston"),       # même lieu, nom lu autrement
    _to("Étain", 30000, 20, "Baijini Point"),
    _to("Carbone", 10000, 8, "Baijini Point"),
]


def test_one_contract_per_destination():
    free = best_lot(SAME_PLACE, 200)
    assert len(free.items) == 4                                      # sans la règle : tout tient
    lot = best_lot(SAME_PLACE, 200, one_per_destination=True)
    assert {i.title for i in lot.items} == {"Fer", "Étain"}          # le mieux payé de chaque lieu
    why = dict((it.title, w) for it, w in lot.left_out)
    assert "un contrat par destination" in why["Stims"] and "un contrat par destination" in why["Carbone"]


def test_one_per_destination_picks_best_fit_per_place():
    # soute de 60 : le Fer (87) ne tient pas, les Stims le remplacent pour Everus Harbor
    lot = best_lot(SAME_PLACE, 60, one_per_destination=True)
    assert {i.title for i in lot.items} == {"Stims", "Étain"} and lot.scu == 44


def test_one_per_destination_avoids_places_of_taken_contracts():
    lot = best_lot(SAME_PLACE, 200, one_per_destination=True, busy=["Everus Harbor"])
    assert {i.title for i in lot.items} == {"Étain"}
    why = dict((it.title, w) for it, w in lot.left_out)
    assert why["Fer"].startswith("un contrat pris livre déjà everus harbor")
    # sans la règle, les lieux des contrats pris ne comptent pas
    assert len(best_lot(SAME_PLACE, 200, busy=["Everus Harbor"]).items) == 4


def test_one_per_destination_with_multi_drop_contract():
    items = [_to("Tournée", 90000, 30, "Everus Harbor", "Baijini Point"),
             _to("Fer", 87000, 30, "Everus Harbor"),
             _to("Étain", 30000, 20, "Baijini Point"),
             _to("Cuivre", 20000, 10, "Seraphim Station")]
    lot = best_lot(items, 200, one_per_destination=True)
    # Fer + Étain (117 000) battent la tournée, qui prend les deux lieux (90 000)
    assert {i.title for i in lot.items} == {"Fer", "Étain", "Cuivre"}
    lot = best_lot(items, 35, one_per_destination=True)
    assert {i.title for i in lot.items} == {"Tournée"}


def test_one_per_destination_with_kept_offer_and_destination_limit():
    kept = [("Stims", 60000)]
    lot = best_lot(SAME_PLACE, 200, forced=kept, one_per_destination=True)
    assert {i.title for i in lot.items} == {"Stims", "Étain"}       # le Fer cède la place à la gardée
    lot = best_lot(SAME_PLACE, 200, max_destinations=1, one_per_destination=True)
    assert [i.title for i in lot.items] == ["Fer"]
