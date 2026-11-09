"""A model reply may put its opening fence right after a sentence. The block is still the single code block."""

import adapters
from graders.common import extract_code_block
from tests.test_adapters import spec

CODE = "def f():\n    return 1\n"


def test_fence_glued_to_a_sentence_is_accepted():
    text = "Building your function.```python\n" + CODE + "```"
    res = extract_code_block(text)
    assert res.reason == "ok" and res.code == CODE


def test_fence_glued_with_crlf_line_endings():
    text = "Here it is.```python\r\n" + CODE.replace("\n", "\r\n") + "```\r\n"
    assert extract_code_block(text).reason == "ok"


def test_normal_fence_still_works_and_two_blocks_still_fail():
    assert extract_code_block("text\n```python\n" + CODE + "```\n").reason == "ok"
    two = "a.```python\n" + CODE + "```\nand b.```python\n" + CODE + "```"
    assert extract_code_block(two).reason == "multiple_code_blocks"


def test_no_block_still_fails_cleanly():
    assert extract_code_block("just prose, no fence at all").reason == "no_code_block"
    assert extract_code_block("unterminated.```python\n" + CODE).reason == "no_code_block"


def test_strict_fence_text_is_not_rewritten():
    text = "```python\nx = '```python'\n" + CODE + "```\n"
    res = extract_code_block(text)
    assert res.reason == "ok" and "'```python'" in res.code


def test_muse_responses_parts_are_joined_with_a_newline():
    p = adapters.MetaMuseProvider(spec("meta_muse", base_url="https://x.invalid/v1", protocol="responses"))
    data = {"status": "completed", "usage": {"input_tokens": 1, "output_tokens": 2},
            "output": [{"type": "message", "content": [{"type": "output_text", "text": "Building it."}]},
                       {"type": "message", "content": [{"type": "output_text", "text": "```python\n" + CODE + "```"}]}]}
    assert extract_code_block(p.parse(data).text).reason == "ok"
