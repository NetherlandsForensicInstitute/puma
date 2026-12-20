import unittest

from lxml import etree

from puma.apps.android.google_maps.google_maps import TRANSPORT_MODE_PREFIXES, TransportType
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
        prefixes = TRANSPORT_MODE_PREFIXES[TransportType.BIKE]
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
        xml_en_us = etree.fromstring(
            '<hierarchy>'
            '  <android.widget.LinearLayout content-desc="Driving mode: 12 minutes" selected="true" />'
            '  <android.widget.LinearLayout content-desc="Bicycling mode: 15 minutes" selected="false" />'
            '</hierarchy>'
        )
        xml_en_gb = etree.fromstring(
            '<hierarchy>'
            '  <android.widget.LinearLayout content-desc="Driving mode: 2 hours 3 minutes" selected="true" />'
            '  <android.widget.LinearLayout content-desc="Cycling mode: 8 hours 57 minutes" selected="false" />'
            '</hierarchy>'
        )
        xml_en_gb_selected = etree.fromstring(
            '<hierarchy>'
            '  <android.widget.LinearLayout content-desc="Driving mode: 2 hours 3 minutes" selected="false" />'
            '  <android.widget.LinearLayout content-desc="Cycling mode: 8 hours 57 minutes" selected="true" />'
            '</hierarchy>'
        )
        prefixes = TRANSPORT_MODE_PREFIXES[TransportType.BIKE]
        btn_xpath = transport_mode_button(prefixes)
        sel_xpath = selected_transport_mode_button(prefixes)

        self.assertEqual(len(xml_en_us.xpath(btn_xpath)), 1)
        self.assertEqual(len(xml_en_us.xpath(sel_xpath)), 0)
        self.assertEqual(len(xml_en_gb.xpath(btn_xpath)), 1)
        self.assertEqual(len(xml_en_gb.xpath(sel_xpath)), 0)
        self.assertEqual(len(xml_en_gb_selected.xpath(sel_xpath)), 1)

    def test_empty_mode_rejected(self) -> None:
        with self.assertRaises(ValueError):
            transport_mode_button(())
        with self.assertRaises(ValueError):
            selected_transport_mode_button([''])


if __name__ == '__main__':
    unittest.main()
