import json
import urllib.parse
import urllib.request
import urllib.error

import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="ArbHunter NG",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------- THEME ----------
st.markdown("""
<style>
:root { --bg:#08111f; --panel:#101d31; --blue:#2583ff; --cyan:#42d7f5; }
.stApp { background: radial-gradient(circle at 85% 0%, #14294a 0, #08111f 42%); color:#edf4ff; }
[data-testid="stSidebar"] { background:#0b1729; border-right:1px solid #1d3554; }
.block-container { padding-top:2rem; max-width:1450px; }
h1,h2,h3 { letter-spacing:-.035em; }
.hero { padding:26px 28px; border:1px solid #23466e; border-radius:20px;
        background:linear-gradient(120deg,#102440,#112f53 65%,#123b61); margin-bottom:22px; }
.hero-kicker { color:#62d8ff; font-size:12px; font-weight:800; letter-spacing:.16em; }
.hero-title { font-size:34px; font-weight:850; color:#f5f9ff; margin:5px 0; }
.hero-copy { color:#b6c8df; font-size:14px; }
.metric-card { background:#101e32; border:1px solid #203957; border-radius:16px; padding:16px 18px; min-height:105px; }
.metric-label { color:#91a9c5; font-size:12px; text-transform:uppercase; letter-spacing:.08em; }
.metric-value { color:#f4f8ff; font-size:25px; font-weight:800; margin-top:7px; }
.opp-card { background:#101e32; border:1px solid #24517d; border-left:4px solid #2e9bff; border-radius:16px; padding:18px; margin:12px 0; }
.opp-title { font-size:18px; font-weight:750; color:#f5f9ff; }
.positive { color:#4ce0b1; font-weight:800; }
.small-muted { color:#94a9c2; font-size:12px; }
div.stButton > button[kind="primary"] { background:linear-gradient(90deg,#176de0,#238dfb); border:0; border-radius:10px; font-weight:750; }
[data-testid="stDataFrame"] { border:1px solid #203957; border-radius:12px; }
</style>
""", unsafe_allow_html=True)

REQUIRED = ["sport", "event", "market", "selection", "bookmaker", "odds"]

# Bookmaker feeds are selected dynamically from Dino coverage.

