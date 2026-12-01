import streamlit as st
import pandas as pd
from streamlit_option_menu import option_menu
from datetime import date, timedelta
import mysql.connector
from mysql.connector import Error

# --------------------------------------------------------------------------
# DATABASE CONNECTION
# --------------------------------------------------------------------------


def get_connection():
    return mysql.connector.connect(
        host="localhost", database="nhl_analytics_hub", user="root", password="root"
    )


def run_query(sql, params=None):
    """Run a SELECT query and return a DataFrame. Raises on error (caller handles display)."""
    conn = get_connection()
    try:
        df = pd.read_sql(sql, conn, params=params)
        return df, None
    except Exception as e:
        conn.rollback()
        return None, str(e)


@st.cache_data(ttl=300)
def cached_query(sql, params=None):
    df, err = run_query(sql, params)
    return df, err


# --------------------------------------------------------------------------
# SIDEBAR NAVIGATION
# --------------------------------------------------------------------------

with st.sidebar:
    st.markdown("## 🏒 NHL Analytics Hub")
    page = option_menu(
        menu_title=None,
        options=[
            "Home",
            "Standings",
            "Team Info",
            "Player Search",
            "Game Results",
            "Leaderboards",
            "SQL Query",
        ],
        icons=[
            "house",
            "list-ol",
            "shield",
            "search",
            "calendar-event",
            "trophy",
            "database",
        ],
        default_index=0,
    )

# ==========================================================================
# HOME
# ==========================================================================
if page == "Home":
    st.title("🏒 NHL Analytics Hub")
    st.caption(
        "A league-wide snapshot of teams, players, games, and standout performances."
    )

    kpi_sql = """
        SELECT
            (SELECT COUNT(*) FROM teams)                    AS total_teams,
            (SELECT COUNT(*) FROM players)                  AS total_players,
            (SELECT COUNT(*) FROM games)                     AS total_games,
            (SELECT COALESCE(SUM(goals_for), 0) FROM standings) AS total_goals
    """
    kpis, err = cached_query(kpi_sql)

    if err:
        st.error(f"Could not load KPI data: {err}")
    else:
        row = kpis.iloc[0]
        c1, c2, c3, c4 = st.columns(4)
        for col, label, value in zip(
            [c1, c2, c3, c4],
            ["Teams", "Players", "Games", "Total Goals"],
            [row.total_teams, row.total_players, row.total_games, row.total_goals],
        ):
            with col:
                with st.container(border=True):
                    st.metric(label, int(value))

    st.divider()

    c1, c2 = st.columns(2)

    with c1:
        st.subheader("🥇 Top Scorer")
        sql = """
            SELECT p.first_name || ' ' || p.last_name AS player,
                   t.team_name, s.goals, s.assists, s.points
            FROM skater_season_stats s
            JOIN players p ON p.player_id = s.player_id
            JOIN teams t ON t.team_id = s.team_id
            ORDER BY s.points DESC
            LIMIT 1
        """
        df, err = cached_query(sql)
        if err:
            st.error(err)
        elif df is not None and not df.empty:
            r = df.iloc[0]
            with st.container(border=True):
                st.metric(
                    f"{r.player} ({r.team_name})",
                    f"{r.points} pts",
                    f"{r.goals}G / {r.assists}A",
                )

    with c2:
        st.subheader("🧤 Best Goalie (Save %)")
        sql = """
            SELECT p.first_name || ' ' || p.last_name AS player,
                   t.team_name, g.save_pct, g.wins, g.shutouts
            FROM goalie_season_stats g
            JOIN players p ON p.player_id = g.player_id
            JOIN teams t ON t.team_id = g.team_id
            WHERE g.games_played >= 5
            ORDER BY g.save_pct DESC
            LIMIT 1
        """
        df, err = cached_query(sql)
        if err:
            st.error(err)
        elif df is not None and not df.empty:
            r = df.iloc[0]
            with st.container(border=True):
                st.metric(
                    f"{r.player} ({r.team_name})",
                    f"{r.save_pct:.3f}",
                    f"{r.wins} W / {r.shutouts} SO",
                )

    st.divider()
    st.subheader("Goals For by Team")
    sql = """
        SELECT t.team_abbrev, s.goals_for
        FROM standings s
        JOIN teams t ON t.team_id = s.team_id
        ORDER BY s.goals_for DESC
    """
    df, err = cached_query(sql)
    if err:
        st.error(err)
    elif df is not None and not df.empty:
        st.bar_chart(df.set_index("team_abbrev")["goals_for"])

