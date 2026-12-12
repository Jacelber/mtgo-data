"""Color accounting for copy targets and normal casting."""

from mtgmeta.classifier_cards import deck_colors


def test_copy_profile_needs_copy_source_and_respects_explicit_normal_cast():
    main = {"Superior Spider-Man": 4, "Watery Grave": 4, "Bleachbone Verge": 1, "Opt": 4, "Duress": 1}
    side = {"Absolute Virtue": 2}
    profile = "standard-spider-man"
    assert deck_colors(main, side, profile=profile).colors == {"blue", "black"}
    assert deck_colors(main | side, {}, profile=profile).colors == {"blue", "black"}
    no_source = {k: v for k, v in main.items() if k != "Superior Spider-Man"}
    assert deck_colors(no_source, side, profile=profile).colors == {"white", "blue", "black"}
    assert deck_colors(main, side, profile=profile, uses={"Absolute Virtue": "normal_cast"}).colors == {"white", "blue", "black"}
    assert deck_colors(main, side | {"Rest in Peace": 1}, profile=profile).colors == {"white", "blue", "black"}
    # An unrelated potential copy target is not automatically excluded.
    assert deck_colors(main, {"Solitude": 1}, profile=profile).colors == {"white", "blue", "black"}
