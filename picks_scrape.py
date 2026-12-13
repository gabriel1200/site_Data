"""Future draft picks for every NBA team, from Fanspo's team pick pages (credit: fanspo.com).

Writes picks/ (read by CourtSketch /picks and the cap board, and copied to the Discord bot's data/):
  picks_raw.csv      every record as Fanspo serves it (one row per team page entry)
  picks.csv          one row per obligation, normalized (columns below), with our plain summary where one exists
  changes.csv        rows added / removed since the last good run, dated (the trade log)
  updated.csv        when the files were last written (one row)
  missing_summaries.csv  complex rules (swaps, pools, conditions) with no line in pick_summaries.csv yet

pick_summaries.csv (hand-written, kept in git) gives a one-line plain summary per complex rule, keyed on rule_id,
a hash of the rule's official wording. When a trade changes the wording, the old line stops matching and the rule is
listed in missing_summaries.csv; the pages fall back to the official wording until a new line is written.

picks.csv columns:
  team, year, round        the team whose ledger the row belongs to
  side                     own (the team's own pick) | held (another team's pick it holds or may get)
  state                    own: kept | swap (kept, others may swap) | owed | owed_prot | owed_either | forfeited
                           held: certain | protected | contingent
  how                      held contingent: swap | pool | one of
  who                      own: recipients ('|'-joined team codes); src: held: original team(s); holder: swap holders
  prot_lo, prot_hi         protected selections for this year's pick (2nd round uses 31-60), blank if none
  ladder                   every year's protection named in the wording, "2027:1-5|2028:1-5"
  cond                     1 if the obligation exists only if an earlier condition is met
  rule_id, summary, text   wording hash, our summary, official wording

Refuses to write (keeps yesterday's files) if any team fails to load, any team's row count falls by more than a third,
or any team lacks an own-pick row for a draft in the window.

    python picks_scrape.py                    # fetch (about a minute: 30 pages, 1.5 s apart)
    python picks_scrape.py --from-json F      # rebuild from a saved {team: [records]} file, no requests
"""
import argparse
import datetime as dt
import hashlib
import json
import re
import shutil
import sys
import time
from pathlib import Path

import pandas as pd
import requests

HERE = Path(__file__).resolve().parent
OUT = HERE / "picks"
DISCORD = HERE.parent / "discord" / "data" / "picks.csv"

SLUGS = {
    "ATL": "atlanta-hawks/1", "BOS": "boston-celtics/2", "BKN": "brooklyn-nets/3", "CHA": "charlotte-hornets/4",
    "CHI": "chicago-bulls/5", "CLE": "cleveland-cavaliers/6", "DAL": "dallas-mavericks/7", "DEN": "denver-nuggets/8",
    "DET": "detroit-pistons/9", "GSW": "golden-state-warriors/10", "HOU": "houston-rockets/11",
    "IND": "indiana-pacers/12", "LAC": "los-angeles-clippers/13", "LAL": "los-angeles-lakers/14",
    "MEM": "memphis-grizzlies/15", "MIA": "miami-heat/16", "MIL": "milwaukee-bucks/17",
    "MIN": "minnesota-timberwolves/18", "NOP": "new-orleans-pelicans/19", "NYK": "new-york-knicks/20",
    "OKC": "oklahoma-city-thunder/21", "ORL": "orlando-magic/22", "PHI": "philadelphia-76ers/23",
    "PHX": "phoenix-suns/24", "POR": "portland-trail-blazers/25", "SAC": "sacramento-kings/26",
    "SAS": "san-antonio-spurs/27", "TOR": "toronto-raptors/28", "UTA": "utah-jazz/29", "WAS": "washington-wizards/30",
}
TEAMS = list(SLUGS)
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}
NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', re.S)


def fetch_team(team, tries=3):
    url = f"https://fanspo.com/nba/teams/{SLUGS[team]}/draft-picks"
    for attempt in range(tries):
        try:
            r = requests.get(url, headers=HEADERS, timeout=45)
            r.raise_for_status()
            m = NEXT_DATA.search(r.text)
            state = json.loads(m.group(1))["props"]["pageProps"]["apolloState"]
            rows = [v for k, v in state.items() if k.startswith("nba_DraftPick:")]
            if rows:
                return rows
            raise ValueError("no nba_DraftPick records")
        except Exception as e:  # noqa: BLE001 - retried, then reported
            err = e
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"{team}: {err}")


