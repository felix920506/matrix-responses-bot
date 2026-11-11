"""Response lookup and placeholder filling, kept free of Matrix
dependencies so it can be tested on its own."""

import os
import re
from dataclasses import dataclass

import aiofiles
import aiofiles.os

PLACEHOLDER = re.compile(r'\{(\d+)\}')


@dataclass
class Response:
    markdown: str | None = None  # text to send, placeholders already filled
    image_path: str | None = None  # path of the .jpg to send


def fill_placeholders(template: str, args: list[str]) -> str:
    """Replace {0}, {1}, ... with args. Other braces and placeholders
    without a matching argument are left as-is."""
    def replace(m: re.Match) -> str:
        i = int(m.group(1))
        return args[i] if i < len(args) else m.group(0)
    return PLACEHOLDER.sub(replace, template)


async def find_response(folder: str, command: str, args: list[str]) -> Response:
    """Look up `command` in `folder` (case-insensitively, following one
    .alias) and return what to send."""
    resp_id = command.lower()
    # Map lowercased filenames to their real names so lookups are case-insensitive
    # but files are still opened by their actual (case-sensitive) name.
    # sorted() makes this deterministic if two files differ only by case
    # (the all-lowercase name sorts last, so it wins).
    available = {f.lower(): f for f in sorted(await aiofiles.os.listdir(folder))}

    # Alias support
    alias_name = available.get(f'{resp_id}.alias')
    if alias_name:
        async with aiofiles.open(os.path.join(folder, alias_name)) as alias_file:
            resp_id = (await alias_file.read()).strip().lower()

    response = Response()

    markdown_name = available.get(f'{resp_id}.md')
    if markdown_name:
        async with aiofiles.open(os.path.join(folder, markdown_name)) as response_file:
            response.markdown = fill_placeholders(await response_file.read(), args)

    image_name = available.get(f'{resp_id}.jpg')
    if image_name:
        response.image_path = os.path.join(folder, image_name)

    return response
