import unittest
import pandas as pd
from scanner.support_resistance_zone_validations import detect_zone_overlaps


class ZoneOverlapTests(unittest.TestCase):
    def test_classification_and_original_indexes(self):
        zones = pd.DataFrame([
            {"ZONE_TYPE": "SUPPORT", "ZONE_LOWER": 100.0, "ZONE_UPPER": 105.0},
            {"ZONE_TYPE": "SUPPORT", "ZONE_LOWER": 103.0, "ZONE_UPPER": 108.0},
            {"ZONE_TYPE": "SUPPORT", "ZONE_LOWER": 100.0, "ZONE_UPPER": 105.0},
            {"ZONE_TYPE": "RESISTANCE", "ZONE_LOWER": 200.0, "ZONE_UPPER": 210.0},
            {"ZONE_TYPE": "RESISTANCE", "ZONE_LOWER": 202.0, "ZONE_UPPER": 205.0},
            {"ZONE_TYPE": "RESISTANCE", "ZONE_LOWER": 210.0, "ZONE_UPPER": 215.0},
        ], index=[10, 11, 12, 20, 21, 22])
        found = detect_zone_overlaps(zones, "1h")
        self.assertEqual(len(found), 4)
        self.assertTrue(any(x["ZONE_INDEX_A"] == 10 and x["ZONE_INDEX_B"] == 12 and x["CLASSIFICATION"] == "EXACT_DUPLICATE" for x in found))
        self.assertTrue(any(x["ZONE_INDEX_A"] == 20 and x["ZONE_INDEX_B"] == 21 and x["CLASSIFICATION"] == "CONTAINMENT" for x in found))
        self.assertFalse(any(x["ZONE_INDEX_B"] == 22 for x in found))  # boundary touch only


if __name__ == "__main__":
    unittest.main()
