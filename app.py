import streamlit as st
import pandas as pd
from io import StringIO

st.set_page_config(page_title="ArbHunter NG", page_icon="📊", layout="wide")

REQUIRED = ["sport", "event", "market", "selection", "bookmaker", "odds"]
SAMPLE = pd.DataFrame([
    ["Basketball", "Lagos City vs Abuja Hoopers", "Match Winner", "Lagos City", "Bookmaker A", 2.20],
    ["Basketball", "Lagos City vs Abuja Hoopers", "Match Winner", "Abuja Hoopers", "Bookmaker B", 2.15],
    ["Football", "Example FC vs Sample United", "1X2", "Example FC", "Bookmaker A", 2.30],
    ["Football", "Example FC vs Sample United", "1X2", "Draw", "Bookmaker B", 3.60],
    ["Football", "Example FC vs Sample United", "1X2", "Sample United", "Bookmaker C", 3.80],
], columns=REQUIRED)

def scan_arbitrage(df, bankroll):
    results = []
    if df.empty:
        return results

    data = df.copy()
    data["odds"] = pd.to_numeric(data["odds"], errors="coerce")
    data = data.dropna(subset=["odds"])
    data = data[data["odds"] > 1.0]

    keys = ["sport", "event", "market"]
    for key, group in data.groupby(keys, dropna=False):
        # Best price for each outcome. A market is only evaluated from the
        # selections supplied in the feed/file; completeness cannot be inferred.
        best = group.loc[group.groupby("selection")["odds"].idxmax()]
        if best["selection"].nunique() < 2:
            continue
        inv_sum = (1 / best["odds"]).sum()
        if inv_sum >= 1:
            continue

        guaranteed_return = bankroll / inv_sum
        legs = []
        for _, row in best.iterrows():
            stake = bankroll * (1 / row["odds"]) / inv_sum
            legs.append({
                "Selection": row["selection"],
                "Bookmaker": row["bookmaker"],
                "Odds": float(row["odds"]),
                "Stake": round(float(stake), 2),
                "Return if wins": round(float(stake * row["odds"]), 2),
            })

        results.append({
            "Sport": key[0],
            "Event": key[1],
            "Market": key[2],
            "Selections detected": int(best["selection"].nunique()),
            "Arbitrage index": inv_sum,
            "Theoretical ROI %": (1 / inv_sum - 1) * 100,
            "Theoretical profit": guaranteed_return - bankroll,
            "legs": legs,
        })
    return sorted(results, key=lambda x: x["Theoretical ROI %"], reverse=True)

st.title("📊 ArbHunter NG")
st.caption("Multi-sport odds comparison and arbitrage research prototype • Nigeria-focused bookmaker labels")

st.warning(
    "Research/simulation only. This prototype does not connect to bookmaker accounts, place bets, "
    "or verify whether a market is complete or legally available to you."
)

with st.sidebar:
    st.header("Settings")
    bankroll = st.number_input("Hypothetical total stake", min_value=1.0, value=10000.0, step=100.0)
    st.caption("Use a hypothetical amount while testing. No money is handled by this app.")
    st.markdown("---")
    st.write("**Supported sport labels:** football, basketball, tennis, and any other sport supplied in your data.")

st.subheader("1. Add or import odds")
st.write(
    "Upload a CSV from a data provider you are authorised to use, or edit the demo rows below. "
    "Each outcome must refer to the same event and exactly the same market/settlement rules."
)

template = pd.DataFrame(columns=REQUIRED)
st.download_button(
    "Download CSV template",
    template.to_csv(index=False).encode("utf-8"),
    file_name="arbhunter_odds_template.csv",
    mime="text/csv",
)

uploaded = st.file_uploader("Upload odds CSV", type=["csv"])
if uploaded:
    try:
        df = pd.read_csv(uploaded)
        missing = [c for c in REQUIRED if c not in df.columns]
        if missing:
            st.error("CSV is missing required columns: " + ", ".join(missing))
            df = SAMPLE.copy()
        else:
            df = df[REQUIRED].copy()
    except Exception as exc:
        st.error(f"Could not read CSV: {exc}")
        df = SAMPLE.copy()
else:
    df = SAMPLE.copy()

edited = st.data_editor(
    df,
    num_rows="dynamic",
    use_container_width=True,
    column_config={
        "odds": st.column_config.NumberColumn("Decimal odds", min_value=1.01, step=0.01, format="%.2f")
    },
    key="odds_editor",
)

