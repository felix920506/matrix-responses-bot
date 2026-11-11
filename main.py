import simplematrixbotlib as botlib
import nio
import os
import aiofiles
import aiofiles.os
import re
from config import PREFIX, RESPONSES_FOLDER, creds

# Matrix Config
config = botlib.Config()
config.ignore_unverified_devices = True

# creds = botlib.Creds(HOMESERVER, USERNAME, PASSWORD, session_stored_file="session.txt")
bot = botlib.Bot(creds, config)

PLACEHOLDER = re.compile(r'\{(\d+)\}')

def fill_placeholders(template: str, args: list[str]) -> str:
    """Replace {0}, {1}, ... with args. Other braces and placeholders
    without a matching argument are left as-is."""
    def replace(m: re.Match) -> str:
        i = int(m.group(1))
        return args[i] if i < len(args) else m.group(0)
    return PLACEHOLDER.sub(replace, template)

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
    resp_id = match.args()[0].lower()
    # Map lowercased filenames to their real names so lookups are case-insensitive
    # but files are still opened by their actual (case-sensitive) name.
    # sorted() makes this deterministic if two files differ only by case
    # (the all-lowercase name sorts last, so it wins).
    available_responses = {f.lower(): f for f in sorted(await aiofiles.os.listdir(RESPONSES_FOLDER))}

    # Alias support
    alias_name = available_responses.get(f'{resp_id}.alias')
    if alias_name:
        async with aiofiles.open(os.path.join(RESPONSES_FOLDER, alias_name)) as alias_file:
            resp_id = (await alias_file.read()).strip().lower()

    # handle actual responses
    response_name = available_responses.get(f'{resp_id}.md')
    if response_name:
        async with aiofiles.open(os.path.join(RESPONSES_FOLDER, response_name)) as response_file:
            response = await response_file.read()
        response = fill_placeholders(response, match.args()[1:])
        await bot.api.send_markdown_message(room.room_id, response)

    # Images
    image_name = available_responses.get(f'{resp_id}.jpg')
    if image_name:
        await bot.api.send_image_message(room.room_id, os.path.join(RESPONSES_FOLDER, image_name))

print('Starting bot...')
bot.run()