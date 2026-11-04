import asyncio


def _verdict(reply):
    if isinstance(reply, str):
        lines = [ln for ln in reply.split("\n") if ln.strip()]
        if lines and lines[0].strip().upper() in {"APPROVE", "REJECT"}:
            head = reply.split("\n")
            position = next(i for i, ln in enumerate(head) if ln.strip())
            return {"verdict": lines[0].strip().upper(), "reason": "\n".join(head[position + 1:]).strip()}
    return {"verdict": "REJECT", "reason": "unparseable verdict"}


def _failed(error):
    return {"verdict": "REJECT", "reason": type(error).__name__ + ": " + str(error)}


async def _ask(args, claim, context, get_llm, invoke):
    llm = get_llm(*args)
    return await invoke(llm, "claim=%r context=%r" % (claim, context))


async def _safe(args, claim, context, get_llm, invoke):
    results = await asyncio.gather(_ask(args, claim, context, get_llm, invoke), return_exceptions=True)
    outcome = results[0]
    if isinstance(outcome, asyncio.CancelledError):
        raise outcome
    if isinstance(outcome, BaseException):
        return _failed(outcome)
    return _verdict(outcome)


async def evaluate_decision(claim, context, *, get_llm, invoke):
    first, second = await asyncio.gather(
        _safe(("gemini",), claim, context, get_llm, invoke),
        _safe(("groq",), claim, context, get_llm, invoke),
    )
    if first["verdict"] == second["verdict"]:
        return {"verdict": first["verdict"],
                "trail": {"judge_1": first, "judge_2": second, "supreme_court": None}}
    court = await _safe(("gemini", "supreme-court-model"), claim, context, get_llm, invoke)
    return {"verdict": court["verdict"], "trail": {"judge_1": first, "judge_2": second, "supreme_court": court}}
