from collections.abc import Sequence

GOOGLE_MAPS_PACKAGE = 'com.google.android.apps.maps'

# The close button of the card of a place and of the directions
CARD_CLOSE_BUTTON = f'//android.widget.Button[@resource-id="{GOOGLE_MAPS_PACKAGE}:id/terra_navigation_header_close_button"]'

# The content description of the search box is its hint text, which differs between devices, so it is not used
HOME_SEARCH_BOX = f'//android.widget.EditText[@resource-id="{GOOGLE_MAPS_PACKAGE}:id/search_omnibox_text_box"]'
HOME_EXPLORE_TAB = f'//android.widget.FrameLayout[@resource-id="{GOOGLE_MAPS_PACKAGE}:id/explore_tab_strip_button"]'

SEARCH_EDIT_TEXT = f'//android.widget.EditText[@resource-id="{GOOGLE_MAPS_PACKAGE}:id/search_omnibox_edit_text"]'
SEARCH_FIRST_SUGGESTION = f'//*[@resource-id="{GOOGLE_MAPS_PACKAGE}:id/typed_suggest_container"]/*[1]'
SEARCH_NAVIGATE_UP = f'//android.widget.Button[@resource-id="{GOOGLE_MAPS_PACKAGE}:id/search_omnibox_menu_button"]'
# A suggestion that is a search phrase instead of a place shows a list of results
SEARCH_RESULT_LIST = f'//*[@resource-id="{GOOGLE_MAPS_PACKAGE}:id/search_list_layout"]'
SEARCH_FIRST_RESULT = f'{SEARCH_RESULT_LIST}/*[1]'

# A transit station, such as an airport station, has a Directions tab instead of a button. The tab has only a text.
PLACE_DIRECTIONS_BUTTON = ('//android.widget.Button[starts-with(@content-desc, "Directions to")]'
                           ' | //android.widget.TextView[@text="Directions"]/..')

DIRECTIONS_START_LOCATION = '//android.widget.TextView[starts-with(@content-desc, "Start location")]'
DIRECTIONS_DRIVING_MODE = '//android.widget.LinearLayout[starts-with(@content-desc, "Driving mode")]'
DIRECTIONS_START_BUTTON = '//android.widget.Button[@content-desc="Start"]'

NAVIGATION_TIME_REMAINING = f'//android.widget.TextView[@resource-id="{GOOGLE_MAPS_PACKAGE}:id/navigation_time_remaining_label"]'
NAVIGATION_CLOSE_BUTTON = '//android.widget.ImageView[@content-desc="Close navigation"]'


def _content_desc_starts_with(mode: str | Sequence[str]) -> tuple[str, bool]:
    prefixes = (mode,) if isinstance(mode, str) else tuple(mode)
    if not prefixes or not all(isinstance(prefix, str) and prefix for prefix in prefixes):
        raise ValueError('mode must be a non-empty string or sequence of non-empty strings')
    condition = ' or '.join(f'starts-with(@content-desc, "{prefix}")' for prefix in prefixes)
    return condition, len(prefixes) > 1


def transport_mode_button(mode: str | Sequence[str]) -> str:
    """
    :param mode: The start of the content description of the transport mode, such as 'Driving mode',
                 or a sequence of accepted prefixes (for example across en-US and en-GB locales).
    :return: The XPath of the button that selects the transport mode in the directions.
    """
    condition, _ = _content_desc_starts_with(mode)
    return f'//android.widget.LinearLayout[{condition}]'


def selected_transport_mode_button(mode: str | Sequence[str]) -> str:
    """
    :param mode: The start of the content description of the transport mode, such as 'Driving mode',
                 or a sequence of accepted prefixes (for example across en-US and en-GB locales).
    :return: The XPath of the button of the transport mode, if that transport mode is selected.
    """
    condition, is_multiple = _content_desc_starts_with(mode)
    if is_multiple:
        condition = f'({condition})'
    return f'//android.widget.LinearLayout[{condition} and @selected="true"]'
