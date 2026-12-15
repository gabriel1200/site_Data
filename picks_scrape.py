"""Future draft picks for every NBA team, from Fanspo's team pick pages (credit: fanspo.com).

Writes picks/ (read by CourtSketch /picks and the cap board, and copied to the Discord bot's data/):
  picks_raw.csv      every record as Fanspo serves it (one row per team page entry)
  picks.csv          one row per obligation, normalized (columns below), with our plain summary where one exists
  changes.csv        rows added / removed since the last good run, dated (the trade log)
  updated.csv        when the files were last written (one row)
  missing_summaries.csv  complex rules (swaps, pools, conditions) with no line in pick_summaries.csv yet

pick_rules_manual.csv (hand-written) settles groups Fanspo lists with no wording (pools of 2nds, the 2027 UTA/CLE/MIN
and 2029 POR/MIL/BOS 1sts) from the trade records: our wording citing each trade, with roles like pick_summaries.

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
    for yr in re.findall(r"unprotected in (\d{4})", t):  # e.g. "1-14 in 2027 and unprotected in 2028"
        ladder.append((int(yr), 0, 0))
    mine = [(lo, hi) for yr, lo, hi in ladder if yr in (None, year) and lo]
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
                       rule_id=rule_id(text), text="" if text == "No protections" else text,
                       _noise=int("swap" in (r["from"] + r["to"]).lower()))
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


def parse_roles(s):
    """'LAC:down=OKC+up=TOR; OKC:up=LAC' -> {'LAC': {'down': ['OKC'], 'up': ['TOR']}, 'OKC': {'up': ['LAC']}}"""
    out = {}
    for part in (s or "").split(";"):
        if not part.strip():
            continue
        team, toks = part.split(":", 1)
        d = out.setdefault(team.strip(), {})
        for tok in toks.split("+"):
            k, _, v = tok.strip().partition("=")
            if k not in ("owes", "down", "up", "extra"):
                raise ValueError(f"unknown role {k!r} in {s!r}")
            v, _, prot = v.partition("@")  # extra=NOP/MIL@1-4: the pick it gets unless it lands 1-4
            if prot:
                d["prot"] = [int(x) for x in prot.split("-")]
            d.setdefault(k, []).extend(x for x in v.split("/") if x)
    return out


def _join(*parts):
    return "\n\n".join(dict.fromkeys(p for p in parts if p))


def apply_roles(df, sums):
    """Rebuild every team-year-round a swap or pool rule touches from the rule's hand-written roles.

    Fanspo's own/held split follows each team page's from/to fields, which misread swaps: a swap right becomes an
    'extra' pick, a pick swapped away reads as kept, a pick owed to a pool reads as 'may be swapped', the wrong team
    holds the swap (the first holder in a chain), and a team's page can lack the row entirely (DAL 2028). The roles
    (pick_summaries.csv 'roles') say per team what the rule does to it:
      owes=A/B   its own pick leaves (to one of these)          down=A/B  it keeps a pick these teams may swap down
      up=A/B     it may swap its pick up for one of these        extra=A/B it gets a pick beyond its own, from these
      extra=A/B@1-4  ... unless that pick lands 1-4
    Roles apply to every team they name, whether or not that team's page lists the rule.
    """
    roles = {r.rule_id: parse_roles(r.roles) for r in sums.itertuples() if getattr(r, "roles", "")}
    summ = dict(zip(sums.rule_id, sums.summary))
    manual = {r.rule_id: r for r in sums.itertuples() if getattr(r, "text", "")}
    df = df.copy()
    for c in ("up", "down", "roll"):
        df[c] = ""
    touched = {}  # (team, year, round) -> list of (rule_id, role)
    manual_keys = set()  # touched by a rule Fanspo lists without wording: its plain own rows are that rule's
    extra_rows = []
    for rid, rr in roles.items():
        rows = df[df.rule_id == rid]
        if rid in manual:  # a rule Fanspo lists without wording (pick_rules_manual.csv, from the trade records)
            m = manual[rid]
            y, rd, text = int(m.year), int(m.round), m.text
            group = {t for t, role in rr.items()} | {x for role in rr.values() for k in ("owes", "down", "up", "extra") for x in role.get(k, [])}
        elif rows.empty:  # the rule left Fanspo (traded or settled): nothing to apply
            continue
        else:
            y, rd, text = int(rows.year.iloc[0]), int(rows["round"].iloc[0]), rows.text.iloc[0]
            group = None
        for team, role in rr.items():
            key = (team, y, rd)
            here = (df.team == team) & (df.year == y) & (df["round"] == rd)
            drop = here & (df.side == "held") & (df.rule_id == rid)
            if role.get("extra"):  # a plain row for the same pick is superseded by the rule (PHI's LAC 2028)
                src = set(role["extra"])
                drop |= here & (df.side == "held") & (df.rule_id == "") & df.src.map(lambda s: bool(s) and set(s.split("|")) <= src)
            drop |= here & (df.side == "held") & (df.rule_id == "") & (df._noise == 1) & (
                bool(role.get("owes") or role.get("down") or role.get("up")))
            if group:  # Fanspo's unworded rows for this group are the rule's, read one page at a time
                drop |= here & (df.side == "held") & (df.rule_id == "") & df.src.map(lambda s: bool(s) and set(s.split("|")) <= group)
            df = df[~drop]
            if role.get("extra"):
                prot = role.get("prot") or [None, None]
                extra_rows.append(dict(team=team, year=y, round=rd, side="held", state="contingent",
                                       how="pool" if len(role["extra"]) > 1 else "cond",
                                       who="", src="|".join(role["extra"]), holder="", prot_lo=prot[0], prot_hi=prot[1],
                                       ladder="", cond=0, rule_id=rid, summary=summ.get(rid, ""), text=text,
                                       _noise=0, up="", down="", roll=""))
            if role.get("owes") or role.get("down") or role.get("up"):
                touched.setdefault(key, []).append((rid, role, text))
                if group:
                    manual_keys.add(key)
    if extra_rows:
        df = pd.concat([df, pd.DataFrame(extra_rows)], ignore_index=True)

    new_own = []
    for (team, y, rd), items in touched.items():
        here = (df.team == team) & (df.year == y) & (df["round"] == rd) & (df.side == "own")
        rids = {rid for rid, _, _ in items}
        owes = [t for _, role, _ in items for t in role.get("owes", [])]
        keep = df[here & ~df.rule_id.isin(rids) & ~(df._noise == 1)]
        if owes or (team, y, rd) in manual_keys:  # the rule decides where the pick goes; plain rows are part of it
            keep = keep[keep.rule_id != ""]
        keep = keep[keep.state != "kept"]
        df = df[~here]
        if owes:
            owes = list(dict.fromkeys(owes))
            base = dict(state="owed_either" if len(owes) > 1 else "owed", who="|".join(owes), prot_lo=None,
                        prot_hi=None, ladder="", cond=0, rule_id="", summary="", text="")
        elif len(keep):
            base = keep.iloc[0].to_dict()
        else:
            base = dict(state="kept", who="", prot_lo=None, prot_hi=None, ladder="", cond=0, rule_id="",
                        summary="", text="")
        down = list(dict.fromkeys(t for _, role, _ in items for t in role.get("down", [])))
        up = list(dict.fromkeys(t for _, role, _ in items for t in role.get("up", [])))
        if base["state"] == "kept" and down:
            base["state"], base["who"] = "swap", "|".join(down)
        row = dict(team=team, year=y, round=rd, side="own", how="", src="", holder="", _noise=0, roll="")
        row.update({k: base[k] for k in ("state", "who", "prot_lo", "prot_hi", "ladder", "cond")})
        row["up"], row["down"] = "|".join(up), "|".join(down)
        row["rule_id"] = "|".join(dict.fromkeys(x for x in [base["rule_id"], *[rid for rid, _, _ in items]] if x))
        row["summary"] = _join(base["summary"], *[summ.get(rid, "") for rid, _, _ in items])
        row["text"] = _join(base["text"], *[t for _, _, t in items])
        new_own.append(row)
    if new_own:
        df = pd.concat([df, pd.DataFrame(new_own)], ignore_index=True)
    return df


def apply_rolls(df):
    """A protected own pick that rolls to a later year (DEN to OKC 2027-29, MIA to CHA 2027-28) puts that later
    year's pick in doubt: mark the owner's later own pick and give the recipient a held row for it."""
    df = df.copy()
    add = []
    src_rows = df[(df.side == "own") & (df.state == "owed_prot") & (df.ladder != "")]
    for r in src_rows.itertuples():
        for yr, lo, hi in re.findall(r"(\d{4}):(\d+)-(\d+)", r.ladder):
            yr, lo, hi = int(yr), int(lo), int(hi)
            if yr <= int(r.year):
                continue
            tag = f"{r.who}:{r.year}:{lo}-{hi}"
            m = (df.team == r.team) & (df.year == yr) & (df["round"] == r.round) & (df.side == "own")
            df.loc[m, "roll"] = df.loc[m, "roll"].map(lambda v: "|".join(x for x in (v, tag) if x))
            for col, val in (("summary", r.summary), ("text", r.text)):
                df.loc[m, col] = df.loc[m, col].map(lambda v: _join(v, val))
            df.loc[m, "rule_id"] = df.loc[m, "rule_id"].map(lambda v: "|".join(dict.fromkeys(x for x in (v, r.rule_id) if x)))
            add.append(dict(team=r.who, year=yr, round=r.round, side="held", state="contingent", how="roll",
                            who="", src=r.team, holder="", prot_lo=lo or None, prot_hi=hi or None, ladder=r.ladder,
                            cond=1, rule_id=r.rule_id, summary=r.summary, text=r.text, _noise=0, up="", down="",
                            roll=f"{r.team}:{r.year}"))
    if add:
        df = pd.concat([df, pd.DataFrame(add)], ignore_index=True)
    return df


def role_gaps(df, sums):
    """Swap / pool rules a team's rows carry with no role for that team: the pages would guess. Listed in
    missing_summaries.csv until a role is written."""
    roles = {r.rule_id: parse_roles(r.roles) for r in sums.itertuples() if getattr(r, "roles", "")}
    swapish = df[(df.rule_id != "") & (df.how != "roll") & df.text.str.contains("swap|favorable", case=False)]
    gaps = {}
    for r in swapish.itertuples():
        for rid in r.rule_id.split("|"):
            if r.team not in roles.get(rid, {}):
                gaps.setdefault(rid, set()).add(r.team)
    return gaps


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
    ap.add_argument("--from-raw", action="store_true", help="rebuild from picks/picks_raw.csv (after editing roles); no requests")
    ap.add_argument("--out", help="write here instead of picks/ (and skip the bot copy and the trade log)")
    args = ap.parse_args()
    out_dir = Path(args.out) if args.out else OUT
    out_dir.mkdir(exist_ok=True, parents=True)
    if args.from_raw:
        rr = pd.read_csv(OUT / "picks_raw.csv", keep_default_na=False, dtype=str)
        raw = {t: [{"id": r.id, "year": r.year, "round": r.round, "from": r.frm, "to": r.to, "details": r.details}
                   for r in g.itertuples()] for t, g in rr.groupby("team")}
        failed = []
    elif args.from_json:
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
    sums = (pd.read_csv(sums_path, keep_default_na=False, dtype=str) if sums_path.exists()
            else pd.DataFrame(columns=["rule_id", "summary", "roles"]))
    if "roles" not in sums:
        sums["roles"] = ""
    man_path = HERE / "pick_rules_manual.csv"
    if man_path.exists():
        man = pd.read_csv(man_path, keep_default_na=False, dtype=str)
        sums = pd.concat([sums.assign(text=""), man[["rule_id", "summary", "roles", "text", "year", "round"]]], ignore_index=True)
    df = df.merge(sums[["rule_id", "summary"]].drop_duplicates("rule_id"), on="rule_id", how="left")
    df["summary"] = df["summary"].fillna("")
    need = df[complex_rule(df) & (df.summary == "")]
    missing = (need.groupby("rule_id")
               .agg(year=("year", "first"), round=("round", "first"), teams=("team", lambda s: "|".join(sorted(set(s)))),
                    text=("text", "first")).reset_index())
    missing["needs"] = "summary"
    df = apply_rolls(apply_roles(df, sums))
    gaps = role_gaps(df, sums)
    if gaps:
        g = df[df.rule_id.isin(gaps)].drop_duplicates("rule_id")
        g = pd.DataFrame([dict(rule_id=r.rule_id, year=r.year, round=r.round, teams="|".join(sorted(gaps[r.rule_id])),
                               text=r.text, needs="roles") for r in g.itertuples()])
        missing = pd.concat([missing, g], ignore_index=True)
    cols = ["team", "year", "round", "side", "state", "how", "who", "src", "holder", "prot_lo", "prot_hi",
            "ladder", "cond", "up", "down", "roll", "rule_id", "summary", "text"]
    df = df.sort_values(["team", "round", "year", "side"], kind="stable")[cols].reset_index(drop=True)
    for c in ("prot_lo", "prot_hi"):
        df[c] = df[c].astype("Int64")

    if args.out:
        df.to_csv(out_dir / "picks.csv", index=False)
        missing.to_csv(out_dir / "missing_summaries.csv", index=False)
        print(f"Wrote {len(df)} rows to {out_dir} (picks/ untouched).")
        return 0

    if prev_raw is not None and not args.from_raw:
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
