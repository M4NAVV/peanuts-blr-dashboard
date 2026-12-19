"""VFL 15 v3 (Manav #58, 19 Dec 2026): the transfers pipeline parts — money in lakhs, every part within WhatsApp size."""
import vfl15_pipeline as VP

D = {"day": "2026-12-19", "first_email": "2026-12-20",
     "stores": [[90, "CC2 Rajarhat", "East & NE"], [101, "Fairfield", "East & NE"], [107, "Grand Kamraj Road", "South"]],
     "fig": {"90": {"queued": 26, "email": 50, "days": None}, "101": {"email": 50, "days": 2}, "107": {"queued": 403, "email": 50, "stuck": 3, "days": None}},
     "routes": [["East & NE", "CC2 Rajarhat", "Fairfield", 38, 171000.0], ["East & NE", "Fairfield", "CC2 Rajarhat", 39, 135000.0],
                ["South", "Grand Kamraj Road", "Jayanagar", 18, 59413.0]],
     "drain": {"East & NE": 2, "South": 12}, "payoff": {"recv": 0, "sold": 0, "sold_val": 0},
     "stuck": [["Grand Kamraj Road", "Jayanagar", "8905955000000", "2026-12-14", 5]]}


def test_lakhs_everywhere():
    assert VP._L(59413) == "0.59 L" and VP._L(171000) == "1.71 L" and VP._L(5111000) == "51.11 L" and VP._L(0) == "–"


def test_four_parts_two_way_line():
    cards = VP.cards(D)
    assert len(cards) == 4
    assert "two-way moves between neighbouring stores are different designs" in cards[1]
    assert "OVERALL TOTAL" in cards[0] and "0.59 L" in cards[2]
