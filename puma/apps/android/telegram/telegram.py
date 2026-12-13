import time

from puma.apps.android.telegram import logger
from puma.apps.android.telegram.xpaths import *
from puma.state_graph.action import action
from puma.state_graph.popup_handler import PopUpHandler
from puma.state_graph.puma_driver import supported_version, PumaDriver, PumaClickException
from puma.state_graph.state import SimpleState, ContextualState, State, compose_clicks
from puma.state_graph.state_graph import StateGraph

TELEGRAM_PACKAGE = 'org.telegram.messenger'
TELEGRAM_WEB_PACKAGE = 'org.telegram.messenger.web'


class TeleGramChatState(SimpleState, ContextualState):
    """
    State defining a Telegram chat screen (group or 1 on 1)
    """

    def __init__(self, parent_state: State):
        super().__init__([CHAT_STATE_MESSAGE_TEXTBOX, CHAT_STATE_GIF_BUTTON],
                         parent_state=parent_state)

    def validate_context(self, driver: PumaDriver, conversation: str = None) -> bool:
        if not conversation:
            return True
        return driver.is_present(CHAT_STATE_CONVERSATION_NAME.format(conversation=conversation))

    @staticmethod
    def go_to_chat(driver: PumaDriver, conversation: str):
        if not conversation:
            raise ValueError(f'Cannot open a conversation without a conversation name')
        driver.click(CHAT_OVERVIEW_SEARCH_BUTTON)
        driver.send_keys(SEARCH_INPUT_FIELD, conversation)
        driver.click(FIRST_SEARCH_HIT.format(conversation=conversation))


class TelegramChatSettingsState(SimpleState, ContextualState):
    """
    State defining the chat settings screen of a Telegram conversation (group or 1 on 1).
    """

    def __init__(self, parent_state: State):
        super().__init__(
            [CHAT_SETTINGS_STATE_BACK, CHAT_SETTINGS_STATE_THREE_DOTS, CHAT_SETTINGS_STATE_CONVERSATION_NAME],
            parent_state=parent_state,
            # invalid_xpaths is needed because this state was confused with the send_from_gallery state
            invalid_xpaths=[SEND_FROM_GALLERY_MEDIA_SWITCH.format(index=1)])

    def validate_context(self, driver: PumaDriver, conversation: str = None) -> bool:
        if conversation is None:
            return True
        return driver.is_present(CHAT_SETTINGS_STATE_CONVERSATION_NAME_CONTEXT.format(conversation=conversation))

    @staticmethod
    def can_add_members(driver: PumaDriver):
        return driver.is_present(CHAT_SETTINGS_STATE_ADD_MEMBERS)

    @staticmethod
    def open_chat_settings(driver: PumaDriver, conversation: str):
        driver.click(CHAT_STATE_CONVERSATION_NAME.format(conversation=conversation))


