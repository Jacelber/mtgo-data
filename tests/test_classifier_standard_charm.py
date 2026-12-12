"""Color contributions from optional charm uses."""

from mtgmeta.classifier_cards import deck_colors


def frog(colors, name="Poison Dart Frog"):
    return next(c for c in colors.contributions if c.card == name)


def test_standard_fling_charm_is_scoped_and_does_not_delete_green():
    main = {
        "Callous Sell-Sword": 3,
        "Slickshot Show-Off": 4,
        "Wild Ride": 4,
        "Starting Town": 4,
        "Opt": 4,
        "Forest": 1,
        "Island": 8,
        "Mountain": 8,
    }
    side = {"Poison Dart Frog": 1}
    result = deck_colors(main, side, profile="standard-fling")
    assert not frog(result).colors
    assert frog(result).reason == "standard-fling:sideboard-charm"
    assert "green" not in result.colors
    assert "green" in deck_colors(main, side).colors
    # One real green spell still contributes; the exception is per card use.
    result = deck_colors(main, side | {"Nature's Claim": 1}, profile="standard-fling")
    assert "green" in result.colors
    assert not frog(result).colors
    # A different shell, main-deck Frog or more copies is outside this approval.
    for m, s in (
        ({k: v for k, v in main.items() if k != "Callous Sell-Sword"}, side),
        (main | {"Poison Dart Frog": 1}, {}),
        (main, {"Poison Dart Frog": 2}),
    ):
        assert frog(deck_colors(m, s, profile="standard-fling")).colors == ("green",)
    assert frog(deck_colors(
        main, side, profile="standard-fling", uses={"Poison Dart Frog": "normal_cast"}
    )).colors == ("green",)


def test_butler_charm_does_not_erase_normal_green_or_extend_to_multiple_charms():
    main = {"Callous Sell-Sword": 4, "Slickshot Show-Off": 4, "Wild Ride": 4, "Starting Town": 4, "Forest": 1, "Mountain": 8}
    side = {"Frog Butler": 1}
    assert not frog(deck_colors(main, side, profile="standard-fling"), "Frog Butler").colors
    result = deck_colors(main, side | {"Nature's Claim": 1}, profile="standard-fling")
    assert "green" in result.colors
    assert not frog(result, "Frog Butler").colors
    for m, s in ((main | side, {}), (main, {"Frog Butler": 2}), (main, side | {"Poison Dart Frog": 1})):
        assert frog(deck_colors(m, s, profile="standard-fling"), "Frog Butler").colors == ("green",)


def test_quintorius_charm_does_not_erase_normal_white_or_main_deck_use():
    main = {"Callous Sell-Sword": 4, "Slickshot Show-Off": 4, "Wild Ride": 4, "Starting Town": 4, "Plains": 1, "Mountain": 8}
    side = {"Quintorius Kand": 1}
    result = deck_colors(main, side | {"Rest in Peace": 1}, profile="standard-fling")
    assert "white" in result.colors
    assert not frog(result, "Quintorius Kand").colors
    for m, s in ((main | side, {}), (main, {"Quintorius Kand": 2})):
        assert frog(deck_colors(m, s, profile="standard-fling"), "Quintorius Kand").colors == ("white", "red")
