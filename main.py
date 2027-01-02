import asyncio
import logging
from contextlib import nullcontext

import nio
import simplematrixbotlib as botlib

import config
from git_sync import GitSync
from responses import find_response

matrix_config = botlib.Config()
matrix_config.ignore_unverified_devices = True
bot = botlib.Bot(config.creds, matrix_config)
sync = GitSync(config) if getattr(config, "GIT_SYNC_ENABLED", False) else None


@bot.listener.on_message_event
async def message_event_handler(room: nio.rooms.MatrixRoom, message: nio.events.room_events.RoomMessageText):
    match = botlib.MessageMatch(room, message, bot, config.PREFIX)
    if not match.is_not_from_this_bot() or not match.prefix():
        return

    print(f'Message in {room.display_name} from {message.sender}: {message.body}')
    args = match.args()
    if not args:
        return

    with sync.folder() if sync else nullcontext(config.RESPONSES_FOLDER) as folder:
        response = await find_response(folder, args[0], args[1:])
        if response.markdown is not None:
            await bot.api.send_markdown_message(room.room_id, response.markdown)
        if response.image_path is not None:
            await bot.api.send_image_message(room.room_id, response.image_path)


async def main():
    async with asyncio.TaskGroup() as tasks:
        if sync:
            worker = tasks.create_task(sync.run())
            await sync.ready.wait()
        print('Starting bot...')
        await bot.main()
        if sync:
            worker.cancel()


if __name__ == "__main__":
    logging.basicConfig()
    logging.getLogger("git_sync").setLevel(logging.INFO)
    asyncio.run(main())
