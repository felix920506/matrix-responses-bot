import simplematrixbotlib as botlib
import nio
from config import PREFIX, RESPONSES_FOLDER, creds
from responses import find_response

# Matrix Config
config = botlib.Config()
config.ignore_unverified_devices = True

# creds = botlib.Creds(HOMESERVER, USERNAME, PASSWORD, session_stored_file="session.txt")
bot = botlib.Bot(creds, config)

@bot.listener.on_message_event
async def message_event_handler(room: nio.rooms.MatrixRoom, message: nio.events.room_events.RoomMessageText):
    match = botlib.MessageMatch(room, message, bot, PREFIX)

    # ignore own messages
    if not match.is_not_from_this_bot():
        return

    # check for prefix
    if not match.prefix():
        return

    print(f'Message in {room.display_name} from {message.sender}: {message.body}')

    # check for messing with prefix without specifying message
    if not len(match.args()):
        return
    
    # Function logic
    response = await find_response(RESPONSES_FOLDER, match.args()[0], match.args()[1:])

    if response.markdown is not None:
        await bot.api.send_markdown_message(room.room_id, response.markdown)

    if response.image_path is not None:
        await bot.api.send_image_message(room.room_id, response.image_path)

print('Starting bot...')
bot.run()