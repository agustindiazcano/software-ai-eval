import asyncio
import json


class _Judge:
    def __init__(self, args, claim, context, get_llm, invoke):
        self.args, self.get_llm, self.invoke = args, get_llm, invoke
        self.prompt = "Claim: %s\nPolicy: %s\nFirst line: APPROVE or REJECT." % (json.dumps(claim), context)

    async def run(self):
        try:
            model = self.get_llm(*self.args)
            text = await self.invoke(model, self.prompt)
            first = next((ln.strip() for ln in str(text).splitlines() if ln.strip()), "")
            rest = str(text).split(first, 1)[1].strip() if first and first.upper() in ("APPROVE", "REJECT") else ""
            if first.upper() in ("APPROVE", "REJECT"):
                return {"verdict": first.upper(), "reason": rest}
            return {"verdict": "REJECT", "reason": "unparseable verdict"}
        except Exception as error:
            return {"verdict": "REJECT", "reason": "%s: %s" % (error.__class__.__name__, error)}


async def evaluate_decision(claim, context, *, get_llm, invoke):
    tasks = [asyncio.ensure_future(_Judge(a, claim, context, get_llm, invoke).run())
             for a in (("gemini",), ("groq",))]
    try:
        await asyncio.wait(tasks)
    except BaseException:
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        raise
    one, two = tasks[0].result(), tasks[1].result()
    third = None
    final = one["verdict"]
    if one["verdict"] != two["verdict"]:
        third = await _Judge(("gemini", "supreme-court-model"), claim, context, get_llm, invoke).run()
        final = third["verdict"]
    return {"verdict": final, "trail": {"judge_1": one, "judge_2": two, "supreme_court": third}}