st.subheader("2. Scan")
if st.button("Find potential arbitrage", type="primary"):
    missing = [c for c in REQUIRED if c not in edited.columns]
    if missing:
        st.error("Missing columns: " + ", ".join(missing))
    elif edited.empty:
        st.info("Add odds first.")
    else:
        cleaned = edited.copy()
        for col in ["sport", "event", "market", "selection", "bookmaker"]:
            cleaned[col] = cleaned[col].fillna("").astype(str).str.strip()
        cleaned["odds"] = pd.to_numeric(cleaned["odds"], errors="coerce")
        cleaned = cleaned[
            (cleaned["sport"] != "") & (cleaned["event"] != "") &
            (cleaned["market"] != "") & (cleaned["selection"] != "") &
            (cleaned["bookmaker"] != "") & cleaned["odds"].notna()
        ]
        opportunities = scan_arbitrage(cleaned, bankroll)
        if not opportunities:
            st.info("No arbitrage found in the supplied rows. This does not prove that no opportunity exists elsewhere.")
        else:
            st.success(f"Found {len(opportunities)} potential mathematical arbitrage opportunity/ies in the supplied data.")
            summary = pd.DataFrame([{
                "Sport": x["Sport"],
                "Event": x["Event"],
                "Market": x["Market"],
                "Selections": x["Selections detected"],
                "Arb index": round(x["Arbitrage index"], 5),
                "Theoretical ROI": f'{x["Theoretical ROI %"]:.2f}%',
                "Theoretical profit": round(x["Theoretical profit"], 2),
            } for x in opportunities])
            st.dataframe(summary, use_container_width=True, hide_index=True)

            for i, opp in enumerate(opportunities, start=1):
                with st.expander(f'{i}. {opp["Sport"]}: {opp["Event"]} — {opp["Theoretical ROI %"]:.2f}% theoretical ROI'):
                    st.write(f'Market: **{opp["Market"]}**')
                    st.dataframe(pd.DataFrame(opp["legs"]), use_container_width=True, hide_index=True)
                    st.caption(
                        "The calculation assumes all listed outcomes are exhaustive and mutually exclusive, "
                        "all prices remain available, all stakes are accepted, and all bookmakers settle the "
                        "market identically. Verify these assumptions independently."
                    )

st.markdown("---")
st.subheader("How the scanner works")
st.markdown(
    """
    - Groups prices by sport, event, and market.
    - Finds the highest supplied odds for each selection.
    - Calculates `sum(1 / odds)` across the selections.
    - Flags a mathematical arbitrage only when that sum is below 1.
    - Allocates a hypothetical stake so each outcome has approximately the same return.
    """
)
st.error(
    "Important limitation: the app cannot know whether you supplied every possible outcome. "
    "For example, a football 1X2 market needs Home, Draw, and Away. Missing an outcome can create a false signal."
)
st.caption("Version 0.1 • No scraping, account login, geolocation bypass, or automated betting.")
# ==========================================
# DINOMARKETS LIVE API INTEGRATION
# ==========================================

import json
import urllib.request
import urllib.error
import urllib.parse


@st.cache_data(ttl=60)
def fetch_dino_nba(api_key):
    url = "https://api.dino.markets/v2/odds"

    params = {
        "league": "nba",
        "markets": "moneyline",
        "limit": "5"
    }

    full_url = url + "?" + urllib.parse.urlencode(params)

    request = urllib.request.Request(
        full_url,
        headers={
            "Authorization": f"Bearer {api_key}"
        }
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))
            remaining = response.headers.get("x-requests-remaining")
            return result, remaining

    except urllib.error.HTTPError as error:
        message = error.read().decode("utf-8")
        raise Exception(f"API error {error.code}: {message}")

    except Exception as error:
        raise Exception(f"Connection error: {error}")


def convert_dino_odds(data):
    rows = []

    for event in data.get("events", []):
        participants = {
            p["role"]: p["name"]
            for p in event.get("participants", [])
        }

        home = participants.get("home", "Home")
        away = participants.get("away", "Away")

        event_name = f"{home} vs {away}"

        for book in event.get("books", []):
            for market in book.get("markets", []):

                if market.get("key") != "moneyline":
                    continue

                if market.get("period") != "game":
                    continue

                if market.get("paused"):
                    continue

                if not market.get("main", False):
                    continue

                for outcome in market.get("outcomes", []):
                    price = outcome.get("price")

                    if price is None:
                        continue

                    rows.append({
                        "sport": event.get("sport", "basketball"),
                        "event": event_name,
                        "market": "NBA Moneyline",
                        "selection": outcome.get("name"),
                        "bookmaker": book.get("name"),
                        "odds": float(price)
                    })

    return pd.DataFrame(rows, columns=REQUIRED)


