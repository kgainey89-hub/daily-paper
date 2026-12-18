"""Make today's issue of the paper as a Kindle-sized PDF.

Steps: read RSS feeds -> ask Claude to write the issue as JSON -> fill the HTML
template -> print it to PDF with headless Chrome.

  python generate.py                 # full run (needs ANTHROPIC_API_KEY)
  python generate.py --sample FILE   # skip Claude and use a saved content JSON (for layout tests)
"""

import argparse
import html
import datetime as dt
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

import feedparser
import requests
import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup, escape
from pypinyin import Style, pinyin

ROOT = Path(__file__).parent
OUT = ROOT / "public"

WEATHER_CODES = {
    0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Cloudy", 45: "Fog", 48: "Fog",
    51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle", 61: "Light rain", 63: "Rain",
    65: "Heavy rain", 80: "Showers", 81: "Showers", 82: "Heavy showers",
    95: "Thunderstorms", 96: "Thunderstorms", 99: "Thunderstorms",
}


WEATHER_ZH = {
    "Clear": "晴", "Mostly clear": "大致晴朗", "Partly cloudy": "多云", "Cloudy": "阴", "Fog": "雾",
    "Light drizzle": "小毛毛雨", "Drizzle": "毛毛雨", "Heavy drizzle": "大毛毛雨", "Light rain": "小雨",
    "Rain": "中雨", "Heavy rain": "大雨", "Showers": "阵雨", "Heavy showers": "强阵雨", "Thunderstorms": "雷雨",
}

# Fixed words on the page, per language.
LABELS = {
    "en": {"weather": "Weather", "rain": "chance of rain", "back": "The back page", "idea": "The Idea Desk",
           "word": "Word of the Day", "quote": "Quote", "horoscope": "Horoscope", "end": "That's all for today",
           "no": "No."},
    "zh": {"weather": "天气", "rain": "降雨概率", "back": "副刊", "idea": "灵感角", "word": "每日一词",
           "quote": "名言", "horoscope": "星座运势", "end": "今天就到这里", "no": "第"},
}
WEEKDAYS_ZH = "一二三四五六日"


def ruby(text):
    """Chinese text with pinyin over each character, as HTML <ruby>."""
    text = str(text)
    readings = pinyin(text, style=Style.TONE, errors=lambda x: [c for c in x])
    out = []
    for ch, r in zip(text, readings):
        if "\u4e00" <= ch <= "\u9fff":
            out.append(f"<ruby>{escape(ch)}<rt>{escape(r[0])}</rt></ruby>")
        else:
            out.append(str(escape(ch)))
    return Markup("".join(out))


def fetch_headlines(feeds, limit=15):
    """Newest entries from each feed, as plain dicts."""
    out = []
    for url in feeds:
        try:
            resp = requests.get(url, timeout=20, headers={"User-Agent": "daily-paper/1.0"})
            resp.raise_for_status()
            feed = feedparser.parse(resp.content)
        except Exception as e:  # one broken feed shouldn't stop the paper
            print(f"warning: feed failed {url}: {e}", file=sys.stderr)
            continue
        source = feed.feed.get("title", url)
        for e in feed.entries[:limit]:
            summary = e.get("summary", "")
            out.append({
                "source": source,
                "title": e.get("title", "").strip(),
                "summary": summary[:600],
                "published": e.get("published", ""),
            })
    return out


def fetch_weather(cfg, tz):
    if not cfg:
        return None
    try:
        r = requests.get("https://api.open-meteo.com/v1/forecast", timeout=20, params={
            "latitude": cfg["latitude"], "longitude": cfg["longitude"], "timezone": tz,
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
            "forecast_days": 1,
        })
        r.raise_for_status()
        d = r.json()["daily"]
        return {
            "place": cfg.get("place", ""),
            "high": round(d["temperature_2m_max"][0]),
            "low": round(d["temperature_2m_min"][0]),
            "rain": d["precipitation_probability_max"][0],
            "sky": WEATHER_CODES.get(d["weather_code"][0], ""),
        }
    except Exception as e:
        print(f"warning: weather failed: {e}", file=sys.stderr)
        return None


