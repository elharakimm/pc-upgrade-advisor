"""PC Analyzer & Upgrade Advisor - Streamlit app.

Pick your components and how you play: the app checks compatibility and
balance, recommends a PSU wattage, finds the part that holds your system
back and suggests a concrete upgrade with an estimated FPS gain and a
current price.
"""

import pandas as pd
import streamlit as st

from analyzer import BUDGET_TARGETS, recommend, check_compatibility, psu_wattage
from data import CPUS, GPUS, MOTHERBOARDS, RAM_KITS, RESOLUTIONS, USE_CASES
from prices import get_price

st.set_page_config(
    page_title="PC Analyzer & Upgrade Advisor",
    page_icon=":rocket:",
    layout="wide",
)

EMBED = st.query_params.get("embed", "false") == "true"

st.title(":rocket: PC Analyzer & Upgrade Advisor")
st.caption(
    "Pick your current parts and how you play. The app checks compatibility, "
    "finds your weakest link and suggests a concrete upgrade with an estimated "
    "FPS gain and a current price."
)

if not EMBED:
    with st.sidebar:
        st.header("Your build")
else:
    st.subheader("Your build")

cpu_name = st.selectbox("**CPU (Processor)**", options=list(CPUS.keys()), key="cpu")
gpu_name = st.selectbox("**GPU (Graphics Card)**", options=list(GPUS.keys()), key="gpu")
mb_name = st.selectbox("**Motherboard**", options=list(MOTHERBOARDS.keys()), key="mb")
ram_name = st.selectbox("**RAM Kit**", options=list(RAM_KITS.keys()), key="ram")

col1, col2, col3 = st.columns(3)
with col1:
    resolution = st.selectbox("**Monitor resolution**", options=list(RESOLUTIONS.keys()), key="res")
with col2:
    use_case = st.selectbox("**Main use**", options=list(USE_CASES.keys()), key="use")
with col3:
    budget = st.selectbox(
        "**How far do you want to go?**", options=list(BUDGET_TARGETS.keys()), key="budget"
    )

analyze = st.button(":rocket: Get upgrade advice", type="primary", width="stretch")

if analyze:
    st.session_state["analyzed"] = True

if st.session_state.get("analyzed"):
    result = recommend(cpu_name, gpu_name, resolution, use_case, budget)
    info = result["info"]
    cpu = info["cpu"]
    gpu = info["gpu"]

    st.divider()

    # ---------------------------------------------------------- metrics
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("CPU score", f"{cpu['score']:,}", help="Approximate performance score")
    c2.metric("GPU score", f"{gpu['score']:,}", help="Approximate performance score")
    c3.metric("Bottleneck", f"{info['pct']:.1f}%", help=f"Held back by the {info['side']}")
    c4.metric("Estimated FPS", f"{info['est_fps']:.0f}",
              help=f"Approximate FPS at {info['res']['label']} ultra settings")
    c5.metric("Recommended PSU", f"{psu_wattage(cpu['tdp'], gpu['tdp'])} W")

    # ---------------------------------------------------------- compatibility
    issues = check_compatibility(cpu_name, mb_name, ram_name, gpu_name)
    if issues:
        st.subheader("Compatibility")
        for level, message in issues:
            if level == "error":
                st.markdown(f":no_entry: {message}")
            elif level == "warn":
                st.markdown(f":warning: {message}")
            else:
                st.markdown(f":information_source: {message}")
    else:
        st.success(":white_check_mark: All components are compatible.")

    is_top = "top" in result["notes"]

    if not is_top:
        if info["side"] == "CPU":
            st.subheader("Bottleneck analysis")
            st.markdown(
                f"The **{cpu_name}** cannot keep up with the **{gpu_name}** at "
                f"{info['res']['label']}. Result: **{result['verdict']}** "
                f"({info['pct']:.0f}%). Upgrade the **CPU** first - that is where "
                "your performance is leaking."
            )
        else:
            st.subheader("Bottleneck analysis")
            st.markdown(
                f"The **{gpu_name}** is the limiting part at {info['res']['label']}. "
                f"Result: **{result['verdict']}** ({info['pct']:.0f}%). "
                "Upgrade the **GPU** first - the CPU still has headroom to spare."
            )
        st.progress(min(int(info["pct"] / 30), 100))

    # ---------------------------------------------------------- recommendations
    st.subheader("Recommended upgrade")

    if is_top:
        st.success(
            ":trophy: You are already at the top of the performance ladder - "
            "there is no meaningful upgrade left. Enjoy it!"
        )
    elif not result["options"]:
        st.warning(
            "No clear upgrade path found with this budget preference. "
            "Try a more aggressive 'How far do you want to go?' setting."
        )
    else:
        first = result["options"][0]
        price = get_price(first["name"], first["kind"])

        if first["kind"] == "gpu":
            st.markdown(f"### :video_game: {first['name']}")
        elif first["kind"] == "platform":
            st.markdown(f"### :cpu: {first['name']} + new platform")
        else:
            st.markdown(f"### :cpu: {first['name']}")

        p1, p2, p3, p4 = st.columns(4)
        p1.metric("Price", f"€{price['price']:.0f}", help=f"Source: {price['source']}")
        p2.metric("FPS today", f"{info['est_fps']:.0f}")
        p3.metric("FPS after", f"{first['new_fps']:.0f}")
        p4.metric("FPS gain", f"+{first['gain_pct']:.0f}%")

        st.markdown(
            f"{first['extra']}  \nPrice source: *{price['source']}*"
        )

        if first["kind"] == "platform":
            st.info(
                ":wrench: This is a **platform upgrade** - it needs a new "
                "motherboard and (on AMD AM5 / Intel LGA1700+) DDR5 RAM. "
                "Add roughly €150-250 for board + RAM."
            )

        # ---------------------------------------------------------- all options
        if len(result["options"]) > 1:
            st.markdown("#### Alternatives")
            rows = []
            for opt in result["options"]:
                opt_price = get_price(opt["name"], opt["kind"])
                rows.append(
                    {
                        "Option": opt["name"],
                        "Kind": {
                            "gpu": "GPU",
                            "socket": "CPU (same socket)",
                            "platform": "CPU (new platform)",
                        }[opt["kind"]],
                        "Price": f"€{opt_price['price']:.0f}"
                        if opt_price["price"]
                        else "n/a",
                        "FPS gain": f"+{opt['gain_pct']:.0f}%",
                        "FPS after": f"{opt['new_fps']:.0f}",
                        "Details": opt["extra"],
                    }
                )
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

        for note in result["notes"]:
            if note != "top":
                st.markdown(f"- {note}")

        st.caption(
            "Prices are best-effort: a live quote from a price-comparison site when "
            "reachable, otherwise a reference (typical street) price in EUR - always "
            "check your local shops for current deals before buying."
        )

    st.caption(
        "Disclaimer: scores and FPS numbers are estimates based on typical "
        "performance. Real-world results vary by game, drivers, cooling and settings."
    )

if not EMBED:
    with st.sidebar:
        st.divider()
        with st.expander(":bulb: What is a bottleneck?"):
            st.markdown(
                "A bottleneck happens when one component is much slower than the "
                "others and caps the overall performance. Upgrading the weakest "
                "part gives you the biggest FPS boost for the money - that is "
                "what this tool recommends."
            )
        with st.expander(":moneybag: About the prices"):
            st.markdown(
                "The app tries to read a live price from a comparison site. "
                "If that site blocks the request (common on cloud servers), it "
                "falls back to an approximate reference price. Either way, treat "
                "it as a ballpark figure."
            )