@supported_version("13.4.6")
class Telegram(StateGraph):
    """
    A class representing a state graph for managing UI states and transitions in the Telegram Messenger application.

    This class uses a state machine approach to manage transitions between different states
    of the Telegram user interface. It provides methods to navigate between states, validate states,
    and handle unexpected states or errors.
    """
    conversations_state = SimpleState(
        [CHAT_OVERVIEW_NEW_MESSAGE_BUTTON, CHAT_OVERVIEW_SEARCH_BUTTON, CHAT_OVERVIEW_NAV_MENU_BUTTON],
        initial_state=True)
    chat_state = TeleGramChatState(parent_state=conversations_state)
    chat_settings_state = TelegramChatSettingsState(parent_state=chat_state)
    call_state = SimpleState([CALL_STATE_END_CALL_BUTTON, CALL_STATE_MUTE_BUTTON, CALL_STATE_SPEAKER_BUTTON],
                             parent_state=chat_state)
    send_media_state = SimpleState(
        [SEND_MEDIA_STATE_GALLERY_BUTTON, SEND_MEDIA_STATE_FILE_BUTTON, SEND_MEDIA_STATE_LOCATION_BUTTON],
        parent_state=chat_state)
    send_from_gallery_state = SimpleState(
        [SEND_FROM_GALLERY_STATE_BACK_BUTTON, SEND_FROM_GALLERY_FOLDER_PICKER,
         SEND_FROM_GALLERY_THREE_DOTS_BUTTON, SEND_FROM_GALLERY_MEDIA_SWITCH.format(index=1)],
        parent_state=chat_state)  # pressing back goes to the chat state
    new_message_state = SimpleState(
        [NEW_MESSAGE_STATE_NEW_GROUP_BUTTON, NEW_MESSAGE_STATE_NEW_CHANNEL_BUTTON,
         NEW_MESSAGE_STATE_CREATE_NEW_CONTACT_BUTTON],
        parent_state=conversations_state)

    conversations_state.to(chat_state, TeleGramChatState.go_to_chat)
    chat_state.to(call_state, compose_clicks([CHAT_STATE_CALL_BUTTON], name="press_call_button"))
    chat_state.to(chat_settings_state, TelegramChatSettingsState.open_chat_settings)
    chat_state.to(send_media_state, compose_clicks([CHAT_STATE_MEDIA_BUTTON], name="press_attachment_button", wait=1))
    send_media_state.to(send_from_gallery_state,
                        compose_clicks([SEND_MEDIA_STATE_GALLERY_BUTTON], name='press_gallery_button', wait=1))
    conversations_state.to(new_message_state,
                           compose_clicks([CHAT_OVERVIEW_NEW_MESSAGE_BUTTON], name='press_new_message_button'))

    def __init__(self, device_udid, telegram_web_version: bool = False, **kwargs):
        """
        Initializes Telegram messenger with a device UDID.

        :param device_udid: The unique device identifier for the Android device.
        :param telegram_web_version: Whether to use Telegram Web instead of Telegram.
        :param kwargs: Optional arguments passed to the StateGraph, such as appium_server or desired_capabilities.
        """
        package = TELEGRAM_WEB_PACKAGE if telegram_web_version else TELEGRAM_PACKAGE
        StateGraph.__init__(self, device_udid, package, **kwargs)
        self.add_popup_handler(PopUpHandler([CONTACTS_POPUP_TEXT], [CONTACTS_POPUP_NOT_NOW]))

    @action(chat_state)
    def send_message(self, message: str, conversation: str = None):
        """
        Sends a regular text based message.
        Can be done in a given conversation or the current conversation.

        :param message: the message to send
        :param conversation: the conversation (group or 1 on 1) to send the message in. Not needed when already in a conversation.
        """
        # self.driver.click(CHAT_STATE_MESSAGE_TEXTBOX)
        self.driver.send_keys(CHAT_STATE_MESSAGE_TEXTBOX, message)
        # send_button = self.driver.get_element('//android.view.View[@content-desc="Send"]')
        # Telegram has a horrible UI; the bounds of the send button are defined incorrectly so we need to click off-center
        self.driver.click(CHAT_STATE_SEND_BUTTON, 0.8, 0.5)

    @action(chat_state)
    def send_voice_message(self, duration: int, conversation: str = None):
        """
        Sends a voice message. This is a short audio clip that can be recorded in the chat screen.
        Can be done in a given conversation or the current conversation.

        :param duration: the duration of the voice message.
        :param conversation: the conversation (group or 1 on 1) to send the message in. Not needed when already in a conversation.
        """
        if not self._in_voice_message_mode():
            self.driver.click(CHAT_STATE_RECORD_VIDEO_OR_AUDIO_MESSAGE)
        self.driver.long_click_element(CHAT_STATE_RECORD_VIDEO_OR_AUDIO_MESSAGE, duration)

    @action(chat_state)
    def send_video_message(self, duration: int, conversation: str = None):
        """
        Sends a video message. This is a short video clip that can be recorded in the chat screen.
        Can be done in a given conversation or the current conversation.

        :param duration: the duration of the video message.
        :param conversation: the conversation (group or 1 on 1) to send the message in. Not needed when already in a conversation.
        """
        if self._in_voice_message_mode():
            self.driver.click(CHAT_STATE_RECORD_VIDEO_OR_AUDIO_MESSAGE)
        self.driver.long_click_element(CHAT_STATE_RECORD_VIDEO_OR_AUDIO_MESSAGE, duration)

    @action(send_from_gallery_state, end_state=chat_state)
    def send_media_from_gallery(self, media_index: int | list[int],
                                caption: str = None,
                                folder: str | int = None,
                                conversation: str = None):
        """
        Sends one or more video or picture. This is a short audio clip that can be recorded in the chat screen.
        Can be done in a given conversation or the current conversation.

        :param media_index: the index or indices of the media files to send. This is the 1-based index of the thumbnails
        seen in the media picker.
        :param caption: An optional text message attached to the media file(s)
        :param folder: The name of the folder in which the files are stored. Optional: if none given the default
        'Gallery' section is used.
        :param conversation: the conversation (group or 1 on 1) to send the media in. Not needed when already in a
        conversation.
        """
        if not media_index:
            raise ValueError(f'Cannot send media from gallery without a proper set of indices')
        # open folder if needed
        if folder:
            self.driver.click(SEND_FROM_GALLERY_FOLDER_PICKER)
            if isinstance(folder, str):
                self.driver.click(SEND_FROM_GALLERY_FOLDER_BY_NAME.format(folder=folder))
            else:
                self.driver.click(f'//android.widget.LinearLayout/android.view.View[{folder}]')
        # select picture/video
        if isinstance(media_index, int):
            media_index = [media_index]
        clicked = 0
        for i in media_index:
            try:
                if i in [2, 3]:  # these switches can be obscured by other UI elements. We do a long press for those
                    self.driver.long_click_element(f'{SEND_FROM_GALLERY_MEDIA_SWITCH.format(index=i)}/..')
                else:
                    self.driver.click(SEND_FROM_GALLERY_MEDIA_SWITCH.format(index=i))
                self.gtl_logger.info(f'Selected gallery item with index {i}')
                clicked += 1
            except PumaClickException:
                logger.warning(f'Could not select media with index {i}. Are enough media files present?')
        if clicked == 0:
            raise PumaClickException(
                f'Tried to select gallery items with indexes {media_index}, but could not select any of them.')
        if caption:
            self.driver.send_keys('//android.widget.EditText[@text]', caption)
            self.gtl_logger.info(f'Entered caption {caption}')
        # send button
        self.driver.click('//android.widget.Button')
        self.gtl_logger.info(f'Pressed send button')
        time.sleep(1)

    @action(chat_state, end_state=call_state)
    def start_call(self, conversation: str = None):
        """
        Starts a voice call in the current or given conversation.

        :param conversation: the conversation (group or 1 on 1) to make the call in. Not needed when already in a
        conversation.
        """
        self.driver.click(CHAT_STATE_CALL_BUTTON)

    def answer_call(self):
        """
        Answer when receiving a call via Telegram.
        """
        self.driver.open_notifications()
        # The answer button is the second action of the incoming call notification; its content-desc depends on the
        # language of the device.
        ANSWER_CALL_NOTIFICATION_BUTTON = '//android.widget.TextView[@text="Incoming call"]/ancestor::*[@resource-id="android:id/status_bar_latest_event_content"]//android.widget.Button[@resource-id="android:id/action0"][2]'
        if not self.driver.is_present(ANSWER_CALL_NOTIFICATION_BUTTON, implicit_wait=5):
            self.driver.back()
            raise PumaClickException('Tried to answer call, but couldn\'t find notification to answer any calls')
        self.driver.click(ANSWER_CALL_NOTIFICATION_BUTTON)

    @action(call_state)
    def mute_mic(self, conversation: str = None):
        """
        Mutes or unmutes the microphone when in a call.
        :param conversation: The conversation of the call. Optional: not needed when already in the call
        """
        self.driver.click(CALL_STATE_MUTE_BUTTON)

    def end_call(self):
        """
        Ends the current Telegram call. If no call is in progress, this will log a warning but not raise an error.
        """
        if self.current_state != Telegram.call_state:
            self.gtl_logger.warning(f'Tried to end a call, but no call was in progress')
        self.driver.click(CALL_STATE_END_CALL_BUTTON)

    @action(send_media_state, end_state=chat_state)
    def send_current_location(self, conversation: str = None):
        """
        Sends the current location.
        Can be done in a given conversation or the current conversation.

        :param conversation: the conversation (group or 1 on 1) to send the message in. Not needed when already in a conversation.
        """
        self.driver.click(SEND_MEDIA_STATE_LOCATION_BUTTON)
        self.driver.click(SEND_MEDIA_STATE_MY_LOCATION_BUTTON)
        self.driver.click(SEND_MEDIA_STATE_SEND_CURRENT_LOCATION_BUTTON)
        time.sleep(1)  # the chat screen is validated directly after the action, wait for the sheet to close

    @action(send_media_state, end_state=chat_state)
    def send_live_location(self, conversation: str = None, duration_option: int | str = 1):
        """
        Sends a live location, updating the chat participants of the location for a given amount of time.
        Can be done in a given conversation or the current conversation.

        :param duration_option: the duration option to pick. Typically, the UI offers the choices of 15m, 1 hour and 8
        hours. You can either the index of the option (the first option has index 1) or a string that occurs in the UI
        text (e.g. "15 min"). The latter might change, so an index is probably more stable.
        :param conversation: the conversation (group or 1 on 1) to send the message in. Not needed when already in a conversation.
        """
        self.driver.click(SEND_MEDIA_STATE_LOCATION_BUTTON)
        # the map screen loads slowly, so wait for the button; it is only absent when live location is already shared
        if not self.driver.is_present(SEND_MEDIA_STATE_LIVE_LOCATION_BUTTON, implicit_wait=5):
            self.gtl_logger.warning(f'Could not share live location, was live location already being shared?')
            self.driver.back()
            return
        self.driver.click(SEND_MEDIA_STATE_LIVE_LOCATION_BUTTON)
        if isinstance(duration_option, int):
            self.driver.click(SEND_MEDIA_STATE_LIVE_LOCATION_DURATION_OPTION_INDEX.format(duration=duration_option))
        else:
            xpath = SEND_MEDIA_STATE_LIVE_LOCATION_DURATION_OPTION_TEXT.format(duration=duration_option)
            if not self.driver.is_present(xpath, implicit_wait=1):
                raise PumaClickException(
                    f'Could not select option for live location sharing with name "{duration_option}". Is this option present in the UI?')
            self.driver.click(xpath)
        self.driver.click(SEND_MEDIA_STATE_LIVE_LOCATION_SHARE_BUTTON)
        time.sleep(1)

    @action(chat_state)
    def stop_live_location_sharing(self, conversation: str = None):
        """
        Stops live location sharing in a conversation.

        :param conversation: the conversation (group or 1 on 1) to send the message in. Not needed when already in a conversation.
        """
        if not self.driver.is_present(CHAT_STATE_STOP_LIVE_LOCATION_SHARING_BUTTON):
            self.gtl_logger.warning(f'Could not stop sharing live location as it wasn\'t shared.')
            return
        self.driver.click(CHAT_STATE_STOP_LIVE_LOCATION_SHARING_BUTTON)
        self.driver.click(CHAT_STATE_STOP_LIVE_LOCATION_CONFIRM_BUTTON)
        time.sleep(1)

    @action(new_message_state, end_state=chat_state)
    def create_group(self, group_name: str, members: list[str] = [], auto_delete: int = None):
        """
        Create a new chat group.

        :param group_name: the name of the new chat group
        :param members: Optional: a list of members to add when creating the group.
        :param auto_delete: optional: select the auto-delete option to use (1-based index). Off by default.
        """
        if auto_delete is not None and auto_delete not in [1, 2, 3]:
            raise ValueError(f'Unsupported auto-delete option: {auto_delete}')
        self.driver.click(NEW_MESSAGE_STATE_NEW_GROUP_BUTTON)
        for member in members:
            self.gtl_logger.info(f'adding group member {member}')
            self.driver.click(NEW_GROUP_MEMBER.format(member=member))
        self.driver.click(NEW_GROUP_NEXT)
        self.gtl_logger.info(f'Entering group name "{group_name}" and setting auto-delete option')
        self.driver.send_keys(NEW_GROUP_NAME_INPUT, group_name)
        if auto_delete:
            self.driver.click(NEW_GROUP_AUTO_DELETE_OPTION)
            self.driver.click(f'//android.widget.LinearLayout/android.widget.FrameLayout[{auto_delete}]')
        self.driver.click(NEW_GROUP_DONE_BUTTON)

    @action(chat_settings_state)
    def add_members(self, new_members: list[str], conversation: str):
        """
        Adds members to a given chat group.

        :param new_members: a list of members to add to the group.
        :param conversation: the chat group name to add the members to.
        :raises PumaClickException: If not a valid group chat, or if the current user does not have permissions to
        add members.
        """
        if not Telegram.chat_settings_state.can_add_members(self.driver):
            raise PumaClickException(f"Cannot add members in conversation {conversation}. "
                                     f"Check whether it is a group and whether permissions are setup correctly.")
        self.driver.click(CHAT_SETTINGS_STATE_ADD_MEMBERS)
        for name in new_members:
            self.driver.send_keys(CHAT_SETTINGS_STATE_ADD_MEMBERS_SEARCH, name)
            try:
                self.driver.click(
                    f'//androidx.recyclerview.widget.RecyclerView//android.widget.TextView[lower-case(@text)=lower-case("{name}")]')
            except PumaClickException:
                raise PumaClickException(
                    f'Could not add member {name} as it could not be found in the UI after a search')
        self.driver.click(CHAT_SETTINGS_STATE_ADD_MEMBERS_NEXT)
        self.driver.click('//android.widget.TextView[@text="Add"]')

    @action(chat_settings_state)
    def remove_member(self, member: str, conversation: str = None):
        """
        Removes a member from a chat group.

        :param member: the member to remove.
        :param conversation: the group chat to remove the user from. Not needed when already in a group chat.
        :raises PumaClickException: If not a valid group chat, or if the current user does not have permissions to
        remove members.
        """
        if not Telegram.chat_settings_state.can_add_members(self.driver):
            raise PumaClickException(f"Cannot remove members in conversation {conversation}. "
                                     f"Check whether it is a group and whether permissions are setup correctly.")
        self.driver.long_click_element(CHAT_SETTINGS_STATE_MEMBER_CONTEXT.format(member=member))
        self.driver.click(CHAT_SETTINGS_STATE_REMOVE_MEMBER_BUTTON)

    @action(chat_settings_state)
    def edit_group_name(self, conversation: str, new_group_name: str):
        """
        Changes the name of a chat group.

        :param conversation: the chat group to rename
        :param new_group_name: the new chat group name
        :raises PumaClickException: If not a valid group chat, or if the current user does not have permissions to
        rename the group.
        """
        if not Telegram.chat_settings_state.can_add_members(self.driver):
            raise PumaClickException(f"Cannot rename conversation {conversation}. "
                                     f"Check whether it is a group and whether permissions are setup correctly.")
        self.driver.click(CHAT_SETTINGS_EDIT_GROUP_BUTTON)
        self.driver.send_keys(EDIT_GROUP_NAME, new_group_name)
        self.driver.click(EDIT_GROUP_DONE)

    @action(chat_settings_state)
    def edit_group_description(self, conversation: str, description: str):
        """
        Changes the description of a chat group.

        :param conversation: the chat group to rename
        :param description: the new description of the chat group
        :raises PumaClickException: If not a valid group chat, or if the current user does not have permissions to
        add members.
        """
        if not Telegram.chat_settings_state.can_add_members(self.driver):
            raise PumaClickException(f"Cannot rename conversation {conversation}. "
                                     f"Check whether it is a group and whether permissions are setup correctly.")
        self.driver.click(CHAT_SETTINGS_EDIT_GROUP_BUTTON)
        self.driver.send_keys(EDIT_GROUP_DESCRIPTION, description)
        self.driver.click(EDIT_GROUP_DONE)

    @action(chat_state)
    def delete_and_leave_group(self, conversation: str):
        """
        Leaves the group and deletes it from the conversations overview.

        :param conversation: the name of the group chat to leave.
        """
        self.driver.click(CHAT_STATE_THREE_DOTS)
        self.driver.click(CHAT_STATE_DELETE_AND_LEAVE_GROUP)
        if self.driver.is_present(CHAT_STATE_DELETE_AND_LEAVE_GROUP_FOR_ALL):
            self.driver.click(CHAT_STATE_DELETE_AND_LEAVE_GROUP_FOR_ALL)
        self.driver.click(CHAT_STATE_DELETE_AND_LEAVE_GROUP_CONFIRM_BUTTON)

    def _in_voice_message_mode(self):
        return self.driver.get_element(CHAT_STATE_RECORD_VIDEO_OR_AUDIO_MESSAGE).get_attribute(
            'content-desc') == 'Record voice message'