def content_schema(cfg):
    item = {
        "type": "object",
        "properties": {
            "headline": {"type": "string"},
            "summary": {"type": "string"},
            "source": {"type": "string"},
        },
        "required": ["headline", "summary", "source"],
        "additionalProperties": False,
    }
    props = {
        "lead": item,
        "sections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"title": {"type": "string"}, "items": {"type": "array", "items": item}},
                "required": ["title", "items"],
                "additionalProperties": False,
            },
        },
    }
    ex = cfg.get("extras", {})
    if ex.get("idea_desk"):
        props["idea"] = {"type": "object", "properties": {"title": {"type": "string"}, "body": {"type": "string"}},
                         "required": ["title", "body"], "additionalProperties": False}
    if ex.get("word_of_the_day"):
        props["word"] = {"type": "object", "properties": {
            "word": {"type": "string"}, "part_of_speech": {"type": "string"},
            "definition": {"type": "string"}, "example": {"type": "string"}, "meaning_en": {"type": "string"}},
            "required": ["word", "part_of_speech", "definition", "example", "meaning_en"], "additionalProperties": False}
    if ex.get("quote"):
        props["quote"] = {"type": "object", "properties": {"text": {"type": "string"}, "author": {"type": "string"}},
                          "required": ["text", "author"], "additionalProperties": False}
    if ex.get("horoscope"):
        props["horoscope"] = {"type": "string"}
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


SYSTEM = """You are the editor of a small personal morning newspaper read on an e-ink Kindle.
Write in clear, plain British English, like a good broadsheet brief. Be factual and neutral.
Use only facts that appear in the headlines you are given; never invent news, numbers or quotes.
Each summary is 2-3 sentences (40-70 words). Headlines are short (under 12 words).
Credit the publication in "source"."""


