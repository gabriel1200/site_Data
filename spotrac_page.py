"""Spotrac's team "yearly" pages: loading them in a browser, and reading the 2026-12 layout.

Loading. Spotrac refuses plain scripts (HTTP 403 since 2026-11-18, HTTP 402 "payment required" by 2026-12-26) and headless
browsers, and shows "Update Your Browser" (403) to old Chrome versions. BrowserSession opens a normal visible window with
Playwright's own Chromium. It hides nothing: no changed user agent, no stealth settings. If Spotrac refuses it too, the
scrape stops (Refused) and the CSVs on disk stay as they are; don't work around that.

Layout. to_old_layout() rewrites the redesigned page into the table markup salary_scrape.py has always parsed
(dataTable-* ids, pill-* classes, data-sort amounts), so the parser and everything that reads its CSVs stay unchanged.
"""
import html
import re
from types import SimpleNamespace

from bs4 import BeautifulSoup, SoupStrainer

SEASON = re.compile(r"20\d\d-\d\d")
PLAYER_LINK = re.compile(r"/player/_/id/(\d+)")
CAP_HOLD = re.compile(r"Cap hold \$([\d,]+)")

# new table id -> the id salary_scrape.py looks for
PLAYER_TABLES = {"table_active": "dataTable-active", "table_dead": "dataTable-dead", "table_cap-hold": "dataTable-cap-hold"}
# yv-st-<status> -> pill class. A mutual option had no code in the old exports ("0"), and still has none.
STATUS_PILLS = {"club": "pill-club", "player": "pill-player", "ufa": "pill-ufa", "rfa": "pill-rfa",
                "non-guaranteed": "pill-non-guaranteed", "mutual": None}
# Lines Spotrac renamed; web_app's cap ledger reads the old names.
SUMMARY_LABELS = {"NBA Salary Cap": "Cap Maximum", "Active Roster": "Active Cap",
                  "Luxury Tax Line": "Tax Threshold", "Tax Salaries": "Total Tax"}


class Refused(RuntimeError):
    """Spotrac would not serve the page, or no browser could be opened; asking for the other teams is pointless."""


class BrowserSession:
    """The two methods salary_scrape.py uses of requests.Session (get, close), backed by a visible browser window."""

    def __init__(self):
        from playwright.sync_api import Error, sync_playwright
        self._pw = sync_playwright().start()
        try:
            # Wayland: under WSLg, Chrome's default X11 window crashes on launch (SIGTRAP, 2026-12-26).
            self._browser = self._pw.chromium.launch(headless=False, args=["--ozone-platform=wayland"])
        except Error as error:
            self._pw.stop()
            raise Refused("could not open a browser window (needs the laptop's display; if Chromium is missing: "
                          f"playwright install chromium). {str(error).splitlines()[0]}") from None
        self.version = self._browser.version
        self._page = self._browser.new_page()

    def get(self, url, timeout=20):
        response = self._page.goto(url, wait_until="commit", timeout=timeout * 1000)
        return SimpleNamespace(status_code=response.status, text=response.text())  # the HTML as served, before its scripts run

    def close(self):
        self._browser.close()
        self._pw.stop()


def _cell(text="", amount=None, pill=None):
    sort = "" if amount is None else f' data-sort="{amount}"'
    span = f'<span class="{pill}"></span>' if pill else ""
    return f"<td{sort}>{span}{html.escape(text)}</td>"


def _season_cell(cell, is_hold, team_note):
    pill = None
    for name in cell.get("class", []):
        if name.startswith("yv-st-"):
            status = name[len("yv-st-"):]
            if status not in STATUS_PILLS:
                print(f"  [warn] {team_note}: unknown Spotrac status '{status}'; written as no option")
            pill = STATUS_PILLS.get(status)
    amount = cell.get("data-sort")
    if is_hold:  # shown as "UFA"; the exact hold is in the cell's tooltip
        tip = cell.find(attrs={"aria-label": CAP_HOLD})
        if tip:
            amount = CAP_HOLD.search(tip["aria-label"]).group(1).replace(",", "")
    return _cell(amount=amount, pill=pill)


def _player_table(table, old_id):
    heads = [th.get_text(" ", strip=True) for th in table.find("tr").find_all(["th", "td"])]
    seasons = [i for i, head in enumerate(heads) if SEASON.fullmatch(head)]
    pos, age = heads.index("Pos"), heads.index("Age")
    rows = []
    for tr in table.find_all("tr")[1:]:
        cells = tr.find_all("td", recursive=False)
        if len(cells) != len(heads):
            continue
        first = cells[0]
        name = first.get("data-export", "").strip()
        badge = first.find(class_="cap-player-subtext")
        badge = badge.get_text(strip=True).upper() if badge else ""
        link = PLAYER_LINK.search(str(first))
        player_id = link.group(1) if link else None
        if badge == "WAIVED":  # the old page's form: the word in the name, and id 0 (the crosswalk matches these by name)
            name, player_id = f"{name} WAIVED", "0"
        label = html.escape(name)
        anchor = f'<a href="/nba/player/_/id/{player_id}/">{label}</a>' if player_id else label
        rows.append(f'<tr><td data-export="{html.escape(name)}">{anchor}</td>'
                    + _cell(cells[pos].get_text(strip=True)) + _cell(cells[age].get_text(strip=True))
                    + "".join(_season_cell(cells[i], old_id == "dataTable-cap-hold", name) for i in seasons) + "</tr>")
    if not rows:
        return ""
    head = "".join(f"<th>{h}</th>" for h in ["Player", "Pos", "Age"] + [heads[i] for i in seasons])
    return f'<table id="{old_id}"><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table>'


def _summary_table(table):
    heads = [c.get_text(" ", strip=True) for c in table.find("tr").find_all(["th", "td"])]
    seasons = [i for i, head in enumerate(heads) if SEASON.fullmatch(head)]
    rows = []
    for tr in table.find_all("tr")[1:]:
        cells = tr.find_all(["th", "td"], recursive=False)
        if len(cells) != len(heads) or "is-banner" in tr.get("class", []):
            continue
        label = cells[0].get_text(" ", strip=True)
        rows.append("<tr>" + _cell(SUMMARY_LABELS.get(label, label))
                    + "".join(_cell(cells[i].get_text(strip=True)) for i in seasons) + "</tr>")
    head = "".join(f"<th>{h}</th>" for h in ["CAP"] + [heads[i] for i in seasons])
    return f'<table id="dataTable-summary"><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table>'


def to_old_layout(page_html):
    """The page's cap tables in the old markup; a page without the new tables comes back unchanged."""
    soup = BeautifulSoup(page_html, "lxml", parse_only=SoupStrainer("table"))
    if soup.find("table", id="table_active") is None:
        return page_html
    parts = [_player_table(table, old_id) for new_id, old_id in PLAYER_TABLES.items()
             if (table := soup.find("table", id=new_id)) is not None]
    totals = soup.find("table", id="yearly_totals")
    if totals is not None:
        parts.append(_summary_table(totals))
    return f"<html><body>{''.join(parts)}</body></html>"
