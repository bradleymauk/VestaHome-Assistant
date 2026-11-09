"""Independent artwork/identity admission checks; no runtime installation or SQL."""

import copy
import json
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path

from custom_components.vestahome.domain.graphic_catalog import CatalogFormatError, parse_catalog
from tools import import_contracts

ROOT = Path(__file__).resolve().parents[1]
CANDLE = "b34fa6e0-4d76-4fcb-9f82-51dad74b0002"


class GraphicCatalogTests(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / "contracts/spec/graphic-catalog-v1.json").read_text(encoding="utf-8")
        self.document = json.loads(self.text)
        self.catalog = parse_catalog(self.text)

    def test_package_matches_authenticated_source_and_complete_inventory(self):
        self.assertEqual(import_contracts.GRAPHIC_CATALOG.read_bytes(), self.text.encode("utf-8"))
        self.assertEqual(
            [category.name for category in self.catalog.categories],
            ["Color", "Birthday", "Sports", "Music", "Holidays", "Weather", "Food"],
        )
        self.assertEqual(
            [
                sum(asset.category_id == category.identity for asset in self.catalog.assets)
                for category in self.catalog.categories
            ],
            [1, 3, 3, 1, 10, 7, 5],
        )
        # Explicit independent inventory: no enum ordinals or runtime-derived IDs.
        expected = (
            "FullColorSolid BirthdayCandle BirthdayCake BirthdayBalloons "
            "SportsScoreboard SportsPennant MusicGuitar HolidayTree HolidayHeart "
            "HolidayFireworks HolidayUnitedStatesFlag HolidayTurkey HolidayPumpkin "
            "HolidayWitchHat HolidayBlackCat HolidayEaster HolidayValentinesDay "
            "WeatherSunny WeatherPartlyCloudy WeatherCloudy WeatherRain WeatherThunderstorm "
            "WeatherSnow WeatherWindy FoodCoffee FoodWine FoodBeer FoodMargarita "
            "FoodCheeseburger SportsFootballField"
        ).split()
        self.assertEqual({asset.preset_key for asset in self.catalog.assets}, set(expected))
        self.assertEqual(len(self.catalog.assets), 30)
        self.assertEqual(sum(len(asset.variants) for asset in self.catalog.assets), 48)
        for asset in self.catalog.assets:
            self.assertEqual(len(asset.message.bits), 6)
            self.assertTrue(all(len(row) == 22 for row in asset.message.bits))

    def test_candle_known_cells_and_variant_preserve_fixed_accents(self):
        candle = self.catalog.asset(CANDLE)
        self.assertEqual(candle.preset_key, "BirthdayCandle")
        self.assertEqual(candle.name, "Candle")
        for color in ("Orange", "Blue", "Black", "White"):
            expected = [["Blank"] * 22 for _ in range(6)]
            for row in range(2, 6):
                for column in range(9, 13):
                    expected[row][column] = color
            for row, column in ((0, 10), (0, 11), (1, 9), (1, 12)):
                expected[row][column] = "Yellow"
            for column in (10, 11):
                expected[1][column] = "Orange"
            for row, column in ((2, 9), (2, 12), (4, 9), (4, 12)):
                expected[row][column] = "White"
            self.assertEqual(candle.colored_message(color).bits, tuple(map(tuple, expected)))
        self.assertEqual(candle.message, candle.colored_message("Orange"))

    def test_immutable_lookup_and_explicit_variant_selection(self):
        candle = self.catalog.asset(CANDLE)
        with self.assertRaises(FrozenInstanceError):
            candle.name = "changed"
        with self.assertRaises(TypeError):
            candle.message.bits[0][0] = "Red"
        with self.assertRaises(CatalogFormatError):
            candle.colored_message("blue")
        with self.assertRaises(CatalogFormatError):
            self.catalog.asset("Candle")
        fixed = next(asset for asset in self.catalog.assets if not asset.variants)
        with self.assertRaises(CatalogFormatError):
            fixed.colored_message(fixed.default_color)
        self.document["assets"][0]["message"]["bits"][0][0] = "Red"
        self.assertEqual(parse_catalog(self.text), self.catalog)

    def test_malformed_envelopes_and_duplicate_members_fail_safely(self):
        for text in (
            None,
            "",
            "[]",
            "{" * 2000,
            self.text + "{}",
            self.text.replace('"schemaVersion": 1', '"schemaVersion": 1, "schemaVersion": 1', 1),
            self.text.replace('"schemaVersion": 1', '"schemaVersion": NaN', 1),
            " " * (256 * 1024 + 1),
        ):
            with self.subTest(kind=type(text)), self.assertRaises(CatalogFormatError) as caught:
                parse_catalog(text)
            self.assertEqual(str(caught.exception), "invalid_graphic_catalog")

    def test_registry_metadata_and_full_payload_fail_closed(self):
        mutations = (
            lambda d: d.update(schemaVersion=True),
            lambda d: d.update(revision=2),
            lambda d: d.update(unreviewed=True),
            lambda d: d["categories"][0].update(id="00000000-0000-0000-0000-000000000000"),
            lambda d: d["categories"][0].update(id="b34fa6e0-4d76-4fcb-9f82-51dad74a0001"),
            lambda d: d["categories"][0].update(name=" saved "),
            lambda d: d["categories"][0].update(name="birthday"),
            lambda d: d["assets"][0].update(id=d["categories"][0]["id"]),
            lambda d: d["assets"][0].update(presetKey=d["assets"][1]["presetKey"]),
            lambda d: d["assets"][0].update(categoryId="unknown"),
            lambda d: d["assets"][0].update(name="candle"),
            lambda d: d["assets"][0].update(deviceType="Note"),
            lambda d: d["assets"][0].update(supportsColor=1),
            lambda d: d["assets"][0].update(defaultColor="blue"),
            lambda d: d["assets"][0].update(variants=[]),
            lambda d: d["assets"][0]["message"].update(rows=True),
            lambda d: d["assets"][0]["message"]["bits"][0].pop(),
            lambda d: d["assets"][0]["message"]["bits"][0].__setitem__(0, 63),
            lambda d: d["assets"][0]["message"]["bits"][0].__setitem__(0, "unknown"),
            lambda d: d["assets"][0]["variants"].reverse(),
            lambda d: d["assets"][0]["variants"][0].update(extra=True),
            lambda d: d["assets"][0]["variants"][0]["message"].update(columns=21),
            lambda d: d["assets"].pop(),
        )
        for index, mutate in enumerate(mutations):
            changed = copy.deepcopy(self.document)
            mutate(changed)
            with self.subTest(index=index), self.assertRaises(CatalogFormatError):
                parse_catalog(json.dumps(changed))

    def test_import_rejects_invalid_catalog_before_any_write(self):
        from unittest.mock import patch

        lock = import_contracts.load_lock()
        contents = {
            path: (ROOT / "contracts" / path).read_bytes() for path in import_contracts.PATHS
        }
        contents["spec/graphic-catalog-v1.json"] = b"{}"
        with patch.object(import_contracts, "authenticate"):
            with patch.object(import_contracts, "load_lock", return_value=lock):
                with patch.object(import_contracts.subprocess, "run") as run:
                    run.side_effect = [
                        type("Result", (), {"returncode": 0, "stdout": contents[path]})()
                        for path in sorted(import_contracts.PATHS)
                        if lock.get("textResourceRevision")
                        or path not in lock.get("textResourceOverrides", {})
                    ]
                    with (
                        patch.object(
                            Path,
                            "read_bytes",
                            autospec=True,
                            side_effect=lambda path: contents[
                                path.relative_to(Path("synthetic").resolve()).as_posix()
                            ],
                        ),
                        patch.object(Path, "write_bytes") as write,
                    ):
                        with self.assertRaises(CatalogFormatError):
                            import_contracts.import_or_check(Path("synthetic"))
                        write.assert_not_called()
