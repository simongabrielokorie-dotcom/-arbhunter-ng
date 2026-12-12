# ArbHunter NG — prototype v0.1

A multi-sport odds comparison and arbitrage research dashboard.

## Run it
1. Install Python 3.10+.
2. Open a terminal in this folder.
3. Run: `pip install -r requirements.txt`
4. Run: `streamlit run app.py`
5. Open the local address Streamlit prints.

## Data format
CSV columns:
`sport,event,market,selection,bookmaker,odds`

Example:
`Football,Team A vs Team B,1X2,Team A,Bookmaker A,2.30`

Use data you are authorised to access. This app intentionally does not scrape bookmaker websites,
bypass regional restrictions, log into betting accounts, or place bets.

## Important
The result is only a mathematical signal based on the rows supplied. The app cannot verify:
- whether all outcomes are included;
- whether markets have identical settlement rules;
- whether the odds are current or accepted;
- whether a bookmaker account is available to you;
- whether using a particular operator is lawful where you are.

Never treat the displayed theoretical profit as guaranteed real-world income.