def fetch_all():
    out, failed = {}, []
    for team in TEAMS:
        try:
            out[team] = fetch_team(team)
            print(f"  {team} {len(out[team])}", flush=True)
        except RuntimeError as e:
            failed.append(str(e))
        time.sleep(1.5)
    return out, failed


# ---------- normalization ----------

def codes(s, exclude=None):
    out = [c for c in re.findall(r"\b[A-Z]{3}\b", s or "") if c in TEAMS and c != exclude]
    return list(dict.fromkeys(out))


def rule_id(text):
    """Stable key for a rule's wording (whitespace-insensitive). '' for no wording."""
    t = " ".join((text or "").split())
    if not t or t == "No protections":
        return ""
    return hashlib.sha1(t.encode()).hexdigest()[:10]


def protection(text, year):
    """(lo, hi) protected for this year's pick, and every (year, lo, hi) the wording names."""
    t = (text or "").lower().strip()
    m = re.fullmatch(r"protected (\d+)-(\d+)", t)
    if m:
        return (int(m[1]), int(m[2])), []
    ladder = []
    for seg in re.findall(r"protected for selections? ([^;\[]+)", t):
        for lo, hi, yr in re.findall(r"(\d+)(?:-(\d+))?(?: in (\d{4}))?", seg):
            if len(lo) == 4:  # a bare year, not a selection
                continue
            ladder.append((int(yr) if yr else None, int(lo), int(hi or lo)))
    mine = [(lo, hi) for yr, lo, hi in ladder if yr in (None, year)]
    return (mine[0] if mine else None), [x for x in ladder if x[0]]


def is_swapish(r):
    d = r["details"].lower()
    return "swap" in r["to"].lower() or "swap" in r["from"].lower() or "swap" in d or "favorable" in d


def normalize(raw):
    rows = []
    for team, recs in raw.items():
        own_rows = {}
        for rec in recs:
            r = {k: (rec.get(k) or "").strip() for k in ("from", "to", "details")}
            y, rd, text = int(rec["year"]), int(rec["round"]), r["details"]
            prot, ladder = protection(text, y)
            swapish = is_swapish(r)
            if swapish:  # swap / pool wording quotes other picks' protections
                prot, ladder = None, []
            row = dict(team=team, year=y, round=rd, side="", state="", how="", who="", src="", holder="",
                       prot_lo=prot[0] if prot else None, prot_hi=prot[1] if prot else None,
                       ladder="|".join(f"{a}:{b}-{c}" for a, b, c in ladder) if len(ladder) > 1 else "",
                       cond=1 if text.lower().startswith("only if") else 0,
                       rule_id=rule_id(text), text="" if text == "No protections" else text)
            if not r["from"]:
                row["side"] = "own"
                if not r["to"]:
                    row["state"] = "kept"
                elif "forfeit" in r["to"].lower():
                    row["state"] = "forfeited"
                elif swapish and "swap" in r["to"].lower():
                    row["state"], row["who"] = "swap", "|".join(codes(r["to"], team))
                else:
                    who = codes(r["to"], team)
                    row["who"] = "|".join(who)
                    row["state"] = "owed_either" if len(who) > 1 else "owed_prot" if prot else "owed"
                own_rows.setdefault((y, rd), []).append(row)
            else:
                row["side"] = "held"
                src = codes(r["from"], team)
                row["src"] = "|".join(src)
                if swapish:
                    row["state"] = "contingent"
                    row["how"] = "swap" if "right to swap" in text else "pool"
                    row["holder"] = "|".join(codes(r["to"]))
                elif prot:
                    row["state"] = "protected"
                elif len(src) > 1:
                    row["state"], row["how"] = "contingent", "one of"
                else:
                    row["state"] = "certain"
                rows.append(row)
        # an own pick listed as kept and also as owed (split obligation): keep the owed rows
        for items in own_rows.values():
            owed = [i for i in items if i["state"] != "kept"]
            rows.extend(owed or items[:1])
    df = pd.DataFrame(rows).sort_values(["team", "round", "year", "side"], kind="stable")
    for c in ("prot_lo", "prot_hi"):
        df[c] = df[c].astype("Int64")
    return df.reset_index(drop=True)


def raw_frame(raw):
    recs = [dict(team=t, id=r.get("id", ""), year=r["year"], round=r["round"], frm=(r.get("from") or "").strip(),
                 to=(r.get("to") or "").strip(), details=(r.get("details") or "").strip())
            for t, rs in raw.items() for r in rs]
    return pd.DataFrame(recs).sort_values(["team", "year", "round", "frm", "to", "details"]).reset_index(drop=True)


