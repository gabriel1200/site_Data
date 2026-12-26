"""The 2026-12 Spotrac layout, read through salary_scrape's own processors."""
import pytest

import salary_scrape as scraper
from spotrac_page import Refused, to_old_layout

HEAD = ('<tr><th>{first}</th><th>Pos</th><th>Age</th><th>Trade Restr.</th><th>Ext. Elig.</th>'
        '<th>2026-27</th><th>2027-28</th></tr>')


def row(name, pid, *cells, badge=""):
    link = f'<a class="cap-player-name" href="https://www.spotrac.com/nba/player/_/id/{pid}/x">{name}</a>' if pid else name
    sub = f'<span class="cap-player-subtext">{badge}</span>' if badge else ""
    return (f'<tr><td data-export="{name}"><span class="d-none">zzz</span>{link}<span>SG · 25 EXT</span>{sub}</td>'
            f'<td>SG</td><td>25</td><td data-sort="0">—</td><td data-sort="2288044800">Jul 1, 2027</td>{"".join(cells)}</tr>')


def money(amount, status=""):
    return f'<td class="{f"is-status yv-st yv-st-{status}" if status else ""}" data-sort="{amount}">${amount:,}</td>'


def free_agent(kind, hold):
    sort = {"ufa": 5, "rfa": 4}[kind]
    return (f'<td class="is-status yv-st yv-st-{kind}" data-sort="{sort}"><span aria-label="X · 2027-28: FA · Bird Rights. '
            f'Cap hold ${hold:,}. Qualifying offer $9,999,999">{kind.upper()}</span></td>')


NONE = '<td data-sort="-10"></td>'


def page(active="", dead="", holds="", totals=""):
    def table(table_id, rows):
        return f'<table id="{table_id}"><thead>{HEAD.format(first="Player (2)")}</thead><tbody>{rows}</tbody></table>' if rows else ""
    summary = ('<table id="yearly_totals"><thead><tr><th>Cap Maximum Summary</th><td></td><td></td><th>2026-27</th>'
               f'<th>2027-28</th></tr></thead><tbody>{totals}</tbody></table>')
    return "<html><body>" + table("table_active", active) + table("table_dead", dead) + table("table_cap-hold", holds) + summary + "</body></html>"


class Session:
    version = "test"

    def __init__(self, text="", status=200):
        self.text, self.status_code, self.calls = text, status, 0

    def get(self, url, timeout=0):
        self.calls += 1
        return self

    def close(self):
        pass


def books(**tables):
    return scraper.team_books(Session(page(**tables)), "MIL")


def test_active_amounts_options_and_ids():
    sal, opt, *_ = books(active=row("Kevin Porter Jr.", 11, money(5000000), money(6000000, "player"))
                         + row("A B", 12, money(4000000, "non-guaranteed"), free_agent("ufa", 21900000))
                         + row("C D", 13, money(3000000, "club"), money(3500000, "mutual")))
    assert list(sal.columns) == ["Player", "spotrac_id", "Pos", "Age", "2026-27", "2027-28", "Team"]
    assert sal.Player.tolist() == ["Kevin Porter", "A B", "C D"] and sal.spotrac_id.tolist() == ["11", "12", "13"]
    assert sal["2027-28"].tolist() == [6000000, 0, 3500000]  # a pending free agent's hold is not salary
    assert opt["2026-27"].tolist() == ["0", "NG", "T"] and opt["2027-28"].tolist() == ["P", "UFA", "0"]


def test_holds_are_exact_and_waived_rows_keep_their_old_form():
    active = row("A B", 12, money(4000000), NONE)
    _, _, holds, dead, _ = books(active=active, dead=row("Damian Lillard", 10814, money(21311053), NONE, badge="WAIVED"),
                                 holds=row("E F", 14, free_agent("rfa", 2449421), NONE)
                                 + row("Incomplete Roster Charge", None, NONE, money(1432161)))
    assert holds["2026-27"].tolist() == [2449421, 0] and holds["2027-28"].tolist() == [0, 1432161]
    assert dead.loc[0, "Player"] == "Damian Lillard WAIVED" and dead.loc[0, "spotrac_id"] in (None, "0")


def test_released_and_voided_rows_are_one_dead_cap_player():
    dead = books(active=row("A B", 12, money(4000000), NONE),
                 dead=row("Gary Trent Jr.", 27003, money(15200000), NONE, badge="RELEASED")
                 + row("Gary Trent Jr.", 27003, NONE, money(16400000), badge="VOIDED"))[3]
    assert dead[["Player", "2026-27", "2027-28"]].values.tolist() == [["Gary Trent", 15200000, 16400000]]


def test_summary_keeps_the_labels_the_cap_ledger_reads():
    totals = ('<tr class="is-banner"><th>Salary Cap</th><td></td><td></td><th>2026-27</th><th>2027-28</th></tr>'
              '<tr><th>Active Roster</th><td></td><td></td><td>$193,511,432</td><td></td></tr>'
              '<tr><th>Cap Space</th><td></td><td></td><td>-$43,241,891</td><td>$5</td></tr>')
    summary = books(active=row("A B", 12, money(4000000), NONE), totals=totals)[4]
    assert summary[["CAP", "2026-27"]].values.tolist() == [["Active Cap", 193511432], ["Cap Space", -43241891]]


def test_old_layout_passes_through():
    old = '<table id="dataTable-active"></table>'
    assert to_old_layout(old) == old


@pytest.mark.parametrize("status", [402, 403])
def test_a_refusal_stops_the_whole_run(monkeypatch, status):
    session = Session(status=status)
    monkeypatch.setattr(scraper, "BrowserSession", lambda: session)
    monkeypatch.setattr(scraper.time, "sleep", lambda seconds: None)
    with pytest.raises(Refused):
        scraper.scrape_all_teams(["ATL", "BOS"])
    assert session.calls == 3  # the first team's tries only