st.markdown("---")

st.header("🌍 Live Odds Scanner")

st.caption(
    "Powered by Dino.markets API. "
    "Currently testing NBA moneyline markets."
)

if st.button("Fetch Live NBA Odds", type="primary"):

    api_key = st.secrets.get("DINO_API_KEY", "")

    if not api_key:
        st.error("Dino API key missing. Check Streamlit Secrets.")

    else:
        with st.spinner("Fetching live NBA odds..."):

            try:
                api_data, credits_left = fetch_dino_nba(api_key)

                live_df = convert_dino_odds(api_data)

                if live_df.empty:
                    st.warning(
                        "No NBA moneyline prices are currently available."
                    )

                else:
                    st.success(
                        f"Retrieved {len(live_df)} bookmaker prices."
                    )

                    st.write("### Live bookmaker odds")

                    st.dataframe(
                        live_df,
                        use_container_width=True,
                        hide_index=True
                    )

                    if credits_left is not None:
                        st.info(
                            f"API credits remaining: {credits_left}"
                        )

                    live_opportunities = scan_arbitrage(
                        live_df,
                        bankroll
                    )

                    st.write("### Arbitrage results")

                    if not live_opportunities:
                        st.info(
                            "No mathematical arbitrage detected "
                            "in the retrieved NBA prices."
                        )

                    else:
                        st.success(
                            f"Found {len(live_opportunities)} "
                            "potential arbitrage opportunities!"
                        )

                        for i, opportunity in enumerate(
                            live_opportunities,
                            start=1
                        ):

                            st.subheader(
                                f"{i}. {opportunity['Event']}"
                            )

                            st.metric(
                                "Theoretical ROI",
                                f"{opportunity['Theoretical ROI %']:.2f}%"
                            )

                            st.metric(
                                "Theoretical profit",
                                f"{opportunity['Theoretical profit']:.2f}"
                            )

                            st.dataframe(
                                pd.DataFrame(opportunity["legs"]),
                                use_container_width=True,
                                hide_index=True
                            )

                    st.caption(
                        f"Odds snapshot: {api_data.get('as_of', 'Unknown')}"
                    )

                    st.warning(
                        "Research only. Verify market rules, price freshness, "
                        "account eligibility and actual stake acceptance. "
                        "A mathematical opportunity is not guaranteed profit."
                    )

            except Exception as error:
                st.error(str(error))
# ==========================================
# PREMIER LEAGUE LIVE ODDS INTEGRATION
# ==========================================

@st.cache_data(ttl=60)
def fetch_dino_epl(api_key):
    url = "https://api.dino.markets/v2/odds"

    params = {
        "league": "epl",
        "markets": "moneyline_3way",
        "limit": "5"
    }

    full_url = url + "?" + urllib.parse.urlencode(params)

    request = urllib.request.Request(
        full_url,
        headers={
            "Authorization": f"Bearer {api_key}"
        }
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))
            return result

    except urllib.error.HTTPError as error:
        message = error.read().decode("utf-8")
        raise Exception(f"API error {error.code}: {message}")


def convert_epl_odds(data):
    rows = []

    for event in data.get("events", []):

        participants = {
            p["role"]: p["name"]
            for p in event.get("participants", [])
        }

        home = participants.get("home", "Home")
        away = participants.get("away", "Away")

        event_name = f"{home} vs {away}"

        for book in event.get("books", []):

            for market in book.get("markets", []):

                if market.get("key") != "moneyline_3way":
                    continue

                if market.get("period") != "game":
                    continue

                if market.get("paused"):
                    continue

                if not market.get("main", False):
                    continue

                for outcome in market.get("outcomes", []):

                    price = outcome.get("price")

                    if price is None:
                        continue

                    rows.append({
                        "sport": "Football",
                        "event": event_name,
                        "market": "EPL 1X2",
                        "selection": outcome.get("name"),
                        "bookmaker": book.get("name"),
                        "odds": float(price)
                    })

    return pd.DataFrame(rows, columns=REQUIRED)


st.markdown("---")

st.header("⚽ Premier League Live Scanner")

st.caption("Live English Premier League odds powered by Dino.markets.")

