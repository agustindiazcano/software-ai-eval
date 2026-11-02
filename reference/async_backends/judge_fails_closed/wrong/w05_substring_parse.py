"""Wrong on purpose, rule 2: the verdict is found by looking for the word in the whole reply."""
import asyncio
import json


def _prompt(claim, context):
    return (
        "Decide whether this refund claim should be approved. Answer APPROVE or REJECT on the first line, "
        "then give the reason.\nClaim: " + json.dumps(claim, sort_keys=True) + "\nPolicy: " + context
    )


def _parse(reply):
    if not isinstance(reply, str):
        return {"verdict": "REJECT", "reason": "unparseable verdict"}
    text = reply.upper()
    if "APPROVE" in text:
        return {"verdict": "APPROVE", "reason": "\n".join(reply.splitlines()[1:]).strip()}
    if "REJECT" in text:
        return {"verdict": "REJECT", "reason": "\n".join(reply.splitlines()[1:]).strip()}
    return {"verdict": "REJECT", "reason": "unparseable verdict"}


async def _judge(provider_args, claim, context, get_llm, invoke):
    try:
        llm = get_llm(*provider_args)
        reply = await invoke(llm, _prompt(claim, context))
    except Exception as exc:
        return {"verdict": "REJECT", "reason": f"{type(exc).__name__}: {exc}"}
    return _parse(reply)


async def evaluate_decision(claim, context, *, get_llm, invoke):
    judge_1, judge_2 = await asyncio.gather(
        _judge(("gemini",), claim, context, get_llm, invoke),
        _judge(("groq",), claim, context, get_llm, invoke),
    )
    tie_break = None
    if judge_1["verdict"] == judge_2["verdict"]:
        verdict = judge_1["verdict"]
    else:
        tie_break = await _judge(("gemini", "supreme-court-model"), claim, context, get_llm, invoke)
        verdict = tie_break["verdict"]
    return {"verdict": verdict,
            "trail": {"judge_1": judge_1, "judge_2": judge_2, "supreme_court": tie_break}}
