import streamlit as st
from scraper import format_vertical_text, get_next_7_days_ipos

st.set_page_config(page_title="Next 7 Days IPO Tracker", layout="centered")
st.title("Next 7 Days IPO Tracker")
st.caption("Sources: InvestorGain & IPOPremium • Vertical date-by-date view")

board_filter = st.radio("Filter board", ["All", "Mainboard", "SME"], horizontal=True)
if st.button("Refresh Now"):
    st.cache_data.clear()


@st.cache_data(ttl=900)
def load_data():
    return get_next_7_days_ipos()


grouped = load_data()

# Apply board filter per date
filtered: dict[str, list[dict]] = {}
for d_label, items in grouped.items():
    kept = [i for i in items if board_filter == "All" or i["board"] == board_filter]
    if kept:
        filtered[d_label] = kept

st.subheader("Vertical Schedule (Date after Date)")
for d_label, items in filtered.items():
    st.markdown(f"### {d_label}")
    for it in items:
        st.write(
            f"- **{it['name']}** ({it['board']}) — Issue Size: **{it['issue_size']}** — GMP: **{it['gmp_pct']}** "
            f"*(via {it['source']})*"
        )

with st.expander("Copyable Plain-Text Vertical Output"):
    st.code(format_vertical_text(filtered), language="text")
