import streamlit as st
from scraper import format_vertical_text, get_next_7_days_ipos

st.set_page_config(page_title="Next 7 Days IPO Tracker (By Close Date)", layout="centered")

st.markdown(
    """
    <style>
    .ipo-item {
        font-size: 1.12rem;
        line-height: 1.5;
        margin-bottom: 1.05rem;
    }
    .ipo-part {
        margin-right: 1.1rem;
    }
    .ipo-avg-line {
        display: block;
        font-size: 0.82rem;
        line-height: 1.35;
        margin-top: 0.2rem;
        margin-left: 1rem;
        opacity: 0.78;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("Next 7 Days IPO Tracker")
st.caption(
    "Grouped by IPO Close Date • Averaged GMP % across InvestorGain, IPOWatch, IPOMarket, IPOTrack & IPOIndex"
)

board_filter = st.radio("Filter board", ["All", "Mainboard", "SME"], horizontal=True)
if st.button("Refresh Now"):
    st.cache_data.clear()


@st.cache_data(ttl=900)
def load_data():
    result = get_next_7_days_ipos()
    if isinstance(result, tuple) and len(result) == 2:
        grouped_data, notes_data = result
        if isinstance(grouped_data, dict) and isinstance(notes_data, list):
            return grouped_data, notes_data
    return {}, ["Cache reset required or unexpected return format."]


grouped, notes = load_data()

with st.expander("Scraper Status & Source Counts"):
    for n in notes:
        st.write(f"- {n}")

filtered: dict[str, list[dict]] = {}
for d_label, items in grouped.items():
    kept = [i for i in items if board_filter == "All" or i.get("board") == board_filter]
    if kept:
        filtered[d_label] = kept

st.subheader("Vertical Schedule by Close Date (Next 7 Days)")
if not filtered:
    st.info("No IPOs closing in the next 7 days for the selected filter.")
else:
    date_groups = list(filtered.items())
    for idx, (d_label, items) in enumerate(date_groups):
        st.markdown(f"### Close Date: {d_label}")
        for it in items:
            src_count = it.get("source_count", 0)
            breakdown = it.get("gmp_breakdown", "")
            if src_count > 1:
                avg_line = (
                    f'<span class="ipo-avg-line">'
                    f"(avg of {src_count} sites: {breakdown})"
                    f"</span>"
                )
            elif src_count == 1:
                avg_line = f'<span class="ipo-avg-line">({breakdown})</span>'
            else:
                avg_line = ""

            st.markdown(
                f'<div class="ipo-item">'
                f'<span class="ipo-part">• <strong>{it.get("name", "N/A")}</strong> ({it.get("board", "Mainboard")})</span>'
                f'<span class="ipo-part">|</span>'
                f'<span class="ipo-part">Size: <strong>{it.get("issue_size", "N/A")}</strong></span>'
                f'<span class="ipo-part">|</span>'
                f'<span class="ipo-part">GMP: <strong>{it.get("gmp_pct", "N/A")}</strong></span>'
                f"{avg_line}"
                f"</div>",
                unsafe_allow_html=True,
            )

        if idx < len(date_groups) - 1:
            st.markdown("<br>", unsafe_allow_html=True)
            st.divider()
            st.markdown("<br>", unsafe_allow_html=True)

with st.expander("Copyable Plain-Text Vertical Output"):
    st.code(format_vertical_text(filtered), language="text")