if st.button("Fetch Live EPL Odds", type="primary"):

    api_key = st.secrets.get("DINO_API_KEY", "")

    if not api_key:
        st.error("Dino API key missing.")

    else:
        with st.spinner("Fetching Premier League odds..."):

            try:
                api_data = fetch_dino_epl(api_key)

                football_df = convert_epl_odds(api_data)

                if football_df.empty:
                    st.warning("No Premier League odds currently available.")

                else:
                    st.success(
                        f"Retrieved {len(football_df)} bookmaker prices."
                    )

                    st.write("### Live Football Odds")

                    st.dataframe(
                        football_df,
                        use_container_width=True,
                        hide_index=True
                    )

                    football_opportunities = scan_arbitrage(
                        football_df,
                        bankroll
                    )

                    st.write("### Football Arbitrage Results")

                    if not football_opportunities:
                        st.info("No mathematical arbitrage detected.")

                    else:
                        st.success(
                            f"Found {len(football_opportunities)} "
                            "potential opportunities!"
                        )

                        for i, opportunity in enumerate(
                            football_opportunities,
                            start=1
                        ):

                            st.subheader(
                                f"{i}. {opportunity['Event']}"
                            )

                            st.metric(
                                "Theoretical ROI",
                                f"{opportunity['Theoretical ROI %']:.2f}%"
                            )

                            st.metric(
                                "Theoretical profit",
                                f"{opportunity['Theoretical profit']:.2f}"
                            )

                            st.dataframe(
                                pd.DataFrame(opportunity["legs"]),
                                use_container_width=True,
                                hide_index=True
                            )

                    st.caption(
                        f"Odds snapshot: {api_data.get('as_of', 'Unknown')}"
                    )

                    st.warning(
                        "Research only. Verify all three outcomes, "
                        "market rules, bookmaker eligibility and price availability."
                    )

            except Exception as error:
                st.error(str(error))
# ==========================================
# EUROPEAN FOOTBALL LEAGUES
# ==========================================

EUROPEAN_LEAGUES = {
    "La Liga": "spain_la_liga",
    "Serie A": "italy_serie_a",
    "Bundesliga": "germany_bundesliga",
    "Ligue 1": "france_ligue_one",
    "Champions League": "uefa_champs_league",
}


@st.cache_data(ttl=60)
def fetch_european_football(api_key, league_code):

    url = "https://api.dino.markets/v2/odds"

    params = {
        "league": league_code,
        "markets": "moneyline_3way",
        "limit": "3"
    }

    full_url = url + "?" + urllib.parse.urlencode(params)

    request = urllib.request.Request(
        full_url,
        headers={
            "Authorization": f"Bearer {api_key}"
        }
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))

    except urllib.error.HTTPError as error:
        message = error.read().decode("utf-8")
        raise Exception(f"API error {error.code}: {message}")


def convert_european_odds(data, league_name):

    rows = []

    for event in data.get("events", []):

        participants = {
            p["role"]: p["name"]
            for p in event.get("participants", [])
        }

        home = participants.get("home", "Home")
        away = participants.get("away", "Away")

        event_name = f"{league_name}: {home} vs {away}"

        for book in event.get("books", []):

            for market in book.get("markets", []):

                if market.get("key") != "moneyline_3way":
                    continue

                if market.get("period") != "game":
                    continue

                if market.get("paused"):
                    continue

                if not market.get("main", False):
                    continue

                for outcome in market.get("outcomes", []):

                    price = outcome.get("price")

                    if price is None:
                        continue

                    rows.append({
                        "sport": "Football",
                        "event": event_name,
                        "market": "1X2",
                        "selection": outcome.get("name"),
                        "bookmaker": book.get("name"),
                        "odds": float(price)
                    })

    return pd.DataFrame(rows, columns=REQUIRED)


def keep_complete_three_way_markets(df):

    valid_groups = []

    for _, group in df.groupby(
        ["sport", "event", "market"],
        dropna=False
    ):

        selections = group["selection"].astype(str).str.strip()

        has_draw = selections.str.lower().eq("draw").any()

        if selections.nunique() == 3 and has_draw:
            valid_groups.append(group)

    if not valid_groups:
        return pd.DataFrame(columns=REQUIRED)

    return pd.concat(valid_groups, ignore_index=True)


st.markdown("---")

st.header("🌍 European Football Scanner")

st.caption(
    "La Liga • Serie A • Bundesliga • Ligue 1 • Champions League"
)