def complex_rule(df):
    """Rows whose rule needs words: swaps, pools, conditions, either-or with wording, protection ladders."""
    return (df.rule_id != "") & (
        df.state.isin(["swap", "contingent", "owed_either"]) | (df.cond == 1) | (df.ladder != "")
    )


# ---------- checks and write ----------

def check(raw, prev_raw):
    problems = []
    missing = [t for t in TEAMS if not raw.get(t)]
    if missing:
        problems.append(f"no records for {', '.join(missing)}")
    years = sorted({int(r["year"]) for rs in raw.values() for r in rs})
    for t, rs in raw.items():
        for y in years:
            for rd in (1, 2):
                if not any(int(r["year"]) == y and int(r["round"]) == rd and not (r.get("from") or "").strip() for r in rs):
                    problems.append(f"{t} has no own-pick row for {y} round {rd}")
    if prev_raw is not None:
        before = prev_raw.groupby("team").size()
        for t, rs in raw.items():
            if t in before and len(rs) < before[t] * 2 / 3:
                problems.append(f"{t} fell from {before[t]} to {len(rs)} rows")
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-json", help="saved {team: [records]} file; no requests")
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    if args.from_json:
        raw, failed = json.load(open(args.from_json)), []
    else:
        print("Fetching Fanspo pick pages...")
        raw, failed = fetch_all()
    prev_path = OUT / "picks_raw.csv"
    prev_raw = pd.read_csv(prev_path, keep_default_na=False) if prev_path.exists() else None
    problems = failed + check(raw, prev_raw)
    if problems:
        print("Picks NOT updated (yesterday's files kept):\n  " + "\n  ".join(problems[:20]))
        return 1

    new_raw = raw_frame(raw)
    df = normalize(raw)
    sums_path = HERE / "pick_summaries.csv"
    sums = pd.read_csv(sums_path, keep_default_na=False, dtype=str) if sums_path.exists() else pd.DataFrame(columns=["rule_id", "summary"])
    df = df.merge(sums[["rule_id", "summary"]].drop_duplicates("rule_id"), on="rule_id", how="left")
    df["summary"] = df["summary"].fillna("")
    need = df[complex_rule(df) & (df.summary == "")]
    missing = (need.groupby("rule_id")
               .agg(year=("year", "first"), round=("round", "first"), teams=("team", lambda s: "|".join(sorted(set(s)))),
                    text=("text", "first")).reset_index())
    cols = ["team", "year", "round", "side", "state", "how", "who", "src", "holder", "prot_lo", "prot_hi",
            "ladder", "cond", "rule_id", "summary", "text"]
    df = df[cols]

    if prev_raw is not None:
        key = ["team", "year", "round", "frm", "to", "details"]
        m = prev_raw[key].astype(str).merge(new_raw[key].astype(str), how="outer", indicator=True)
        ch = m[m._merge != "both"].copy()
        if len(ch):
            ch.insert(0, "date", dt.date.today().isoformat())
            ch.insert(1, "change", ch.pop("_merge").map({"left_only": "removed", "right_only": "added"}))
            log = OUT / "changes.csv"
            ch.to_csv(log, mode="a", header=not log.exists(), index=False)
            print(f"{len(ch)} pick rows changed since the last run (picks/changes.csv)")

    new_raw.to_csv(prev_path, index=False)
    df.to_csv(OUT / "picks.csv", index=False)
    pd.DataFrame([{"updated": dt.datetime.now().astimezone().isoformat(timespec="minutes"), "source": "fanspo.com",
                   "teams": df.team.nunique(), "rows": len(df), "first_draft": int(df.year.min()),
                   "last_draft": int(df.year.max())}]).to_csv(OUT / "updated.csv", index=False)
    missing.to_csv(OUT / "missing_summaries.csv", index=False)
    if DISCORD.exists():  # only once the bot tracks the file (its PR merged and pulled), so a pull is never blocked
        shutil.copyfile(OUT / "picks.csv", DISCORD)
    n1 = missing[missing["round"] == 1]
    print(f"Picks updated: {len(df)} obligations, {df.team.nunique()} teams, drafts {df.year.min()}-{df.year.max()}.")
    if len(missing):
        print(f"  {len(missing)} complex rules have no summary yet ({len(n1)} first-round): picks/missing_summaries.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
