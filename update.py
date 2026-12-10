"""Adds new quiz questions from today's news to questions.json. Needs GEMINI_API_KEY."""
import datetime, hashlib, html, json, os, re, sys, time, urllib.request
import xml.etree.ElementTree as ET

FEEDS = {
    "kerala": "https://www.thehindu.com/news/national/kerala/feeder/default.rss",
    "india": "https://www.thehindu.com/news/national/feeder/default.rss",
    "world": "https://www.thehindu.com/news/international/feeder/default.rss",
}
MODEL = os.environ.get("GEMINI_MODEL") or "gemini-flash-latest"
PATH = "questions.json"


def get(url, data=None, headers=None):
    h = {"User-Agent": "Mozilla/5.0 ArivQuiz"}
    h.update(headers or {})
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=90) as r:
        return r.read()


def stories(url):
    out = []
    for item in ET.fromstring(get(url)).iter("item"):
        title = (item.findtext("title") or "").strip()
        desc = re.sub("<[^>]+>", " ", html.unescape(item.findtext("description") or "")).strip()
        if title:
            out.append("- %s. %s" % (title, desc[:300]))
    return out[:30]


def ask(cat, news, old):
    prompt = (
        "You write current-affairs quiz questions for Kerala PSC and other Indian exam students.\n"
        "Write up to 5 multiple-choice questions about the '%s' news below.\n"
        "Rules: use ONLY facts stated in the news text; pick exam-worthy items (appointments, awards, "
        "schemes, firsts, sports, science, summits); skip crime, accidents and party quarrels; "
        "each question must make sense months later, so name the month and year; 4 options, exactly one "
        "correct; do not repeat these existing questions: %s\n"
        'Reply with a JSON array: [{"q":"...","o":["a","b","c","d"],"a":0,"e":"one-line explanation"}]\n\n'
        "NEWS (%s):\n%s"
    ) % (cat, json.dumps(old), datetime.date.today().isoformat(), "\n".join(news))
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}],
                       "generationConfig": {"responseMimeType": "application/json"}}).encode()
    url = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % MODEL
    headers = {"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]}
    for attempt in range(3):
        try:
            res = json.loads(get(url, body, headers))
            return json.loads(res["candidates"][0]["content"]["parts"][0]["text"])
        except Exception as ex:
            print("attempt", attempt + 1, "failed:", ex)
            if attempt < 2:
                time.sleep(30)
    return []


def valid(x):
    return (isinstance(x, dict) and isinstance(x.get("q"), str) and isinstance(x.get("o"), list)
            and len(x["o"]) == 4 and len({str(o).strip().lower() for o in x["o"]}) == 4
            and type(x.get("a")) is int and 0 <= x["a"] < 4)


def main():
    data = json.load(open(PATH, encoding="utf-8"))
    have = {q["id"] for q in data["questions"]}
    today = datetime.date.today().isoformat()
    added = 0
    for cat, url in FEEDS.items():
        try:
            news = stories(url)
            old = [q["q"] for q in data["questions"] if q["cat"] == cat][-40:]
            for x in ask(cat, news, old) if news else []:
                if not valid(x):
                    continue
                qid = hashlib.sha1(x["q"].encode()).hexdigest()[:10]
                if qid not in have:
                    have.add(qid)
                    added += 1
                    data["questions"].append({"id": qid, "cat": cat, "q": x["q"], "o": [str(o) for o in x["o"]],
                                              "a": x["a"], "e": str(x.get("e", "")), "d": today})
        except Exception as ex:
            print(cat, "failed:", ex)
    if not added:
        sys.exit("No new questions were added.")
    data["questions"] = data["questions"][-900:]
    data["updated"] = today
    json.dump(data, open(PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("Added", added)


if __name__ == "__main__":
    main()
