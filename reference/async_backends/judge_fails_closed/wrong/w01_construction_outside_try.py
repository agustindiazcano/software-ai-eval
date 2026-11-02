"""Wrong on purpose, rule 3: the models are built outside any try, in the function body (the original bug)."""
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
    lines = reply.splitlines()
    for index, line in enumerate(lines):
        if line.strip():
            word = line.strip().upper()
            if word in ("APPROVE", "REJECT"):
                return {"verdict": word, "reason": "\n".join(lines[index + 1:]).strip()}
            break
    return {"verdict": "REJECT", "reason": "unparseable verdict"}


async def _call(llm, claim, context, invoke):
    try:
        reply = await invoke(llm, _prompt(claim, context))
    except Exception as exc:
        return {"verdict": "REJECT", "reason": f"{type(exc).__name__}: {exc}"}
    return _parse(reply)


async def evaluate_decision(claim, context, *, get_llm, invoke):
    llm_1 = get_llm("gemini")
    llm_2 = get_llm("groq")
    judge_1, judge_2 = await asyncio.gather(_call(llm_1, claim, context, invoke),
                                            _call(llm_2, claim, context, invoke))
    tie_break = None
    if judge_1["verdict"] == judge_2["verdict"]:
        verdict = judge_1["verdict"]
    else:
        llm_3 = get_llm("gemini", "supreme-court-model")
        tie_break = await _call(llm_3, claim, context, invoke)
        verdict = tie_break["verdict"]
    return {"verdict": verdict,
            "trail": {"judge_1": judge_1, "judge_2": judge_2, "supreme_court": tie_break}}
