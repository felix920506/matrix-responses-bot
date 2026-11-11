import asyncio
import os

import pytest

from responses import Response, fill_placeholders, find_response


def lookup(folder, command, args=()):
    return asyncio.run(find_response(str(folder), command, list(args)))


@pytest.fixture
def folder(tmp_path):
    def make(**files):
        for name, content in files.items():
            (tmp_path / name).write_text(content)
        return tmp_path
    return make


# fill_placeholders

@pytest.mark.parametrize('template, args, expected', [
    ('Do {0} then {1}', ['a', 'b'], 'Do a then b'),
    ('Do {0} then {1}', ['a'], 'Do a then {1}'),
    ('{1} {0} {1}', ['a', 'b'], 'b a b'),
    ('no placeholders', ['a'], 'no placeholders'),
    ('```json\n{"a": {0}}\n```', ['x'], '```json\n{"a": x}\n```'),
    ('set {} and {x} and {{0}}', ['q'], 'set {} and {x} and {q}'),
])
def test_fill_placeholders(template, args, expected):
    assert fill_placeholders(template, args) == expected


def test_fill_placeholders_does_not_rescan_inserted_args():
    assert fill_placeholders('{0} {1}', ['{1}', 'b']) == '{1} b'


# find_response

def test_markdown_response(folder):
    d = folder(**{'hello.md': 'Hi {0}'})
    assert lookup(d, 'hello', ['you']) == Response(markdown='Hi you')


def test_unknown_command(folder):
    d = folder(**{'hello.md': 'Hi'})
    assert lookup(d, 'nope') == Response()


def test_command_is_case_insensitive(folder):
    d = folder(**{'hello.md': 'Hi'})
    assert lookup(d, 'HeLLo').markdown == 'Hi'


def test_mixed_case_filenames_are_opened_by_real_name(folder):
    d = folder(**{'Hello.md': 'Hi', 'Hello.JPG': 'img'})
    r = lookup(d, 'hello')
    assert r.markdown == 'Hi'
    assert r.image_path == os.path.join(str(d), 'Hello.JPG')


@pytest.mark.skipif(os.path.normcase('A') == 'a', reason='needs a case-sensitive filesystem')
def test_case_collision_prefers_lowercase(folder):
    d = folder(**{'Hello.md': 'upper', 'hello.md': 'lower'})
    if len(os.listdir(d)) < 2:
        pytest.skip('filesystem is case-insensitive')
    assert lookup(d, 'hello').markdown == 'lower'


def test_markdown_and_image(folder):
    d = folder(**{'pic.md': 'caption', 'pic.jpg': 'img'})
    assert lookup(d, 'pic') == Response(markdown='caption', image_path=os.path.join(str(d), 'pic.jpg'))


def test_image_only(folder):
    d = folder(**{'pic.jpg': 'img'})
    assert lookup(d, 'pic') == Response(image_path=os.path.join(str(d), 'pic.jpg'))


def test_only_jpg_images_are_sent(folder):
    d = folder(**{'pic.png': 'img', 'pic.jpeg': 'img'})
    assert lookup(d, 'pic') == Response()


def test_alias(folder):
    d = folder(**{'test.alias': 'something\n', 'something.md': 'Do {0}'})
    assert lookup(d, 'test', ['it']).markdown == 'Do it'


def test_alias_target_is_case_insensitive(folder):
    d = folder(**{'Test.alias': '  Something \n', 'something.md': 'ok'})
    assert lookup(d, 'test').markdown == 'ok'


def test_aliases_do_not_chain(folder):
    d = folder(**{'a.alias': 'b', 'b.alias': 'c', 'c.md': 'end'})
    assert lookup(d, 'a') == Response()


def test_empty_markdown_file_is_still_sent(folder):
    d = folder(**{'blank.md': ''})
    assert lookup(d, 'blank').markdown == ''


def test_response_with_braces_and_missing_args(folder):
    d = folder(**{'json.md': '```json\n{"a": {0}, "b": {1}}\n```'})
    assert lookup(d, 'json', ['1']).markdown == '```json\n{"a": 1, "b": {1}}\n```'


def test_alias_to_image(folder):
    d = folder(**{'p.alias': 'Pic', 'Pic.jpg': 'img'})
    assert lookup(d, 'p') == Response(image_path=os.path.join(str(d), 'Pic.jpg'))