# ==========================================================================
# STANDINGS
# ==========================================================================
elif page == "Standings":
    st.title("League Standings")

    conf_df, _ = cached_query("SELECT DISTINCT conference_name FROM teams ORDER BY 1")
    div_df, _ = cached_query("SELECT DISTINCT division_name FROM teams ORDER BY 1")

    c1, c2 = st.columns(2)
    with c1:
        conf_choice = st.selectbox(
            "Conference",
            ["All"]
            + (conf_df["conference_name"].tolist() if conf_df is not None else []),
        )
    with c2:
        div_choice = st.selectbox(
            "Division",
            ["All"] + (div_df["division_name"].tolist() if div_df is not None else []),
        )

    where_clauses = []
    params = []
    if conf_choice != "All":
        where_clauses.append("t.conference_name = %s")
        params.append(conf_choice)
    if div_choice != "All":
        where_clauses.append("t.division_name = %s")
        params.append(div_choice)

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    sql = f"""
        SELECT t.team_name, t.conference_name, t.division_name,
               s.games_played, s.wins, s.losses, s.ot_losses, s.points,
               s.goals_for, s.goals_against, s.streak_type, s.streak_count
        FROM standings s
        JOIN teams t ON t.team_id = s.team_id
        {where_sql}
        ORDER BY s.points DESC
    """
    df, err = run_query(sql, params if params else None)
    if err:
        st.error(f"Query failed: {err}")
    elif df is not None:
        if df.empty:
            st.info("No standings found for that filter.")
        else:
            st.dataframe(df, use_container_width=True, hide_index=True)

# ==========================================================================
# TEAM INFO
# ==========================================================================
elif page == "Team Info":
    st.title("Team Info")

    teams_df, err = cached_query(
        "SELECT team_id, team_name, team_abbrev, logo_url FROM teams ORDER BY team_name"
    )
    if err:
        st.error(err)
    elif teams_df is not None and not teams_df.empty:
        team_name = st.selectbox("Select a team", teams_df["team_name"].tolist())
        team_row = teams_df[teams_df["team_name"] == team_name].iloc[0]

        detail_sql = """
            SELECT team_name, conference_name, division_name, logo_url
            FROM teams WHERE team_id = %s
        """
        detail_df, derr = run_query(detail_sql, [int(team_row.team_id)])

        if derr:
            st.error(derr)
        elif detail_df is not None and not detail_df.empty:
            d = detail_df.iloc[0]
            c1, c2 = st.columns([1, 3])
            with c1:
                if d.logo_url:
                    st.image(d.logo_url, width=140)
            with c2:
                st.subheader(d.team_name)
                st.write(f"**Conference:** {d.conference_name}")
                st.write(f"**Division:** {d.division_name}")

        st.divider()
        st.subheader("Roster")
        roster_sql = """
            SELECT first_name || ' ' || last_name AS player, position,
                   jersey_number, shoots_catches, birth_country
            FROM players
            WHERE team_id = %s
            ORDER BY position, last_name
        """
        roster_df, rerr = run_query(roster_sql, [int(team_row.team_id)])
        if rerr:
            st.error(rerr)
        elif roster_df is not None and not roster_df.empty:
            tabs = st.tabs(["Forwards", "Defense", "Goalies"])
            with tabs[0]:
                st.dataframe(
                    roster_df[roster_df.position.isin(["C", "LW", "RW"])],
                    use_container_width=True,
                    hide_index=True,
                )
            with tabs[1]:
                st.dataframe(
                    roster_df[roster_df.position == "D"],
                    use_container_width=True,
                    hide_index=True,
                )
            with tabs[2]:
                st.dataframe(
                    roster_df[roster_df.position == "G"],
                    use_container_width=True,
                    hide_index=True,
                )
        else:
            st.info("No roster data found for this team.")