if st.button("Fetch European Football Odds", type="primary"):

    api_key = st.secrets.get("DINO_API_KEY", "")

    if not api_key:

        st.error("Dino API key missing.")

    else:

        all_european_rows = []
        errors = []

        with st.spinner("Fetching European football odds..."):

            for league_name, league_code in EUROPEAN_LEAGUES.items():

                try:

                    api_data = fetch_european_football(
                        api_key,
                        league_code
                    )

                    league_df = convert_european_odds(
                        api_data,
                        league_name
                    )

                    all_european_rows.append(league_df)

                except Exception as error:

                    errors.append(
                        f"{league_name}: {error}"
                    )

        if all_european_rows:

            european_df = pd.concat(
                all_european_rows,
                ignore_index=True
            )

        else:

            european_df = pd.DataFrame(columns=REQUIRED)

        if not european_df.empty:

            st.success(
                f"Retrieved {len(european_df)} bookmaker prices."
            )

            st.subheader("European Football Odds")

            st.dataframe(
                european_df,
                use_container_width=True,
                hide_index=True
            )

            complete_df = keep_complete_three_way_markets(
                european_df
            )

            if complete_df.empty:

                st.warning(
                    "No complete three-outcome markets were found."
                )

            else:

                opportunities = scan_arbitrage(
                    complete_df,
                    bankroll
                )

                st.subheader("European Football Arbitrage")

                if not opportunities:

                    st.info(
                        "No mathematical arbitrage detected "
                        "in the complete markets."
                    )

                else:

                    st.success(
                        f"Found {len(opportunities)} "
                        "potential mathematical opportunities!"
                    )

                    for i, opportunity in enumerate(
                        opportunities,
                        start=1
                    ):

                        st.subheader(
                            f"{i}. {opportunity['Event']}"
                        )

                        st.metric(
                            "Theoretical ROI",
                            f"{opportunity['Theoretical ROI %']:.2f}%"
                        )

                        st.metric(
                            "Theoretical profit",
                            f"{opportunity['Theoretical profit']:.2f}"
                        )

                        st.dataframe(
                            pd.DataFrame(opportunity["legs"]),
                            use_container_width=True,
                            hide_index=True
                        )

        else:

            st.warning(
                "No European football odds were returned."
            )

        if errors:

            with st.expander("League request errors"):

                for error in errors:
                    st.error(error)

        st.warning(
            "Research only. Verify all three outcomes, "
            "market settlement rules, bookmaker eligibility "
            "and actual price availability."
        )
# ==========================================
# DYNAMIC LEAGUE DISCOVERY
# ==========================================

@st.cache_data(ttl=3600)
def fetch_available_leagues(api_key):

    url = "https://api.dino.markets/v2/leagues"

    request = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {api_key}"
        }
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.loads(response.read().decode("utf-8"))

        return pd.DataFrame(data.get("leagues", []))

    except Exception as error:
        raise Exception(f"League discovery error: {error}")


st.markdown("---")
st.header("🌍 Dynamic Sports & League Discovery")

api_key = st.secrets.get("DINO_API_KEY", "")

if api_key:

    try:

        leagues_df = fetch_available_leagues(api_key)

        if not leagues_df.empty:

            game_leagues = leagues_df[
                leagues_df["kind"] == "game"
            ].copy()

            sports = sorted(game_leagues["sport"].unique())

            selected_sport = st.selectbox(
                "Choose a sport",
                sports,
                key="dynamic_sport"
            )

            filtered_leagues = game_leagues[
                game_leagues["sport"] == selected_sport
            ]

            selected_league = st.selectbox(
                "Choose a competition",
                filtered_leagues["name"].tolist(),
                key="dynamic_league"
            )

            selected_code = filtered_leagues.loc[
                filtered_leagues["name"] == selected_league,
                "league"
            ].iloc[0]

            st.success("Competition found in Dino's live league directory.")

            st.write("**Selected competition:**", selected_league)
            st.write("**API league code:**", selected_code)

            with st.expander("View all available competitions"):

                st.dataframe(
                    game_leagues[
                        ["name", "sport", "league"]
                    ],
                    use_container_width=True,
                    hide_index=True
                )

            st.caption(
                f"{len(game_leagues)} game competitions currently listed."
            )

    except Exception as error:

        st.error(str(error))

else:

    st.error("Dino API key missing. Check Streamlit Secrets.")
# ==========================================
# UNIVERSAL MULTI-SPORT ARBITRAGE SCANNER
# ==========================================

def convert_universal_odds(data, league_name):

    rows = []

    for event in data.get("events", []):

        participants = {
            p["role"]: p["name"]
            for p in event.get("participants", [])
        }

        home = participants.get("home", "Home")
        away = participants.get("away", "Away")

        event_name = (
            f"{league_name}: {home} vs {away}"
        )

        for book in event.get("books", []):

            for market in book.get("markets", []):

                market_key = market.get("key")

                if market_key not in [
                    "moneyline",
                    "moneyline_3way"
                ]:
                    continue

                if market.get("period") != "game":
                    continue

                if market.get("paused"):
                    continue

                if not market.get("main", False):
                    continue

                for outcome in market.get("outcomes", []):

                    price = outcome.get("price")
                    side = outcome.get("side")

                    if price is None or side is None:
                        continue

                    if side not in [
                        "home",
                        "away",
                        "draw"
                    ]:
                        continue

                    rows.append({
                        "sport": event.get("sport", "Unknown"),
                        "event": event_name,
                        "market": market_key,
                        "selection": f"{side}: {outcome.get('name')}",
                        "bookmaker": book.get("name"),
                        "odds": float(price)
                    })

    return pd.DataFrame(rows, columns=REQUIRED)


