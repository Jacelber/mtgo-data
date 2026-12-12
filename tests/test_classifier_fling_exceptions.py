"""Optional adventure uses and supported casting."""

import pytest

from mtgmeta.classifier_cards import deck_colors


USES = {"Callous Sell-Sword": "fling_secondary", "Elusive Otter": "fling_secondary"}


@pytest.mark.parametrize("card,land,other,color,primary", [
    ("Callous Sell-Sword", "Blood Crypt", "Duress", "black", "red"),
    ("Elusive Otter", "Breeding Pool", "Nature's Claim", "green", "blue"),
])
@pytest.mark.parametrize("quantity", [0, 1, 2])
def test_optional_uses_are_symmetric_and_do_not_remove_other_spells(card, land, other, color, primary, quantity):
    primary_land = "Mountain" if primary == "red" else "Island"
    main = {card: 4, "Starting Town": 4, "Multiversal Passage": 3, primary_land: 8, land: quantity}
    result = deck_colors(main, {}, uses=USES)
    assert result.colors == {primary}
    contribution = next(c for c in result.contributions if c.card == card)
    assert contribution.reason == f"fling-secondary:optional-face:fixed-sources={quantity}"
    # Both main and side normal spells preserve the shared one-spell rule.
    expected = {primary, color} if quantity else {primary}
    assert deck_colors(main, {other: 1}, uses=USES).colors == expected
    assert deck_colors(main | {other: 1}, {}, uses=USES).colors == expected
    # No exception without explicit family opt-in; an explicit normal use wins.
    assert deck_colors(main, {}).colors == expected
    assert deck_colors(main, {}, uses={card: "normal_cast"}).colors == {primary, color}


@pytest.mark.parametrize("card,land,colors", [
    ("Callous Sell-Sword", "Blood Crypt", {"black", "red"}),
    ("Callous Sell-Sword", "Sulfurous Springs", {"black", "red"}),
    ("Elusive Otter", "Breeding Pool", {"blue", "green"}),
])
def test_established_secondary_casting_is_not_permanently_excluded(card, land, colors):
    result = deck_colors({card: 4, land: 4}, {}, uses=USES)
    assert result.colors == colors


def test_missing_facts_are_not_zero_sources_and_sideboard_uses_follow_same_policy():
    result = deck_colors({"Callous Sell-Sword": 4, "Blood Crypt": 1, "Unregistered Source": 1}, {}, uses=USES)
    assert result.missing == ("Unregistered Source",)
    assert "black" in result.colors
    assert deck_colors({"Breeding Pool": 1}, {"Elusive Otter": 1}, uses=USES).colors == {"blue"}
    assert deck_colors({"Breeding Pool": 1}, {"Elusive Otter": 1, "Nature's Claim": 1}, uses=USES).colors == {"blue", "green"}


@pytest.mark.parametrize("quantity", [3])
def test_intermediate_sources_are_visible_as_unreviewed_not_an_approved_threshold(quantity):
    result = deck_colors({"Callous Sell-Sword": 4, "Blood Crypt": quantity}, {}, uses=USES)
    contribution = next(c for c in result.contributions if c.card == "Callous Sell-Sword")
    assert contribution.reason == f"fling-secondary:unreviewed-source-count:fixed-sources={quantity}"
    assert result.unresolved_uses == ("Callous Sell-Sword",)
    # No classification identity is approved by this diagnostic assertion.


def test_optional_mode_rejects_unrelated_cards():
    with pytest.raises(ValueError, match="requires Sell-Sword or Otter"):
        deck_colors({"Opt": 1}, {}, uses={"Opt": "fling_secondary"})
