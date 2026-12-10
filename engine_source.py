"""Season totals from the play-by-play engine, in pbpstats' get-totals layout (pbpstats retirement Phase 2 #5, 2026-12-09).

stat_scrape2.py (shotzone, poss, team_shotzone, wowy/player_*) and passing.py read these instead of pbpstats' get-totals
(Type Player / Team / Opponent). The files are built earlier in the daily run by nba-pipeline tools/engine_totals/daily.sh:
    engine_totals/gen_totals/<yr>[_ps]_pbp.csv       one row per player, every player (pbpstats capped at 500), all teams combined
    engine_totals/team_totals/<yr>[vs][ps].csv       one row per team; vs = the opponents' side (pbpstats' Opponent)
Year = season end year. Columns are pbpstats' names (CourtSketch docs/pbpstats_map); the three ShotQuality averages have no
source and are absent. A missing or bad file returns an empty frame and says why, so callers keep their saved data.
"""
import os

import pandas as pd

ENGINE = os.environ.get('ENGINE_TOTALS_DIR', os.path.expanduser('~/basketball/engine_totals'))


def _read(path, end_year, key):
    if not os.path.exists(path):
        print(f'engine totals: {path} not found; keeping the saved data')
        return pd.DataFrame()
    try:
        d = pd.read_csv(path, low_memory=False)
    except Exception as e:
        print(f'engine totals: {path} does not parse ({type(e).__name__}); keeping the saved data')
        return pd.DataFrame()
    why = None
    if len(d) == 0 or key not in d:
        why = 'empty or no ' + key
    elif d[key].duplicated().any():
        why = f'{int(d[key].duplicated().sum())} repeated {key}'
    elif 'year' in d and set(d['year'].astype(str).str[:4]) != {str(end_year)}:
        why = f"year {sorted(set(d['year'].astype(str)))} is not {end_year}"
    if why:
        print(f'engine totals: {path} refused ({why}); keeping the saved data')
        return pd.DataFrame()
    return d


def player_totals(end_year, ps=False):
    """Player season totals (pbpstats get-totals Type=Player)."""
    return _read(os.path.join(ENGINE, 'gen_totals', f"{end_year}{'_ps' if ps else ''}_pbp.csv"), end_year, 'EntityId')


def team_totals(end_year, ps=False, vs=False):
    """Team season totals (Type=Team), or the opponents' side (Type=Opponent) with vs."""
    return _read(os.path.join(ENGINE, 'team_totals', f"{end_year}{'vs' if vs else ''}{'ps' if ps else ''}.csv"), end_year, 'TeamId')
