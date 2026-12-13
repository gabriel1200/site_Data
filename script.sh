[ -n "$NBA_SEASON_YEAR" ] || source ~/basketball/season.sh  # season config when run standalone
python ~/basketball/nb2py.py *.ipynb


python index_gen.py
python stat_scrape2.py
python player_level.py
python passing.py "${NBA_SEASON_YEAR}" "${NBA_SEASON_TYPE}"
python bio.py
python update_lebron2.py
# Current-season LEBRON from bball-index.com's public LEBRON Ratings table (R2 stops at 2025-26 since BBI's new site,
# Nov 2026). Replaces only this season's rows in lebron.csv, and only if its checks pass. ~15 s.
python bbi_lebron_scrape.py || echo "BBI LEBRON scrape stopped; lebron.csv keeps yesterday's current-season rows."


#python contract_data.py
#python contract_data2.py
python dates.py

python salary2.py
# Future draft picks (CourtSketch /picks and cap board, the bot's /picks; also copied to discord/data): Fanspo's 30 team
# pick pages, ~1 min. Keeps yesterday's files if any team fails or shrinks. pick_summaries.csv is hand-written: new or
# changed complex rules are listed in picks/missing_summaries.csv. Added 2026-12-13.
python picks_scrape.py || echo "Picks scrape stopped; picks/ keeps yesterday's files."
#python price.py
git add --all
git commit -m 'Daily Update'
git push origin master

#cp windex.csv ../web_app/data/windex.csv

#cp windex_ps.csv ../web_app/data/windex_ps.csv
#!/bin/bash

# Define destination directories
WEB_APP_DIR="../web_app/data"
DISCORD_DIR="../discord/data"

# Copy files to both destinations
cp nba_salaries.csv $WEB_APP_DIR/nba_salaries.csv
cp nba_options.csv $WEB_APP_DIR/nba_options.csv
cp nba_cap_holds.csv $WEB_APP_DIR/nba_cap_holds.csv
cp nba_summary.csv $WEB_APP_DIR/nba_summary.csv

cp nba_dead_money.csv $WEB_APP_DIR/nba_dead_money.csv

cp schedule.csv $WEB_APP_DIR/schedule.csv


cp lebron.csv $WEB_APP_DIR/lebron.csv
cp lebron.csv $DISCORD_DIR/lebron.csv

cp option.csv $WEB_APP_DIR/option.csv
cp option.csv $DISCORD_DIR/option.csv

cp salary.csv $WEB_APP_DIR/salary.csv
cp salary.csv $DISCORD_DIR/salary.csv

# The bot's /rim files (rimfreq, rim_acc, dfg and _p) are built from the engine's play-by-play by
# web_app/scripts/build_rim_onoff.py, which writes them here and into discord/data itself (all_scrapes.sh, after the
# Lineup Finder; since 2026-11-18). rimdfg is the old pbpstats-era file, read by nothing.
cp rimdfg.csv $DISCORD_DIR/rimdfg.csv




cp hustle.csv $WEB_APP_DIR/hustle.csv
cp hustle.csv $DISCORD_DIR/hustle.csv

cp hustle_ps.csv $WEB_APP_DIR/hustle_ps.csv
cp hustle_ps.csv $DISCORD_DIR/hustle_ps.csv

cp lebron.csv $WEB_APP_DIR/lebron.csv
cp lebron.csv $DISCORD_DIR/lebron.csv

#cp play_style.csv $WEB_APP_DIR/play_style.csv
#cp play_style.csv $DISCORD_DIR/play_style.csv

#cp play_style_p.csv $WEB_APP_DIR/play_style_p.csv
#cp play_style_p.csv $DISCORD_DIR/play_style_p.csv

cp playstyle.csv $WEB_APP_DIR/playstyle.csv
cp playstyle.csv $DISCORD_DIR/playstyle.csv

cp rimdfg_p.csv $DISCORD_DIR/rimdfg_p.csv




cp salary_spread.csv $WEB_APP_DIR/salary_spread.csv
cp salary_spread.csv $DISCORD_DIR/salary_spread.csv

cp team_shooting.csv $WEB_APP_DIR/team_shooting.csv
cp team_shooting.csv $DISCORD_DIR/team_shooting.csv

cp opp_team_shooting.csv $WEB_APP_DIR/opp_team_shooting.csv
cp opp_team_shooting.csv $DISCORD_DIR/opp_team_shooting.csv

cp team_shooting_ps.csv $WEB_APP_DIR/team_shooting_ps.csv
cp team_shooting_ps.csv $DISCORD_DIR/team_shooting_ps.csv

cp opp_team_shooting_ps.csv $WEB_APP_DIR/opp_team_shooting_ps.csv
cp opp_team_shooting_ps.csv $DISCORD_DIR/opp_team_shooting_ps.csv

#cp lebron.csv $WEB_APP_DIR/lebron.csv
#cp lebron.csv $DISCORD_DIR/lebron.csv

cp passing.csv $WEB_APP_DIR/passing.csv
cp passing.csv $DISCORD_DIR/passing.csv

cp passing_ps.csv $WEB_APP_DIR/passing_ps.csv
cp passing_ps.csv $DISCORD_DIR/passing_ps.csv

cp poss.csv $WEB_APP_DIR/poss.csv
cp poss.csv $DISCORD_DIR/poss.csv