# ==========================================================================
# PLAYER SEARCH
# ==========================================================================
elif page == "Player Search":
    st.title("Player Search")

    search_term = st.text_input("Search by player name")

    if search_term:
        sql = """
            SELECT player_id, first_name || ' ' || last_name AS player_name,
                   position, headshot_url
            FROM players
            WHERE LOWER(first_name || ' ' || last_name) LIKE LOWER(%s)
            ORDER BY last_name
            LIMIT 25
        """
        df, err = run_query(sql, [f"%{search_term}%"])
        if err:
            st.error(err)
        elif df is None or df.empty:
            st.info("No players matched your search.")
        else:
            chosen = st.selectbox("Matching players", df["player_name"].tolist())
            prow = df[df["player_name"] == chosen].iloc[0]

            c1, c2 = st.columns([1, 3])
            with c1:
                if prow.headshot_url:
                    st.image(prow.headshot_url, width=160)
            with c2:
                st.subheader(chosen)
                st.write(f"**Position:** {prow.position}")

            if prow.position == "G":
                stat_sql = """
                    SELECT season, games_played, wins, losses, ot_losses,
                           save_pct, goals_against_avg, shutouts, saves
                    FROM goalie_season_stats
                    WHERE player_id = %s
                    ORDER BY season DESC
                """
            else:
                stat_sql = """
                    SELECT season, games_played, goals, assists, points,
                           plus_minus, penalty_min, shots, avg_toi
                    FROM skater_season_stats
                    WHERE player_id = %s
                    ORDER BY season DESC
                """
            stat_df, serr = run_query(stat_sql, [int(prow.player_id)])
            st.divider()
            st.subheader("Season Stats")
            if serr:
                st.error(serr)
            elif stat_df is not None and not stat_df.empty:
                st.dataframe(stat_df, use_container_width=True, hide_index=True)
                if prow.position != "G" and "points" in stat_df.columns:
                    st.bar_chart(stat_df.set_index("season")[["goals", "assists"]])
            else:
                st.info("No season stats found for this player.")
    else:
        st.caption("Start typing a name above to search the roster database.")

# ==========================================================================
# GAME RESULTS
# ==========================================================================
elif page == "Game Results":
    st.title("Game Results")

    teams_df, _ = cached_query(
        "SELECT team_id, team_name FROM teams ORDER BY team_name"
    )

    c1, c2, c3 = st.columns(3)
    with c1:
        date_range = st.date_input(
            "Date range",
            value=(
                date.today() - timedelta(days=14),
                date.today() + timedelta(days=14),
            ),
        )
    with c2:
        team_choice = st.selectbox(
            "Team",
            ["All"] + (teams_df["team_name"].tolist() if teams_df is not None else []),
        )
    with c3:
        state_choice = st.radio(
            "Game state", ["All", "Final", "Upcoming", "Live"], horizontal=True
        )

    where_clauses = []
    params = []

    if isinstance(date_range, tuple) and len(date_range) == 2:
        where_clauses.append("g.game_date BETWEEN %s AND %s")
        params.extend([date_range[0], date_range[1]])

    if team_choice != "All":
        where_clauses.append("(ht.team_name = %s OR at.team_name = %s)")
        params.extend([team_choice, team_choice])

    state_map = {"Final": "OFF", "Upcoming": "FUT", "Live": "LIVE"}
    if state_choice != "All":
        where_clauses.append("g.game_state = %s")
        params.append(state_map[state_choice])

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    sql = f"""
        SELECT g.game_date, ht.team_name AS home_team, g.home_score,
               at.team_name AS away_team, g.away_score, g.game_state, g.venue_name
        FROM games g
        JOIN teams ht ON ht.team_id = g.home_team_id
        JOIN teams at ON at.team_id = g.away_team_id
        {where_sql}
        ORDER BY g.game_date
    """
    df, err = run_query(sql, params if params else None)
    if err:
        st.error(f"Query failed: {err}")
    elif df is not None:
        if df.empty:
            st.info("No games match the selected filters.")
        else:
            st.dataframe(df, use_container_width=True, hide_index=True)

