import unittest
from xml.etree import ElementTree

import elementpath

from puma.apps.android.google_maps.google_maps import TransportType
from puma.apps.android.google_maps.xpaths import (
    selected_transport_mode_button,
    transport_mode_button,
)


class TestGoogleMapsXpaths(unittest.TestCase):
    def test_single_string_backwards_compatible(self) -> None:
        self.assertEqual(
            transport_mode_button('Driving mode'),
            '//android.widget.LinearLayout[starts-with(@content-desc, "Driving mode")]',
        )
        self.assertEqual(
            selected_transport_mode_button('Driving mode'),
            '//android.widget.LinearLayout[starts-with(@content-desc, "Driving mode") and @selected="true"]',
        )

    def test_multiple_prefixes_parenthesised_for_selected(self) -> None:
        prefixes = TransportType.BIKE.value
        self.assertEqual(
            transport_mode_button(prefixes),
            '//android.widget.LinearLayout[starts-with(@content-desc, "Bicycling mode") '
            'or starts-with(@content-desc, "Cycling mode")]',
        )
        self.assertEqual(
            selected_transport_mode_button(prefixes),
            '//android.widget.LinearLayout[(starts-with(@content-desc, "Bicycling mode") '
            'or starts-with(@content-desc, "Cycling mode")) and @selected="true"]',
        )

    def test_bike_matches_en_us_and_en_gb_without_false_selected_match(self) -> None:
        prefixes = TransportType.BIKE.value
        for label in ('Bicycling mode', 'Cycling mode'):
            for selected in ('false', 'true'):
                with self.subTest(label=label, selected=selected):
                    driving_selected = "false" if selected == "true" else "true"
                    hierarchy = ElementTree.fromstring(
                        '<hierarchy>'
                        '  <android.widget.LinearLayout content-desc="Driving mode: 12 minutes" '
                        f'selected="{driving_selected}" />'
                        f'  <android.widget.LinearLayout content-desc="{label}: 15 minutes" selected="{selected}" />'
                        '</hierarchy>'
                    )
                    bike = hierarchy[1]
                    self.assertEqual(elementpath.select(hierarchy, transport_mode_button(prefixes)), [bike])
                    self.assertEqual(
                        elementpath.select(hierarchy, selected_transport_mode_button(prefixes)),
                        [bike] if selected == 'true' else [],
                    )

    def test_empty_mode_rejected(self) -> None:
        with self.assertRaises(ValueError):
            transport_mode_button(())
        with self.assertRaises(ValueError):
            selected_transport_mode_button([''])


if __name__ == '__main__':
    unittest.main()