def api_get(path, params=None):
    key = st.secrets.get("DINO_API_KEY", "")
    if not key:
        raise RuntimeError("DINO_API_KEY is missing from Streamlit Secrets.")
    query = "?" + urllib.parse.urlencode(params or {}) if params else ""
    req = urllib.request.Request(
        "https://api.dino.markets" + path + query,
        headers={"Authorization": f"Bearer {key}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
            return payload, response.headers.get("x-requests-remaining")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Dino API error {exc.code}: {detail}") from exc

@st.cache_data(ttl=3600, show_spinner=False)
def get_leagues():
    payload, _ = api_get("/v2/leagues")
    leagues = pd.DataFrame(payload.get("leagues", []))
    if leagues.empty:
        return leagues
    if "kind" in leagues.columns:
        leagues = leagues[leagues["kind"] == "game"]
    return leagues

@st.cache_data(ttl=3600, show_spinner=False)
def get_books():
    payload, _ = api_get("/v2/books")
    return payload.get("books", [])

@st.cache_data(ttl=60, show_spinner=False)
def get_odds(league_code, market_key, book_codes):
    return api_get("/v2/odds", {
        "league": league_code,
        "markets": market_key,
        "books": book_codes,
        "limit": 5,
    })

def participant_names(event):
    participants = event.get("participants", [])
    names = {p.get("role"): p.get("name", "Unknown") for p in participants}
    return names.get("home", "Home"), names.get("away", "Away")

def to_odds_frame(payload, sport_name, market_type):
    rows = []
    for event in payload.get("events", []):
        home, away = participant_names(event)
        event_name = f"{home} vs {away}"
        for book in event.get("books", []):
            book_name = book.get("name") or book.get("key") or "Unknown bookmaker"
            for market in book.get("markets", []):
                if market.get("key") != market_type:
                    continue
                if market.get("period") != "game" or market.get("paused", False):
                    continue
                if not market.get("main", False):
                    continue
                outcomes = market.get("outcomes", [])
                if market_type == "moneyline":
                    label = "Moneyline"
                    for out in outcomes:
                        side = out.get("side")
                        price = out.get("price")
                        if side not in ("home", "away") or price is None:
                            continue
                        selection = out.get("name") or (home if side == "home" else away)
                        rows.append([sport_name,event_name,label,selection,book_name,float(price)])
                elif market_type == "moneyline_3way":
                    label = "1X2"
                    for out in outcomes:
                        side = out.get("side")
                        price = out.get("price")
                        if side not in ("home", "away", "draw") or price is None:
                            continue
                        selection = out.get("name") or side.title()
                        rows.append([sport_name,event_name,label,selection,book_name,float(price)])
                elif market_type == "total":
                    for out in outcomes:
                        side, price = out.get("side"), out.get("price")
                        point = out.get("point", market.get("line"))
                        if side not in ("over", "under") or price is None or point is None:
                            continue
                        try:
                            line = float(point)
                            odds = float(price)
                        except (TypeError, ValueError):
                            continue
                        if line.is_integer() or odds <= 1:
                            continue
                        rows.append([sport_name,event_name,f"Total {line:g}",side.title(),book_name,odds])
                elif market_type == "spread":
                    points = {o.get("side"): o.get("point") for o in outcomes}
                    home_point = points.get("home")
                    if home_point is None:
                        continue
                    try:
                        line = float(home_point)
                    except (TypeError, ValueError):
                        continue
                    if line.is_integer():
                        continue
                    for out in outcomes:
                        side, point, price = out.get("side"), out.get("point"), out.get("price")
                        if side not in ("home", "away") or point is None or price is None:
                            continue
                        try:
                            point_value, odds = float(point), float(price)
                        except (TypeError, ValueError):
                            continue
                        if odds <= 1:
                            continue
                        team = home if side == "home" else away
                        rows.append([sport_name,event_name,f"Spread home {line:+g}",f"{team} ({point_value:+g})",book_name,odds])
    return pd.DataFrame(rows, columns=REQUIRED)

def find_arbs(df, bankroll, market_type):
    found = []
    if df.empty:
        return found
    for (sport,event,market), group in df.groupby(["sport","event","market"], dropna=False):
        if market_type == "moneyline":
            # Moneyline side labels are team names; require two distinct outcomes.
            expected = 2
        elif market_type == "moneyline_3way":
            expected = 3
        else:
            expected = 2
        best = group.loc[group.groupby("selection")["odds"].idxmax()].copy()
        if best["selection"].nunique() != expected:
            continue
        inverse_sum = (1 / best["odds"]).sum()
        if inverse_sum >= 1:
            continue
        legs = []
        for _, row in best.iterrows():
            stake = bankroll * (1 / row["odds"]) / inverse_sum
            legs.append({
                "Outcome": row["selection"],
                "Bookmaker": row["bookmaker"],
                "Odds": float(row["odds"]),
                "Stake": round(float(stake), 2),
                "Return": round(float(stake * row["odds"]), 2),
            })
        found.append({
            "sport": sport, "event": event, "market": market,
            "roi": (1 / inverse_sum - 1) * 100,
            "profit": bankroll / inverse_sum - bankroll,
            "return": bankroll / inverse_sum,
            "legs": legs,
        })
    return sorted(found, key=lambda x: x["roi"], reverse=True)

def show_opportunities(opportunities):
    if not opportunities:
        st.info("No mathematical arbitrage found in this odds snapshot.")
        return
    st.success(f"{len(opportunities)} potential mathematical opportunity/opportunities found.")
    for index, item in enumerate(opportunities, 1):
        st.markdown(f"""
        <div class="opp-card">
          <div class="small-muted">OPPORTUNITY {index} · {item['sport']} · {item['market']}</div>
          <div class="opp-title">{item['event']}</div>
          <div style="display:flex;gap:34px;flex-wrap:wrap;margin-top:14px">
            <div><div class="small-muted">THEORETICAL ROI</div><div class="positive">{item['roi']:.2f}%</div></div>
            <div><div class="small-muted">THEORETICAL PROFIT</div><div class="positive">{item['profit']:,.2f}</div></div>
            <div><div class="small-muted">TOTAL RETURN</div><div style="font-weight:800">{item['return']:,.2f}</div></div>
          </div>
        </div>
        """, unsafe_allow_html=True)
        st.dataframe(pd.DataFrame(item["legs"]), use_container_width=True, hide_index=True)

# ---------- SIDEBAR ----------
with st.sidebar:
    st.markdown("## ⚡ ArbHunter NG")
    st.caption("ODDS INTELLIGENCE TERMINAL")
    page = st.radio("WORKSPACE", ["Dashboard", "Moneyline", "Over / Under", "Spread / Handicap"], label_visibility="collapsed")
    st.markdown("---")
    bankroll = st.number_input("Hypothetical bankroll", min_value=1.0, value=10000.0, step=500.0)
    st.caption("Simulation only. No bets are placed.")
    st.markdown("---")
    st.markdown('<div class="small-muted">LIVE DATA · DINO.MARKETS</div>', unsafe_allow_html=True)

st.markdown("""
<div class="hero">
  <div class="hero-kicker">SPORTS ODDS INTELLIGENCE</div>
  <div class="hero-title">ArbHunter <span style="color:#42d7f5">NG</span></div>
  <div class="hero-copy">Compare live bookmaker prices. Identify mathematical arbitrage. Model stake allocation.</div>
</div>
""", unsafe_allow_html=True)

try:
    leagues = get_leagues()
except Exception as exc:
    leagues = pd.DataFrame()
    st.error(f"Could not load competitions: {exc}")

if page == "Dashboard":
    st.subheader("Your trading workspace")
    a,b,c = st.columns(3)
    with a:
        st.markdown('<div class="metric-card"><div class="metric-label">MARKET SCANNERS</div><div class="metric-value">03</div><div class="small-muted">Moneyline · Totals · Spreads</div></div>', unsafe_allow_html=True)
    with b:
        st.markdown('<div class="metric-card"><div class="metric-label">DATA SOURCE</div><div class="metric-value">Dino</div><div class="small-muted">Live odds API connection</div></div>', unsafe_allow_html=True)
    with c:
        st.markdown(f'<div class="metric-card"><div class="metric-label">SIMULATION BANKROLL</div><div class="metric-value">{bankroll:,.0f}</div><div class="small-muted">Hypothetical amount</div></div>', unsafe_allow_html=True)
    st.markdown("### Choose a market")
    x,y,z = st.columns(3)
    with x:
        st.markdown("**⚽ Moneyline**")
        st.caption("Two-way and three-way match-winner prices.")
    with y:
        st.markdown("**📊 Over / Under**")
        st.caption("Compare matching half-point total lines.")
    with z:
        st.markdown("**🏀 Spread / Handicap**")
        st.caption("Compare matching full-game handicap lines.")
    if not leagues.empty:
        st.markdown("### Competition coverage")
        st.metric("Available competitions", len(leagues))
        show_cols = [c for c in ["sport","name","league"] if c in leagues.columns]
        st.dataframe(leagues[show_cols], use_container_width=True, hide_index=True)
    else:
        st.info("Connect a valid Dino API key in Streamlit Secrets to load competitions.")

else:
    titles = {
        "Moneyline": ("Moneyline scanner", "moneyline,moneyline_3way"),
        "Over / Under": ("Totals scanner", "total"),
        "Spread / Handicap": ("Spread & handicap scanner", "spread"),
    }
    title, _ = titles[page]
    st.subheader(title)
    if leagues.empty:
        st.warning("No competitions are available. Check the API connection and try again.")
    else:
        sport_values = sorted(leagues["sport"].dropna().astype(str).unique().tolist()) if "sport" in leagues else []
        if not sport_values:
            st.warning("The API returned no sport categories.")
        else:
            try:
                available_books = get_books()
                nigeria_books = [b for b in available_books if str(b.get("key", "")).endswith("_ng") or " nigeria" in str(b.get("name", "")).lower() or str(b.get("name", "")).lower().endswith(" ng")]
                international_books = [b for b in available_books if any(r in (b.get("regions") or []) for r in ["eu", "uk", "au", "ca", "us", "se", "fr", "fi"]) and not any(r in (b.get("regions") or []) for r in ["africa", "asia", "us_ex"])]
                nigeria_keys = sorted({b["key"] for b in nigeria_books if b.get("key")})
                international_keys = sorted({b["key"] for b in international_books if b.get("key")})
                source_mode = st.selectbox(
                    "Bookmaker coverage",
                    ["Nigeria only", "Nigeria + international", "International only"],
                    key=f"{page}_book_coverage",
                    help="International means non-African/non-Asian sportsbook feeds in Dino. It does not confirm that an operator accepts Nigerian customers or is accessible from your current country."
                )
                if source_mode == "Nigeria only":
                    selected_books = nigeria_keys
                elif source_mode == "International only":
                    selected_books = international_keys
                else:
                    selected_books = sorted(set(nigeria_keys + international_keys))
                if not selected_books:
                    st.warning("Dino did not return bookmaker codes for this coverage selection.")
            except Exception as exc:
                selected_books = []
                st.error(f"Could not load bookmaker coverage: {exc}")
            if selected_books:
                st.caption(f"Selected {len(selected_books)} bookmaker feeds.")
            chosen_sport = st.selectbox("Sport", sport_values, key=f"{page}_sport")
            options = leagues[leagues["sport"].astype(str) == chosen_sport]
            if "name" in options and "league" in options:
                names = options["name"].fillna(options["league"]).astype(str).tolist()
                codes = options["league"].astype(str).tolist()
                selected_name = st.selectbox("Competition", names, key=f"{page}_league")
                selected_code = codes[names.index(selected_name)]
                st.caption(f"Selected: {chosen_sport} / {selected_name}")
                if st.button("Scan live odds", type="primary", key=f"{page}_scan") and selected_books:
                    with st.spinner(f"Fetching {selected_name} prices..."):
                        try:
                            market_key = titles[page][1]
                            payload, credits_left = get_odds(selected_code, market_key, ",".join(selected_books))
                            all_rows = []
                            requested_keys = ["moneyline", "moneyline_3way"] if page == "Moneyline" else [market_key]
                            for key in requested_keys:
                                frame = to_odds_frame(payload, selected_name, key)
                                if not frame.empty:
                                    all_rows.append(frame)
                            odds_df = pd.concat(all_rows, ignore_index=True) if all_rows else pd.DataFrame(columns=REQUIRED)
                            if odds_df.empty:
                                st.warning("No compatible prices returned for this competition and market.")
                            else:
                                st.markdown("### Live bookmaker prices")
                                st.dataframe(odds_df, use_container_width=True, hide_index=True)
                                opportunities = []
                                if page == "Moneyline":
                                    for key in ["moneyline", "moneyline_3way"]:
                                        subset = odds_df[odds_df["market"] == ("Moneyline" if key == "moneyline" else "1X2")]
                                        opportunities.extend(find_arbs(subset, bankroll, key))
                                elif page == "Over / Under":
                                    opportunities = find_arbs(odds_df, bankroll, "total")
                                else:
                                    opportunities = find_arbs(odds_df, bankroll, "spread")
                                st.markdown("### Arbitrage analysis")
                                show_opportunities(opportunities)
                                if credits_left is not None:
                                    st.caption(f"API requests remaining: {credits_left}")
                                st.caption(f"Odds snapshot: {payload.get('as_of', 'Not provided by feed')}")
                        except Exception as exc:
                            st.error(f"Scanner error: {exc}")

st.markdown("---")
st.caption("Research and simulation only. Prices can move; markets may be incomplete, rejected, limited or settled differently. Verify identical event, period, line and rules. This tool does not place bets or bypass bookmaker eligibility, licensing or geolocation controls.")