# ==========================================================================
# LEADERBOARDS
# ==========================================================================
elif page == "Leaderboards":
    st.title("Leaderboards")

    tabs = st.tabs(
        [
            "Top Scorers",
            "Most Penalty Minutes",
            "Best Save %",
            "Most Wins (Goalies)",
            "Most Wins (Teams)",
        ]
    )

    with tabs[0]:
        sql = """
            SELECT p.first_name || ' ' || p.last_name AS player, t.team_name,
                   s.goals, s.assists, s.points
            FROM skater_season_stats s
            JOIN players p ON p.player_id = s.player_id
            JOIN teams t ON t.team_id = s.team_id
            ORDER BY s.points DESC
            LIMIT 15
        """
        df, err = cached_query(sql)
        if err:
            st.error(err)
        else:
            st.dataframe(df, use_container_width=True, hide_index=True)

    with tabs[1]:
        sql = """
            SELECT p.first_name || ' ' || p.last_name AS player, t.team_name,
                   s.penalty_min
            FROM skater_season_stats s
            JOIN players p ON p.player_id = s.player_id
            JOIN teams t ON t.team_id = s.team_id
            ORDER BY s.penalty_min DESC
            LIMIT 15
        """
        df, err = cached_query(sql)
        if err:
            st.error(err)

        else:
            st.dataframe(df, use_container_width=True, hide_index=True)

    with tabs[2]:
        sql = """
            SELECT p.first_name || ' ' || p.last_name AS player, t.team_name,
                   g.save_pct, g.games_played
            FROM goalie_season_stats g
            JOIN players p ON p.player_id = g.player_id
            JOIN teams t ON t.team_id = g.team_id
            WHERE g.games_played >= 5
            ORDER BY g.save_pct DESC
            LIMIT 15
        """
        df, err = cached_query(sql)
        if err:
            st.error(err)
        else:
            st.dataframe(df, use_container_width=True, hide_index=True)

    with tabs[3]:
        sql = """
            SELECT p.first_name || ' ' || p.last_name AS player, t.team_name,
                   g.wins, g.shutouts
            FROM goalie_season_stats g
            JOIN players p ON p.player_id = g.player_id
            JOIN teams t ON t.team_id = g.team_id
            ORDER BY g.wins DESC
            LIMIT 15
        """
        df, err = cached_query(sql)
        if err:
            st.error(err)

        else:
            st.dataframe(df, use_container_width=True, hide_index=True)

    with tabs[4]:
        sql = """
            SELECT t.team_name, s.wins, s.points
            FROM standings s
            JOIN teams t ON t.team_id = s.team_id
            ORDER BY s.wins DESC
            LIMIT 15
        """
        df, err = cached_query(sql)
        if err:
            st.error(err)

        else:
            st.dataframe(df, use_container_width=True, hide_index=True)


