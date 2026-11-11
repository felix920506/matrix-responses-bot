# Matrix Responses Bot

Matrix responses bot that loads responses from files.

## Basic functionality
The responses folder will contain responses. The responses are markdown (.md) files and jpeg (.jpg) images.
The file extension MUST be lower case on a case sensitive filesystem.

When a command is recieved from one of the channels the bot is in in the format of `{prefix} {message}`, the bot will see if `{message}.md` exists in the responses folder and send it as text in chat. It will then check if `{message}.jpg` exists and send it as an attachment in chat.

## Placeholders
You can have placeholders in the form of `{0}`, `{1}` etc. in the responses markdown files.
When a command is ran with more parameters, it will go like this: `{prefix} {message} {0} {1} {2}...`
The values of `{0}` etc. will be replaced with the command parameters

example:
`placeholder.md` contains the following:
```md
Do {0} then do {1} 
```
Command `{prefix} placeholder something that` will result in message: `Do something then do that`

## Alias support
Put a text file with one line of text in the responses folder with `.alias` extension

Example Alias:
let's say `test.alias` contains the following:
```txt
something
```
the result of `{prefix} test` will be the same as `{prefix} something`

You cannot chain multiple aliases

## Running in Docker
The container runs as UID 10001 and keeps its state in `/app/session` (login session) and `/app/store` (encryption keys). Both must persist between restarts, so always mount them as named volumes or bind mounts; without a mount, Docker uses an anonymous volume that is lost when the container is removed or recreated.

With the bind mounts in `compose.yaml`, create the host folders writable for that UID first:
```sh
mkdir -p session store
sudo chown 10001 session store
```
Alternatively, build the image locally to run the bot as your own user (prebuilt images always use UID 10001):
```sh
docker compose build --build-arg UID=$(id -u)
docker compose up -d
```

## Development
Response lookup lives in `responses.py` and is tested without a Matrix connection:
```sh
pip install -r requirements-dev.txt
ruff check .
pytest
```
