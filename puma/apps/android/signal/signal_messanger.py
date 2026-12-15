import time

from puma.apps.android.signal.xpaths import *
from puma.state_graph.action import action
from puma.state_graph.puma_driver import Platform, PumaDriver
from puma.state_graph.state import SimpleState, compose_clicks, ContextualState, State
from puma.state_graph.state_graph import StateGraph

APPLICATION_PACKAGE = 'org.thoughtcrime.securesms'

class ChatState(SimpleState, ContextualState):
    def __init__(self, parent_state: State):
        super().__init__([TEXT_BOX, CHAT_TITLE], parent_state=parent_state)

    def validate_context(self, driver: PumaDriver, conversation:str=None) -> bool:
        if conversation is None:
            return True
        expected_element = CHAT_TITLE_WITH_NAME.format(conversation)
        return driver.is_present(expected_element)

def go_to_chat(driver: PumaDriver, conversation:str):
    driver.click(CONVERSATION_ITEM_WITH_NAME.format(conversation))


class Signal(StateGraph):
    platform = Platform.ANDROID
    # states
    conversations_state = SimpleState([SETTINGS_SHORTCUT, STORIES_BUTTON, CHATS_BUTTON], initial_state=True)
    chat_state = ChatState(parent_state=conversations_state)

    # transitions
    conversations_state.to(chat_state, go_to_chat)

    def __init__(self, device_udid: str, **kwargs):
        StateGraph.__init__(self, device_udid, APPLICATION_PACKAGE, **kwargs)

    @action(chat_state)
    def send_message(self, message:str, conversation:str=None):
        self.driver.send_keys(TEXT_BOX, message)
        self.driver.click(SEND_BUTTON)

if __name__ == '__main__':
    alice = Signal('32131JEHN38079')
    bob = Signal('34281JEHN03866')
    alice.send_message('Hi Bob!', conversation='Bob')
    bob.send_message('Hi Alice!', conversation='alice')
    alice.send_message('how are you?')
    bob.send_message('fine!')