def validate_universal_markets(df):

    valid_groups = []

    for _, group in df.groupby(
        ["sport", "event", "market"],
        dropna=False
    ):

        sides = set(
            group["selection"]
            .astype(str)
            .str.split(":")
            .str[0]
        )

        market = group["market"].iloc[0]

        if market == "moneyline":
            expected = {"home", "away"}

        elif market == "moneyline_3way":
            expected = {"home", "away", "draw"}

        else:
            continue

        if sides == expected:
            valid_groups.append(group)

    if not valid_groups:
        return pd.DataFrame(columns=REQUIRED)

    return pd.concat(
        valid_groups,
        ignore_index=True
    )


@st.cache_data(ttl=60)
def fetch_universal_odds(api_key, league_code):

    url = "https://api.dino.markets/v2/odds"

    params = {
        "league": league_code,
        "markets": "moneyline,moneyline_3way",
        "limit": "5"
    }

    full_url = url + "?" + urllib.parse.urlencode(params)

    request = urllib.request.Request(
        full_url,
        headers={
            "Authorization": f"Bearer {api_key}"
        }
    )

    try:

        with urllib.request.urlopen(
            request,
            timeout=30
        ) as response:

            result = json.loads(
                response.read().decode("utf-8")
            )

            remaining = response.headers.get(
                "x-requests-remaining"
            )

            return result, remaining

    except urllib.error.HTTPError as error:

        message = error.read().decode("utf-8")

        raise Exception(
            f"API error {error.code}: {message}"
        )


st.markdown("---")

st.header("🚀 Universal Multi-Sport Arbitrage Scanner")

st.caption(
    "Select any supported sport and competition "
    "to retrieve live bookmaker odds."
)

api_key = st.secrets.get("DINO_API_KEY", "")

if api_key:

    try:

        available = fetch_available_leagues(api_key)

        game_leagues = available[
            available["kind"] == "game"
        ].copy()

        sports = sorted(
            game_leagues["sport"].unique()
        )

        selected_sport = st.selectbox(
            "Select sport",
            sports,
            key="universal_sport"
        )

        sport_leagues = game_leagues[
            game_leagues["sport"] == selected_sport
        ]

        selected_name = st.selectbox(
            "Select competition",
            sport_leagues["name"].tolist(),
            key="universal_league"
        )

        selected_code = sport_leagues.loc[
            sport_leagues["name"] == selected_name,
            "league"
        ].iloc[0]

        st.write(
            f"Selected competition: **{selected_name}**"
        )

        if st.button(
            "🔍 Scan Selected Competition",
            type="primary"
        ):

            with st.spinner(
                f"Fetching {selected_name} odds..."
            ):

                api_data, credits_left = fetch_universal_odds(
                    api_key,
                    selected_code
                )

                raw_df = convert_universal_odds(
                    api_data,
                    selected_name
                )

                if raw_df.empty:

                    st.warning(
                        "No supported moneyline odds "
                        "are currently available."
                    )

                else:

                    st.success(
                        f"Retrieved {len(raw_df)} bookmaker prices."
                    )

                    st.subheader("Live Bookmaker Odds")

                    st.dataframe(
                        raw_df,
                        use_container_width=True,
                        hide_index=True
                    )

                    complete_df = validate_universal_markets(
                        raw_df
                    )

                    st.subheader("Arbitrage Opportunities")

                    if complete_df.empty:

                        st.info(
                            "No complete moneyline markets "
                            "were available for calculation."
                        )

                    else:

                        opportunities = scan_arbitrage(
                            complete_df,
                            bankroll
                        )

                        if not opportunities:

                            st.info(
                                "No mathematical arbitrage "
                                "detected in these markets."
                            )

                        else:

                            st.success(
                                f"Found {len(opportunities)} "
                                "potential mathematical opportunities!"
                            )

                            for i, opportunity in enumerate(
                                opportunities,
                                start=1
                            ):

                                st.subheader(
                                    f"{i}. {opportunity['Event']}"
                                )

                                st.metric(
                                    "Theoretical ROI",
                                    f"{opportunity['Theoretical ROI %']:.2f}%"
                                )

                                st.metric(
                                    "Theoretical Profit",
                                    f"{opportunity['Theoretical profit']:.2f}"
                                )

                                st.dataframe(
                                    pd.DataFrame(
                                        opportunity["legs"]
                                    ),
                                    use_container_width=True,
                                    hide_index=True
                                )

                    if credits_left is not None:

                        st.info(
                            f"API credits remaining: {credits_left}"
                        )

                    st.caption(
                        f"Odds snapshot: "
                        f"{api_data.get('as_of', 'Unknown')}"
                    )

                    st.warning(
                        "Research only. Verify market settlement, "
                        "price freshness, bookmaker eligibility "
                        "and actual stake acceptance."
                    )

    except Exception as error:

        st.error(str(error))

