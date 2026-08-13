# PC Analyzer & Upgrade Advisor

**Live app:** https://pc-upgrade-advisor-7pbts5idc3mvimdepvhlg6.streamlit.app/

A Streamlit web app for beginner and intermediate PC users.

Pick your current **CPU**, **GPU**, **motherboard**, **RAM**, resolution and
main use case - the app:

0. checks **compatibility** of the selected parts and recommends a **PSU wattage**,
1. finds the part that is **holding your system back** (the bottleneck),
2. recommends a **concrete upgrade** (drop-in CPU on the same socket, a
   modern platform jump, or a GPU one tier up),
3. shows the **estimated FPS gain** of that upgrade,
4. shows a **current price** (live quote from a price-comparison site when
   reachable, otherwise an approximate reference price in EUR).

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Deploy

Push the repo to GitHub and connect it on [Streamlit Community Cloud](https://share.streamlit.io).
No secrets or environment variables are needed.

The app also supports `?embed=true` in the URL to hide the sidebar, which
makes it easy to embed in a WordPress page via an iframe.

## Files

- `app.py` - Streamlit UI
- `analyzer.py` - compatibility checks, PSU wattage, bottleneck detection + upgrade recommendations + FPS gain
- `data.py` - CPU/GPU databases, performance scores, reference prices
- `prices.py` - live price lookup (Geizhals.eu) with reference fallback

## Disclaimer

Scores and FPS numbers are estimates based on typical performance. Prices are
ballpark figures - always check your local shops before buying.