cp team_avg.csv $WEB_APP_DIR/team_avg.csv
cp team_avg.csv $DISCORD_DIR/team_avg.csv

cp avg_shooting.csv $WEB_APP_DIR/avg_shooting.csv
cp avg_shooting.csv $DISCORD_DIR/avg_shooting.csv

cp player_shooting.csv $WEB_APP_DIR/player_shooting.csv
cp player_shooting.csv $DISCORD_DIR/player_shooting.csv

cp player_shooting_p.csv $WEB_APP_DIR/player_shooting_p.csv
cp player_shooting_p.csv $DISCORD_DIR/player_shooting_p.csv

cp totals.csv $WEB_APP_DIR/totals.csv
cp totals.csv $DISCORD_DIR/totals.csv

cp totals_ps.csv $WEB_APP_DIR/totals_ps.csv
cp totals_ps.csv $DISCORD_DIR/totals_ps.csv

cp scoring.csv $WEB_APP_DIR/scoring.csv
cp scoring.csv $DISCORD_DIR/scoring.csv

cp scoring_ps.csv $WEB_APP_DIR/scoring_ps.csv
cp scoring_ps.csv $DISCORD_DIR/scoring_ps.csv

cp playtype.csv $WEB_APP_DIR/playtype.csv
cp playtype.csv $DISCORD_DIR/playtype.csv


cp playtype_p.csv $WEB_APP_DIR/playtype_p.csv
cp playtype_p.csv $DISCORD_DIR/playtype_p.csv


cp teamplay_p.csv $WEB_APP_DIR/teamplay_p.csv
cp teamplay_p.csv $DISCORD_DIR/teamplay_p.csv

cp teamplay.csv $WEB_APP_DIR/teamplay.csv
cp teamplay.csv $DISCORD_DIR/teamplay.csv

cp teamplayd_p.csv $WEB_APP_DIR/teamplayd_p.csv
cp teamplayd_p.csv $DISCORD_DIR/teamplayd_p.csv

cp teamplayd.csv $WEB_APP_DIR/teamplayd.csv
cp teamplayd.csv $DISCORD_DIR/teamplayd.csv

cp shotzone.csv $WEB_APP_DIR/shotzone.csv
cp shotzone.csv $DISCORD_DIR/shotzone.csv

cp shotzone_ps.csv $WEB_APP_DIR/shotzone_ps.csv
cp shotzone_ps.csv $DISCORD_DIR/shotzone_ps.csv

cp team_shotzone.csv $WEB_APP_DIR/team_shotzone.csv
cp team_shotzone.csv $DISCORD_DIR/team_shotzone.csv

cp team_shotzone_vs.csv $WEB_APP_DIR/team_shotzone_vs.csv
cp team_shotzone_vs_ps.csv $WEB_APP_DIR/team_shotzone_vs_ps.csv

cp team_shotzone_ps.csv $WEB_APP_DIR/team_shotzone_ps.csv
cp team_shotzone_ps.csv $DISCORD_DIR/team_shotzone_ps.csv

cp tracking.csv $WEB_APP_DIR/tracking.csv
cp tracking.csv $DISCORD_DIR/tracking.csv

cp tracking_p.csv $WEB_APP_DIR/tracking_p.csv
cp tracking_p.csv $DISCORD_DIR/tracking_p.csv

cp dribbleshot.csv $WEB_APP_DIR/dribbleshot.csv
cp dribbleshot.csv $DISCORD_DIR/dribbleshot.csv

cp dribbleshot_ps.csv $WEB_APP_DIR/dribbleshot_ps.csv
cp dribbleshot_ps.csv $DISCORD_DIR/dribbleshot_ps.csv

cp jumpdribble.csv $WEB_APP_DIR/jumpdribble.csv
cp jumpdribble.csv $DISCORD_DIR/jumpdribble.csv

cp jumpdribble_ps.csv $WEB_APP_DIR/jumpdribble_ps.csv
cp jumpdribble_ps.csv $DISCORD_DIR/jumpdribble_ps.csv

cp tsavg.csv $WEB_APP_DIR/tsavg.csv
cp tsavg.csv $DISCORD_DIR/tsavg.csv

cp index_master.csv $WEB_APP_DIR/index_master.csv
cp index_master.csv $DISCORD_DIR/index_master.csv



cp team_index.csv $WEB_APP_DIR/team_index.csv
cp team_index.csv $DISCORD_DIR/team_index.csv


cp team_index_ps.csv $WEB_APP_DIR/team_index_ps.csv
cp team_index_ps.csv $DISCORD_DIR/team_index_ps.csv
cp index_master.csv ../player_sheets/lineups/index_master.csv


cp index_master_ps.csv ../player_sheets/lineups/index_master_ps.csv


# Files kept current by web_app scripts (update_tplayer.py, price.py, the windex build), not by site_data.
# The bot reads the same files, so mirror them from web_app/data. cp -p keeps the mtime so staleness stays visible.
for f in tplayer_stats.csv tplayer_stats_ps.csv pay_table.csv windex.csv windex_ps.csv; do
    [ -f "$WEB_APP_DIR/$f" ] && cp -p "$WEB_APP_DIR/$f" "$DISCORD_DIR/$f"
done
