"""Run by GitHub Actions every 30 minutes: fetch the Tehran open-market USD rate
and write rate.json + history.json for the phone app."""
import json
import os
import re
import html as htmllib
import urllib.request
from datetime import datetime, timezone

URLS = ["https://www.alanchand.com/en/currencies-price/usd",
        "https://alanchand.com/en/currencies-price/usd"]
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
MIN_RATE = 100_000


def num(s):
    return float(s.replace(",", ""))


def parse(page):
    text = re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", page)))
    out = {"sell": None, "buy": None, "change": None, "change_pct": None}
    for src in (page, text):
        m = (re.search(r"US Dollar is\s*([\d,]+)\s*IRR", src, re.I)
             or re.search(r"US Dollar is equal to\s*([\d,]+)\s*Iranian Rial", src, re.I)
             or re.search(r"1 US Dollar\s*=\s*([\d,]+)\s*IRR", src, re.I)
             or re.search(r"\bSell\s+([\d,]+)\s*IRR\s+Buy", src, re.I))
        if m:
            out["sell"] = num(m.group(1)); break
    if not out["sell"] or out["sell"] < MIN_RATE:
        raise ValueError("sell rate not found")
    m = (re.search(r"\bSell\s+[\d,]+\s*IRR\s+Buy\s+([\d,]+)\s*IRR", text, re.I)
         or re.search(r"Buy rate for USD to IRR.{0,120}?([\d,]{7,})\s*IRR", text, re.I))
    if m and num(m.group(1)) >= MIN_RATE:
        out["buy"] = num(m.group(1))
    m = re.search(r"([▲▼])\s*([\d.]+)\s*%\s*\(\s*([\d,]+)\s*IRR\s*\)\s*vs yesterday", text)
    if m:
        sign = 1 if m.group(1) == "▲" else -1
        out["change"], out["change_pct"] = sign * num(m.group(3)), sign * float(m.group(2))
    return out


def fetch():
    errs = []
    for u in URLS:
        try:
            req = urllib.request.Request(u, headers={"User-Agent": UA, "Accept": "text/html"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return parse(r.read().decode("utf-8", "ignore"))
        except Exception as e:
            errs.append(f"{u}: {e}")
    raise SystemExit("All sources failed:\n" + "\n".join(errs))


def main():
    info = fetch()
    now = datetime.now(timezone.utc)
    info["updated"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    info["source"] = "alanchand.com (Tehran open market)"
    with open("rate.json", "w") as f:
        json.dump(info, f, indent=1)

    hist = []
    if os.path.exists("history.json"):
        try:
            hist = json.load(open("history.json"))
        except ValueError:
            hist = []
    day = now.strftime("%Y-%m-%d")
    if info.get("change") is None:
        prev = [h for h in hist if h.get("d") < day]
        if prev and prev[-1].get("s"):
            ch = info["sell"] - prev[-1]["s"]
            info["change"], info["change_pct"] = ch, round(ch / prev[-1]["s"] * 100, 2)
            with open("rate.json", "w") as f:
                json.dump(info, f, indent=1)
    hist = [h for h in hist if h.get("d") != day] + [{"d": day, "s": info["sell"], "b": info["buy"]}]
    hist = sorted(hist, key=lambda h: h["d"])[-90:]
    with open("history.json", "w") as f:
        json.dump(hist, f, separators=(",", ":"))
    print(f"OK {info}")


if __name__ == "__main__":
    main()
