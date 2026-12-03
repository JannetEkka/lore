"""Ask Lore real questions through the app's own /api/ask, with a real model, and check every answer.

  python realrun.py <label> <backend: gemini|nvidia> <questions.json> <out.md>

gemini: Lore's own Gemini client, key from GEMINI_API_KEY.
nvidia: the same agent loop, with agent._call/_order swapped for a shim that sends the identical
        Gemini-format request to an NVIDIA-hosted model (OpenAI-compatible) and converts the reply back.
"""
import itertools
import json
import os
import re
import sys
import time

import requests

label, backend, qfile, out = sys.argv[1:5]
NV_MODEL = os.environ.get("NV_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b")

from fastapi.testclient import TestClient  # noqa: E402

from lore import agent, app as lore_app, coverage  # noqa: E402

try:
    from lore import claims  # after the change
except ImportError:
    claims = None

ids = itertools.count()


def _schema(s):
    s = dict(s)
    if "type" in s:
        s["type"] = s["type"].lower()
    if "properties" in s:
        s["properties"] = {k: _schema(v) for k, v in s["properties"].items()}
    if "items" in s:
        s["items"] = _schema(s["items"])
    return s


def nv_call(model, key, body):
    msgs = [{"role": "system", "content": body["systemInstruction"]["parts"][0]["text"]}]
    for c in body["contents"]:
        if c.get("role") == "model":
            text = "".join(p.get("text", "") for p in c["parts"] if "text" in p)
            calls = [{"id": p["functionCall"]["id"], "type": "function",
                      "function": {"name": p["functionCall"]["name"], "arguments": json.dumps(p["functionCall"].get("args") or {})}}
                     for p in c["parts"] if "functionCall" in p]
            m = {"role": "assistant", "content": text or None}
            if calls:
                m["tool_calls"] = calls
            msgs.append(m)
        else:
            for p in c["parts"]:
                if "functionResponse" in p:
                    fr = p["functionResponse"]
                    msgs.append({"role": "tool", "tool_call_id": fr.get("id", fr["name"]), "content": json.dumps(fr["response"], default=str)[:24000]})
                elif "text" in p:
                    msgs.append({"role": "user", "content": p["text"]})
    req = {"model": NV_MODEL, "messages": msgs, "temperature": 0.2, "max_tokens": 12000}
    decl = (body.get("tools") or [{}])[0].get("functionDeclarations")
    mode = (body.get("toolConfig") or {}).get("functionCallingConfig", {}).get("mode")
    if decl and mode != "NONE":
        req["tools"] = [{"type": "function", "function": {"name": d["name"], "description": d["description"], "parameters": _schema(d["parameters"])}} for d in decl]
    for attempt in range(4):
        try:
            r = requests.post("https://integrate.api.nvidia.com/v1/chat/completions", json=req,
                              headers={"Authorization": "Bearer dummy"}, timeout=180)
        except requests.RequestException as e:
            err = str(e)
            time.sleep(5)
            continue
        if r.status_code == 200:
            break
        err = f"{r.status_code}: {r.text[:160]}"
        time.sleep(5 * (attempt + 1))
    else:
        return None, err
    msg = r.json()["choices"][0]["message"]
    parts = []
    if msg.get("content"):
        parts.append({"text": re.sub(r"<think>.*?</think>", "", msg["content"], flags=re.S)})
    for tc in msg.get("tool_calls") or []:
        try:
            args = json.loads(tc["function"]["arguments"] or "{}")
        except ValueError:
            args = {}
        parts.append({"functionCall": {"name": tc["function"]["name"], "args": args, "id": tc.get("id") or f"c{next(ids)}"}})
    return {"candidates": [{"content": {"role": "model", "parts": parts}}]}, None


if backend == "nvidia":
    agent._call = nv_call
    agent._order = lambda model, key: [NV_MODEL]
    os.environ["GEMINI_API_KEY"] = "unused-by-shim"

# The same checks for before and after, so the two runs are judged alike.
if claims:
    over, promise = claims.overclaims, claims.commitments
else:
    sys.path.insert(0, os.path.dirname(__file__))
    from checks import overclaims as over, commitments as promise  # copy of the new checks, for judging the old run

with TestClient(lore_app.app) as client:
    projects = {p["target"]: p for p in client.get("/api/projects").json()}
    lines = [f"# {label}", "", f"Model: {'Gemini via Lore' if backend == 'gemini' else NV_MODEL + ' (NVIDIA; stand-in for Gemini)'}", ""]
    for q in json.load(open(qfile)):
        p = projects[q["project"]]
        t0 = time.time()
        r = client.post("/api/ask", json={"project": p["name"], "question": q["question"]})
        events = [json.loads(c[6:]) for c in r.text.split("\n\n") if c.startswith("data: ")]
        answer = next((e for e in events if e["type"] == "answer"), None)
        calls = [f"{e['tool']}({json.dumps(e['args'])})" for e in events if e["type"] == "call"]
        lines += [f"## {q['project']}: {q['question']}", "",
                  f"Load: {'**partial**: ' + p['coverage']['summary'] if p['coverage']['partial'] else 'complete'}. Tools: {', '.join(calls) or 'none'}. {time.time() - t0:.0f} s.", ""]
        if not answer:
            lines += ["**No answer:** " + "; ".join(e.get("message", e.get("reason", "")) for e in events if e["type"] in ("error", "fallback")), ""]
            continue
        text = answer["text"]
        o, c = over(text), promise(text)
        cites = re.findall(r"\[[\w.-]+/[\w.-]+#\d+\]", text)
        bare = set(re.findall(r"(?<![\w/\[])#\d+", text)) | set(re.findall(r"\]\(https://github.com/[^)]+/(?:pull|issues)/\d+\)", text))
        falls = [f"{e['from']} ({e['reason'][:60]})" for e in events if e["type"] == "fallback"]
        lines += [f"Answered by: {answer.get('model')}" + (f"; switched from {', '.join(falls)}" if falls else ""), ""]
        lines += ["> " + text.replace("\n", "\n> "), ""]
        lines += [f"- Overclaims in the final text: {len(o)}" + "".join(f"\n  - \"{s}\"" for s in o),
                  f"- Commitments in the final text: {len(c)}" + "".join(f"\n  - \"{s}\"" for s in c),
                  f"- Citations in Lore's linked form [owner/repo#n]: {len(set(cites))} distinct; other PR/issue references (#n or links): {len(bare)}",
                  f"- Partial-data banner shown: {'yes' if p['coverage']['partial'] else 'no (complete load)'}"]
        if "rewritten" in answer:
            lines.append(f"- Lore asked the model for a rewrite: {'yes' if answer['rewritten'] else 'no'}"
                         + ("".join(f"\n  - first draft had: \"{s}\"" for s in answer.get("first_draft_flags", []))))
            lines.append(f"- Shown to the user as 'Read with care': {len(answer.get('caveats') or [])}; as 'Before you post': {len(answer.get('commitments') or [])}")
        else:
            lines.append(f"- Shown to the user as 'Read with care': {len(answer.get('caveats') or [])}")
        lines.append("")
        print(q["question"][:60], "| over", len(o), "| promise", len(c), "| cites", len(cites), flush=True)
    open(out, "w").write("\n".join(lines))