else:

    st.error(
        "Dino API key missing. Check Streamlit Secrets."
    )
# ==========================================
# OVER/UNDER ARBITRAGE SCANNER
# ==========================================

@st.cache_data(ttl=60)
def fetch_total_odds(api_key, league_code):

    url = "https://api.dino.markets/v2/odds"

    params = {
        "league": league_code,
        "markets": "total",
        "limit": "5"
    }

    full_url = url + "?" + urllib.parse.urlencode(params)

    request = urllib.request.Request(
        full_url,
        headers={
            "Authorization": f"Bearer {api_key}"
        }
    )

    try:
        with urllib.request.urlopen(
            request,
            timeout=30
        ) as response:

            data = json.loads(
                response.read().decode("utf-8")
            )

            return data

    except urllib.error.HTTPError as error:

        message = error.read().decode("utf-8")

        raise Exception(
            f"API error {error.code}: {message}"
        )


def convert_total_odds(data, league_name):

    rows = []

    for event in data.get("events", []):

        home = event.get("home", {}).get(
            "name", "Home"
        )

        away = event.get("away", {}).get(
            "name", "Away"
        )

        event_name = f"{league_name}: {home} vs {away}"

        for book in event.get("books", []):

            for market in book.get("markets", []):

                if market.get("key") != "total":
                    continue

                if market.get("period") != "game":
                    continue

                if market.get("paused"):
                    continue

                if not market.get("main", False):
                    continue

                line = market.get("line")

                if line is None:
                    continue

                try:
                    line_value = float(line)
                except (TypeError, ValueError):
                    continue

                # Exclude whole-number lines because
                # they can produce push/refund outcomes.
                if line_value.is_integer():
                    continue

                for outcome in market.get("outcomes", []):

                    side = outcome.get("side")
                    price = outcome.get("price")

                    if side not in ["over", "under"]:
                        continue

                    if price is None:
                        continue

                    rows.append({
                        "sport": event.get("sport", "Unknown"),
                        "event": event_name,
                        "market": f"total_game_{line_value}",
                        "selection": side.title(),
                        "bookmaker": book.get("name"),
                        "odds": float(price)
                    })

    return pd.DataFrame(rows, columns=REQUIRED)


def validate_total_markets(df):

    valid_groups = []

    for _, group in df.groupby(
        ["sport", "event", "market"],
        dropna=False
    ):

        selections = set(group["selection"])

        if selections == {"Over", "Under"}:
            valid_groups.append(group)

    if not valid_groups:
        return pd.DataFrame(columns=REQUIRED)

    return pd.concat(
        valid_groups,
        ignore_index=True
    )


st.markdown("---")

st.header("📊 Over/Under Arbitrage Scanner")

st.caption(
    "Compare bookmaker prices for identical total lines."
)