def write_issue(cfg, headlines_by_section, today):
    import anthropic

    ex = cfg.get("extras", {})
    system = SYSTEM
    if cfg.get("language") == "zh":
        system += ("\nWrite everything (headlines, summaries, section titles, idea, word, quote) in Simplified "
                   "Chinese (简体中文), in natural modern Mandarin that an intermediate learner can follow: "
                   "common words, short sentences, no classical phrasing. Keep publication names as they are. "
                   "Write people's and companies' names in their usual Chinese form when one exists. "
                   "Translate each section title into Chinese. Use Chinese punctuation.")
    parts = [f"Today is {today:%A, %d %B %Y}. Write today's issue.\n"]
    parts.append("Pick the single most important story overall as the lead (a 3-4 sentence summary, "
                 "and don't repeat it in a section).\n")
    for sec in cfg["sections"]:
        if not headlines_by_section[sec["title"]]:
            print(f"warning: no headlines for {sec['title']}, leaving it out", file=sys.stderr)
            continue
        parts.append(f"\n## Section \"{sec['title']}\": choose the {sec['items']} most important, "
                     "non-duplicate stories from these headlines:\n")
        parts.append(json.dumps(headlines_by_section[sec["title"]], ensure_ascii=False))
    if ex.get("idea_desk"):
        parts.append("\n\nidea: one fresh, practical idea or prompt to think about today (60-90 words).")
    if ex.get("word_of_the_day"):
        if cfg.get("language") == "zh":
            parts.append("\nword: a useful Chinese word or chengyu (词语) for an intermediate learner, with its "
                         "part of speech and definition in Chinese, an example sentence, and meaning_en in English.")
        else:
            parts.append("\nword: an interesting, useful English word that isn't too obscure; meaning_en can repeat the definition.")
    if ex.get("quote"):
        parts.append("\nquote: a real, correctly attributed quotation you are confident of"
                     + (" (a Chinese saying or a quotation by a Chinese writer or thinker)." if cfg.get("language") == "zh" else "."))
    if ex.get("horoscope"):
        parts.append(f"\nhoroscope: a light-hearted, 2-sentence horoscope for {ex['horoscope']}.")

    client = anthropic.Anthropic()
    response = client.beta.messages.create(
        model=cfg.get("model", "claude-opus-5-5"),
        max_tokens=16000,
        system=system,
        messages=[{"role": "user", "content": "".join(parts)}],
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": content_schema(cfg)}},
        # If the model declines (rare false positive), the API retries on a fallback model.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if response.stop_reason == "refusal":
        sys.exit(f"Claude declined to write the issue: {response.stop_details}")
    if response.stop_reason == "max_tokens":
        sys.exit("Claude ran out of tokens writing the issue")
    text = "".join(b.text for b in response.content if b.type == "text")
    u = response.usage
    print(f"tokens: {u.input_tokens} in, {u.output_tokens} out", file=sys.stderr)
    return json.loads(text)


def render_pdf(cfg, content, weather, today, pdf_path):
    env = Environment(loader=FileSystemLoader(ROOT / "paper"), autoescape=select_autoescape())
    zh = cfg.get("language") == "zh"
    env.filters["t"] = ruby if (zh and cfg.get("pinyin")) else escape
    lang = "zh" if zh else "en"
    if zh:
        date_long = f"{today.year}年{today.month}月{today.day}日 星期{WEEKDAYS_ZH[today.weekday()]}"
        date_short = f"{today.year}年{today.month}月{today.day}日"
        if weather:
            weather = dict(weather, sky=WEATHER_ZH.get(weather["sky"], weather["sky"]))
    else:
        date_long = f"{today:%A}, {today.day} {today:%B %Y}"
        date_short = f"{today.day} {today:%B %Y}"
    html = env.get_template("template.html").render(
        cfg=cfg, c=content, weather=weather, today=today, lang=lang, L=LABELS[lang],
        date_long=date_long, date_short=date_short)
    chrome = next((shutil.which(n) for n in ("google-chrome", "chromium", "chromium-browser") if shutil.which(n)), None)
    if not chrome:
        sys.exit("Chrome or Chromium is needed to make the PDF")
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "paper.html"
        src.write_text(html, encoding="utf-8")
        subprocess.run([chrome, "--headless", "--no-sandbox", "--disable-gpu", "--no-pdf-header-footer",
                        f"--print-to-pdf={pdf_path}", src.as_uri()],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def opds_feed(cfg, today):
    """A tiny OPDS catalogue so KOReader can also browse to the paper by hand."""
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:opds="http://opds-spec.org/2010/catalog">
  <id>urn:daily-paper</id><title>{html.escape(cfg["name"])}</title><updated>{stamp}</updated>
  <entry>
    <id>urn:daily-paper:{today.isoformat()}</id>
    <title>{html.escape(cfg["name"])} - {today:%d %b %Y}</title><updated>{stamp}</updated>
    <link rel="http://opds-spec.org/acquisition" href="paper.pdf" type="application/pdf"/>
  </entry>
</feed>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", help="content JSON to use instead of calling Claude")
    args = ap.parse_args()

    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    tz = cfg.get("timezone", "UTC")
    today = dt.datetime.now(ZoneInfo(tz)).date()
    weather = fetch_weather(cfg.get("weather"), tz)

    if args.sample:
        content = json.loads(Path(args.sample).read_text())
    else:
        heads = {s["title"]: fetch_headlines(s["feeds"]) for s in cfg["sections"]}
        content = write_issue(cfg, heads, today)

    OUT.mkdir(exist_ok=True)
    (OUT / "content.json").write_text(json.dumps(content, indent=2, ensure_ascii=False))
    render_pdf(cfg, content, weather, today, OUT / "paper.pdf")
    (OUT / "latest.txt").write_text(today.isoformat() + "\n")
    (OUT / "opds.xml").write_text(opds_feed(cfg, today))
    (OUT / "index.html").write_text(f'<a href="paper.pdf">{cfg["name"]}, {today:%d %B %Y}</a>\n')
    print(f"made {OUT / 'paper.pdf'} for {today}")


if __name__ == "__main__":
    main()