# ==========================================================================
# SQL QUERY
# ==========================================================================
elif page == "SQL Query":
    st.title("SQL Query Explorer")

    PREBUILT_QUERIES = {
        "1. Team with most total goals (agg + ORDER BY)": """
            SELECT t.team_name, s.goals_for
            FROM standings s JOIN teams t ON t.team_id = s.team_id
            ORDER BY s.goals_for DESC LIMIT 1
        """,
        "2. Top 5 point scorers in the league (JOIN + ORDER BY)": """
            SELECT p.first_name || ' ' || p.last_name AS player, t.team_name, s.points
            FROM skater_season_stats s
            JOIN players p ON p.player_id = s.player_id
            JOIN teams t ON t.team_id = s.team_id
            ORDER BY s.points DESC LIMIT 5
        """,
        "3. Players with 20+ goals and 30+ assists (WHERE, multiple conditions)": """
            SELECT p.first_name || ' ' || p.last_name AS player, s.goals, s.assists
            FROM skater_season_stats s JOIN players p ON p.player_id = s.player_id
            WHERE s.goals > 20 AND s.assists > 30
            ORDER BY s.points DESC
        """,
        "4. Teams above league average points (subquery)": """
            SELECT t.team_name, s.points
            FROM standings s JOIN teams t ON t.team_id = s.team_id
            WHERE s.points > (SELECT AVG(points) FROM standings)
            ORDER BY s.points DESC
        """,
        "5. Divisions with average points above 90 (GROUP BY + HAVING)": """
            SELECT t.division_name, AVG(s.points) AS avg_points
            FROM standings s JOIN teams t ON t.team_id = s.team_id
            GROUP BY t.division_name
            HAVING AVG(s.points) > 90
            ORDER BY avg_points DESC
        """,
        "6. Goalies with save percentage above league average (subquery)": """
            SELECT p.first_name || ' ' || p.last_name AS player, g.save_pct
            FROM goalie_season_stats g JOIN players p ON p.player_id = g.player_id
            WHERE g.save_pct > (SELECT AVG(save_pct) FROM goalie_season_stats)
            ORDER BY g.save_pct DESC
        """,
        "7. Games count and total goals per team (agg + GROUP BY)": """
            SELECT t.team_name, COUNT(*) AS games_played, SUM(g.home_score + g.away_score) AS total_goals
            FROM games g
            JOIN teams t ON t.team_id = g.home_team_id OR t.team_id = g.away_team_id
            GROUP BY t.team_name
            ORDER BY total_goals DESC
        """,
        "8. Top penalty-minute leaders by position (JOIN + ORDER BY)": """
            SELECT p.position, p.first_name || ' ' || p.last_name AS player, s.penalty_min
            FROM skater_season_stats s JOIN players p ON p.player_id = s.player_id
            ORDER BY s.penalty_min DESC LIMIT 10
        """,
        "9. Conferences with most total wins (GROUP BY + ORDER BY)": """
            SELECT t.conference_name, SUM(s.wins) AS total_wins
            FROM standings s JOIN teams t ON t.team_id = s.team_id
            GROUP BY t.conference_name
            ORDER BY total_wins DESC
        """,
        "10. Goalies with shutouts and fewer than 10 losses (WHERE, multiple conditions)": """
            SELECT p.first_name || ' ' || p.last_name AS player, g.shutouts, g.losses
            FROM goalie_season_stats g JOIN players p ON p.player_id = g.player_id
            WHERE g.shutouts > 0 AND g.losses < 10
            ORDER BY g.shutouts DESC
        """,
    }

    choice = st.selectbox("Pre-built query", list(PREBUILT_QUERIES.keys()))
    default_sql = PREBUILT_QUERIES[choice].strip()

    query_text = st.text_area("SQL (editable)", value=default_sql, height=180)

    if st.button("Run Query", type="primary"):
        df, err = run_query(query_text)
        if err:
            st.error(f"SQL error: {err}")
        elif df is None or df.empty:
            st.info("Query ran successfully but returned no rows.")
        else:
            st.dataframe(df, use_container_width=True, hide_index=True)
            st.caption(f"{len(df)} row(s) returned")