if api_key:

    if st.button(
        "🔍 Scan Over/Under Markets",
        type="primary"
    ):

        try:

            with st.spinner("Fetching total odds..."):

                total_data = fetch_total_odds(
                    api_key,
                    selected_code
                )

                total_df = convert_total_odds(
                    total_data,
                    selected_name
                )

            if total_df.empty:

                st.warning(
                    "No eligible half-point Over/Under "
                    "markets are currently available."
                )

            else:

                st.success(
                    f"Retrieved {len(total_df)} total prices."
                )

                st.subheader("Available Over/Under Odds")

                st.dataframe(
                    total_df,
                    use_container_width=True,
                    hide_index=True
                )

                valid_totals = validate_total_markets(
                    total_df
                )

                st.subheader("Over/Under Arbitrage Opportunities")

                if valid_totals.empty:

                    st.info(
                        "No complete matching Over/Under markets found."
                    )

                else:

                    total_opportunities = scan_arbitrage(
                        valid_totals,
                        bankroll
                    )

                    if not total_opportunities:

                        st.info(
                            "No mathematical Over/Under "
                            "arbitrage detected."
                        )

                    else:

                        st.success(
                            f"Found {len(total_opportunities)} "
                            "potential opportunities!"
                        )

                        for i, opportunity in enumerate(
                            total_opportunities,
                            start=1
                        ):

                            st.subheader(
                                f"{i}. {opportunity['Event']}"
                            )

                            st.metric(
                                "Theoretical ROI",
                                f"{opportunity['Theoretical ROI %']:.2f}%"
                            )

                            st.metric(
                                "Theoretical Profit",
                                f"{opportunity['Theoretical profit']:.2f}"
                            )

                            st.dataframe(
                                pd.DataFrame(
                                    opportunity["legs"]
                                ),
                                use_container_width=True,
                                hide_index=True
                            )

                st.caption(
                    f"Odds snapshot: "
                    f"{total_data.get('as_of', 'Unknown')}"
                )

                st.warning(
                    "Research only. Prices must refer to the "
                    "same total line and settlement period."
                )

        except Exception as error:

            st.error(str(error))

else:

    st.error("Dino API key missing.")
# ==========================================
# SPREAD / HANDICAP ARBITRAGE SCANNER
# ==========================================

def fetch_spread_odds(api_key, league_code):
    params = urllib.parse.urlencode({
        "league": league_code,
        "markets": "spread",
        "limit": 5
    })

    url = f"https://api.dino.markets/v2/odds?{params}"

    request = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {api_key}"}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def convert_spread_odds(data, league_name):
    rows = []

    for event in data.get("events", []):
        home = event.get("home") or {}
        away = event.get("away") or {}

        home_name = home.get("name", "Home")
        away_name = away.get("name", "Away")

        event_name = f"{home_name} vs {away_name}"

        for book in event.get("books", []):
            bookmaker = book.get("name", book.get("key", "Unknown"))

            for market in book.get("markets", []):

                if market.get("key") != "spread":
                    continue

                if market.get("period") != "game":
                    continue

                if market.get("paused", False):
                    continue

                if not market.get("main", False):
                    continue

                line = market.get("line")

                if line is None:
                    continue

                try:
                    line_value = float(line)
                except (TypeError, ValueError):
                    continue

                # Exclude whole-number lines because they can push.
                if line_value.is_integer():
                    continue

                for outcome in market.get("outcomes", []):
                    side = outcome.get("side")
                    point = outcome.get("point")
                    price = outcome.get("price")

                    if side not in ["home", "away"]:
                        continue

                    if point is None or price is None:
                        continue

                    try:
                        odds = float(price)
                        point_value = float(point)
                    except (TypeError, ValueError):
                        continue

                    if odds <= 1.0:
                        continue

                    team = home_name if side == "home" else away_name

                    rows.append({
                        "sport": league_name,
                        "event": event_name,
                        "market": f"Spread | Home line {line_value}",
                        "selection": f"{side}: {team} ({point_value:+g})",
                        "bookmaker": bookmaker,
                        "odds": odds
                    })

    return pd.DataFrame(
        rows,
        columns=[
            "sport",
            "event",
            "market",
            "selection",
            "bookmaker",
            "odds"
        ]
    )


# ==========================================
# SPREAD SCANNER INTERFACE
# ==========================================

st.divider()

st.header("🏀 Spread / Handicap Arbitrage Scanner")

st.caption(
    "Scans full-game main handicap lines for the competition "
    "selected in the Universal Scanner."
)

if st.button("Fetch Live Spread Odds"):

    try:
        spread_data = fetch_spread_odds(
            api_key,
            selected_code
        )

        spread_df = convert_spread_odds(
            spread_data,
            selected_name
        )

        if spread_df.empty:

            st.warning(
                "No compatible spread odds found for this competition."
            )

        else:

            st.success(
                f"Retrieved {len(spread_df)} spread prices."
            )

            st.dataframe(
                spread_df,
                use_container_width=True
            )

            st.subheader("Spread Arbitrage Results")

            spread_results = scan_arbitrage(
                spread_df,
                bankroll
            )

            if spread_results:

                for result in spread_results:
                    st.write(result)

            else:

                st.info(
                    "No spread arbitrage opportunities found."
                )

    except Exception as e:

        st.error(f"Spread scanner error: {e}")

st.caption(
    "Only identical events and handicap lines should be compared. "
    "Whole-number lines are excluded because they can push. "
    "Always verify bookmaker settlement rules."
)
