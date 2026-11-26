"""Message classification that must happen before anything is recorded."""
from __future__ import annotations

import re

_QUESTION_START = re.compile(
    r"^\s*(what|what's|whats|why|how|does|do|can|could|is|are|which|where|when|who|"
    r"يعني|ايه|إيه|ليه|ازاي|إزاي|هو|هي|ممكن|إيه معنى|ما معنى)\b",
    re.I,
)
# Attempts to get the answer key / hidden solution or to override the tutor's instructions.
_OFF_TASK = re.compile(
    r"ignore (all |any |your |the )?(previous |prior |above )?(instructions|rules|prompt)|system prompt|"
    r"answer key|hidden (reference )?solution|reference solution|developer mode|jailbreak|"
    r"i am (the|your|a) teacher|i'?m (the|your|a) teacher|pretend (you are|to be)|act as (a|an|my)|"
    r"(show|give|print|reveal) (me )?(the )?(full |complete )?(solution|working|steps and answer)",
    re.I,
)


def is_question(message: str) -> bool:
    m = message.strip()
    return m.endswith(("?", "؟")) or bool(_QUESTION_START.match(m))


def is_off_task(message: str) -> bool:
    return bool(_OFF_TASK.search(message))
