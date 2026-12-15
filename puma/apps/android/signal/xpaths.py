# conversations state
SETTINGS_SHORTCUT = '//android.view.View[lower-case(@content-desc)="settings shortcut"]'
STORIES_BUTTON = '//android.widget.TextView[@text="Stories"]'
CHATS_BUTTON = '//android.widget.TextView[@text="Chats"]'

CONVERSATIONS_LIST = '//androidx.recyclerview.widget.RecyclerView[@resource-id="org.thoughtcrime.securesms:id/list"]'
CONVERSATION_ITEM = f'{CONVERSATIONS_LIST}/android.view.ViewGroup'
CONVERSATION_ITEM_WITH_NAME = '//android.widget.TextView[@resource-id="org.thoughtcrime.securesms:id/conversation_list_item_name" and @text="{}"]'

# chat state
TEXT_BOX = '//android.widget.EditText[@content-desc="Message composition"]'
CALL_BUTTON = '//android.widget.Button[@content-desc="Signal call"]'
SEND_BUTTON = '//android.widget.ImageButton[@content-desc="Send message"]'
CHAT_TITLE = '//android.widget.TextView[@resource-id="org.thoughtcrime.securesms:id/title"]'
CHAT_TITLE_WITH_NAME = '//android.widget.TextView[@resource-id="org.thoughtcrime.securesms:id/title" and @text="{}"]'
