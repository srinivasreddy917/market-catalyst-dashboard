# Market Catalyst Dashboard
Free-tier research application for Robinhood users. No account credentials or trading permissions required.

## Local setup
Install Python 3.11 or 3.12. In a terminal in this folder:

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m streamlit run app.py
```
Open http://localhost:8501 if the browser does not open automatically.

## Publish a permanent URL
1. Sign in at https://github.com and create a repository named market-catalyst-dashboard.
2. Upload app.py, requirements.txt, README.md and .streamlit/config.toml (preserve the directory). Do not upload .venv or credentials.
3. Sign in at https://share.streamlit.io using GitHub, choose Create app and select your repository and branch (usually main).
4. Set the main file path to app.py; select Python 3.11 or 3.12 if offered. Deploy.
5. Copy the assigned streamlit.app URL and bookmark it. Set visibility in the hosting settings if available; public apps are accessible to others.

## Refresh behavior
A Streamlit fragment reruns every 30 minutes while the browser session is active. Cached requests expire after 30 minutes. Refresh now clears the cache. Closed tabs, sleeping devices and free-host hibernation stop scheduled refresh; reopening triggers a new render. This is not a background scheduler or push-alert service.

## Coverage and limitations
Yahoo Finance via yfinance supplies daily adjusted bars, intraday bars, estimated earnings dates, selected-symbol headlines and options chains. This unofficial feed may be delayed, rate limited, unavailable or subject to usage restrictions. Check provider terms before deploying publicly. The economic calendar is a third-party current-week feed; the 7/30-day filter cannot retrieve missing future weeks. Official calendar links are included for manual verification. No guaranteed 30-day calendar, historical event-specific backtests, Greeks beyond IV, verified news alerts, or Robinhood live quotes. Options screening uses the selected symbol and expiration, ask-based debit, near-ATM strikes and a $1000 default ceiling before fees. The displayed last-trade timestamp is not a quote timestamp. Verify all data and execution costs in Robinhood. No trades are executed. All options premium can be lost. Technical indicators are derived from available bars, including possibly incomplete current bars. The app is not a financial recommendation service.

## Validation
Python syntax was checked; live network feeds and deployment were not tested in the creation environment. Run locally first and check the displayed source timestamps, calendar coverage, and options against your broker.
