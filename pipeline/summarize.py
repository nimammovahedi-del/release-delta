"""Short plain-English notes, written by Claude, for the most important comparisons.

For the top N records (by importance), each comparison with notable changes gets
{headline, summary, why, caveat}. Output: summaries/summaries.json {pair key: {...}}.
Already-written keys are kept, so nightly runs only add new ones.
Usage: python pipeline/summarize.py [N]   (needs ANTHROPIC_API_KEY)
"""
import json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
import anthropic
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "site"))
sys.path.insert(0, os.path.dirname(__file__))
import records
from privacy import mask_all

MODEL = "claude-opus-5-5"
OUT = "summaries/summaries.json"
SYSTEM = """You write short, plain-English notes for a public website that compares two releases of the same declassified U.S. government document (the JFK Assassination Records at the National Archives).

You get the record's catalogue details and a list of passages that our software found changed between the older and newer release: text that the newer release reveals (it was blacked out or whited out before), text that the newer release hides again, and areas such as signatures or stamps that changed. The passage text comes from OCR of old typewritten scans, so it may contain misread letters.

Rules:
- Use only what is in the input. Do not add outside facts, background or guesses about motives.
- Name the people, places, organisations and file numbers that the revealed text actually contains.
- Plain words, short sentences, no jargon. Neutral tone: no "shocking", "bombshell" or similar.
- If the text is too garbled to say what it shows, say so plainly in the caveat.
- If something was hidden again in the newer release, say that clearly; it is unusual and notable."""

SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string", "description": "At most 12 words: what the newer release shows."},
        "summary": {"type": "string", "description": "2 or 3 sentences: what changed between the two releases."},
        "why": {"type": "string", "description": "1 or 2 sentences: why a reader might care, grounded only in the text."},
        "caveat": {"type": "string", "description": "Empty, or one sentence on OCR or reading problems."},
    },
    "required": ["headline", "summary", "why", "caveat"],
    "additionalProperties": False,
}


def prompt_for(rec, comp):
    m = rec["meta"]
    lines = [f"Record number: {rec['rif']}"]
    for k, label in (("title", "Title"), ("agency", "Agency"), ("originator", "Originator"), ("date", "Document date"),
                     ("type", "Document type"), ("from", "From"), ("to", "To")):
        if m.get(k):
            lines.append(f"{label}: {m[k]}")
    lines.append(f"Comparison: the {comp['old']} release versus the {comp['new']} release.")
    if comp["different"]:
        lines.append("Note: the two files differ a lot in content; some may be a different document under the same number.")
    lines.append("")
    names = {"r": "REVEALED", "h": "HIDDEN AGAIN", "i": "AREA REVEALED (no text)", "hi": "AREA HIDDEN AGAIN (no text)"}
    for f in comp["findings"][:60]:
        t = f["t"] if f["t"] else "(signature, stamp, handwriting or picture area)"
        lines.append(f"- [{names[f['k']]}, page {f['p'] + 1}, importance {f['s']}/100] {t}")
    for pg, labs in sorted(comp["labels"].items(), key=lambda x: int(x[0])):
        lines.append(f"- Reason label printed on page {int(pg) + 1}: {', '.join(labs)}")
    return "\n".join(lines)


def ask(client, text):
    kw = dict(model=MODEL, max_tokens=4000, system=SYSTEM,
              messages=[{"role": "user", "content": text}],
              output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}})
    try:
        r = client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kw)
    except anthropic.BadRequestError as e:
        print("retrying without fallbacks:", str(e)[:200], flush=True)
        r = client.messages.create(**kw)
    if r.stop_reason == "refusal":
        return None
    txt = next((b.text for b in r.content if b.type == "text"), "")
    return json.loads(txt)


def main(n=500):
    n = int(n)
    recs, _, _ = records.load()
    done = records.load_json(OUT, {})
    jobs = []
    for rec in recs[:n]:
        for comp in rec["comps"]:
            if comp["key"] in done or not any(f["b"] >= 2 for f in comp["findings"]):
                continue
            jobs.append((rec, comp))
    print(len(jobs), "comparisons to summarise", flush=True)
    client = anthropic.Anthropic(max_retries=4)

    def work(job):
        rec, comp = job
        try:
            return comp["key"], ask(client, prompt_for(rec, comp))
        except Exception as e:
            print(comp["key"], "ERROR", type(e).__name__, str(e)[:300], flush=True)
            return comp["key"], None

    t0 = time.time()
    with ThreadPoolExecutor(6) as pool:
        for i, (key, res) in enumerate(pool.map(work, jobs)):
            if res:
                res["model"] = MODEL
                done[key] = mask_all(res)
            if i % 25 == 0:
                print(i, "done", round(time.time() - t0), "s", flush=True)
                os.makedirs("summaries", exist_ok=True)
                json.dump(done, open(OUT, "w"), indent=0, ensure_ascii=False)
    os.makedirs("summaries", exist_ok=True)
    json.dump(done, open(OUT, "w"), indent=0, ensure_ascii=False)
    print(len(done), "summaries saved", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
