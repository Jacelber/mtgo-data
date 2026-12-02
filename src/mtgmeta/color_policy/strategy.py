"""Conservative, family-scoped restoration of reviewed strategy boundaries.

These are sandbox candidates, not approvals of unseen lists. No source ID,
player, event or output label is used to recognize a strategy.
"""


def strategy_parent(row):
    fmt, parent = row["format"], row["identity"]["parent_id"]
    main, _side = row["counts"]
    colors = row["observed"]["colors"]

    def has(*cards):
        return all(main.get(card, 0) for card in cards)

    target = None
    if fmt == "modern":
        if parent in {"azorius-artifact", "steel-cutter", "mono-blue-erayo"} and all(
            main.get(n, 0) >= 3
            for n in (
                "Erayo, Soratami Ascendant",
                "Emry, Lurker of the Loch",
                "Tamiyo, Inquisitive Student",
                "Mox Opal",
                "Mox Amber",
                "Mishra's Bauble",
            )
        ):
            target = "erayo"
        elif parent in {"boros-energy", "mardu-energy"} and all(
            main.get(n, 0) >= 3
            for n in (
                "Guide of Souls",
                "Ocelot Pride",
                "Leyline of the Guildpact",
                "Leyline Binding",
                "Scion of Draco",
                "Territorial Kavu",
            )
        ):
            target = "domain-energy"
        elif parent == "song-of-creation" and all(
            main.get(n, 0) >= 3
            for n in (
                "Song of Creation",
                "Pinnacle Emissary",
                "Kappa Cannoneer",
                "Emry, Lurker of the Loch",
                "Mox Opal",
            )
        ):
            target = "affinity"
        elif parent == "living-end" and has("Living End", "Electrodominance"):
            target = "electro-living-end"
        elif (
            parent == "simic-neoform"
            and has(
                "Neoform", "Undercity Informer", "Darklight Phoenix", "Creeping Chill"
            )
            and not main.get("Allosaurus Rider")
        ):
            target = "neoform-oops"
        elif (
            parent == "grixis-goryos"
            and has("Conspiracy Unraveler", "Ghalta, Stampede Tyrant", "Persist")
            and (main.get("Breaking/Entering") or main.get("Breaking // Entering"))
        ):
            target = "conspiracy-reanimator"
        elif (
            parent == "devoted-druid-combo"
            and has("Priest of Titania", "Quirion Ranger", "Ezuri, Renegade Leader")
            and main.get("Llanowar Elves", 0) + main.get("Elvish Mystic", 0) >= 6
        ):
            target = "elves"
        elif (
            parent == "domain-zoo"
            and has("Birthing Ritual", "Risen Reef", "Solitude")
            and not main.get("Territorial Kavu")
        ):
            target = "five-color-ritual"
        elif parent == "azorius-control":
            if (
                colors == "WUB"
                and has("Ketramose, the New Dawn", "Relic of Progenitus")
                and not main.get("Ephemerate")
            ):
                target = "esper-ketramose"
            elif colors == "WUB" and has(
                "Ephemerate", "Psychic Frog", "Quantum Riddler"
            ):
                target = "esper-blink"
            elif colors == "WUB" and has("Counterspell", "Fatal Push"):
                target = "esper-control"
            elif colors == "WUR" and has("Counterspell", "Lightning Helix"):
                target = "jeskai-control"
        elif (
            parent in {"grixis-tempo", "deaths-shadow"}
            and all(
                main.get(n, 0) >= 3
                for n in ("Nethergoyf", "Moonshadow", "Dark Matter Manipulator")
            )
            and main.get("Detective's Phoenix", 0) >= 2
            and main.get("Death's Shadow", 0) <= 1
        ):
            target = "rakdos-delirium"
        elif parent == "oculus-ritual" and has(
            "Warren Soultrader", "Gravecrawler", "Marionette Apprentice"
        ):
            target = "soultrader"
    elif fmt == "standard":
        if (
            parent in {"selesnya-offense", "gruul-delirium"}
            and colors == "WRG"
            and main.get("Practiced Offense")
            and all(
                main.get(n, 0) >= 3
                for n in (
                    "Patchwork Beastie",
                    "Wildfire Wickerfolk",
                    "Fear of Missing Out",
                    "Break Out",
                )
            )
        ):
            # R03: the full graveyard/attack shell takes precedence over the
            # Offense card. Inti is optional; this is not a four-of-only rule.
            target = "naya-delirium"
        elif parent == "golgari-demon" and has(
            "Mutable Explorer", "Thrumming Hivepool", "Taurean Mauler"
        ):
            target = "changelings"
        elif (
            parent == "jeskai-lessons"
            and colors == "WUBR"
            and has("Inevitable Defeat", "Accumulate Wisdom")
        ):
            target = "four-color-lessons"
        elif (
            parent == "izzet-lessons"
            and colors == "URG"
            and has("Mightform Harmonizer", "Full Bore", "Shared Roots")
        ):
            target = "temur-harmonizer"
        elif (
            parent == "temur-harmonizer"
            and colors == "RG"
            and has(
                "Tifa Lockhart", "Mossborn Hydra", "Earthbender Ascension", "Break Out"
            )
        ):
            target = "gruul-landfall"
        elif (
            parent == "mono-red-aggro" and colors == "UR" and main.get("Scalding Viper")
        ):
            target = "izzet-aggro"
    elif fmt == "pauper":
        if parent in {"naya-gates", "selesnya-gates"} and has(
            "Hawkeye's Bow", "Seeker of Skybreak"
        ):
            target = "naya-hawkeye"
        elif (
            parent == "boros-synthesizer"
            and has("Cryogen Relic", "Cast Down", "Tithing Blade")
            and not main.get("Experimental Synthesizer")
        ):
            target = "esper-midrange"
    return target, "恢复历史已确认的策略边界；按完整组件关系识别，仍对新增成员保留审阅"
