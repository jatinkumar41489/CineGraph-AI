import sys
from pathlib import Path

# Make the project root importable when started with: streamlit run ui/app.py
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st

import config  # loads .env before any connection is created

st.set_page_config(page_title="CineGraph AI", page_icon="🎬", layout="wide")

# Visual styling only
STYLE = """
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;700&family=DM+Mono&family=Playfair+Display:ital,wght@1,700&display=swap');
:root { --paper:#EDE8DF; --card:#F8F5EE; --ink:#15110E; --muted:#6F675E; --coral:#EC6A4C; --line:#D3CCC0; }
.stApp { background: var(--paper); color: var(--ink); }
.stApp p, .stApp li, .stApp button, .stApp textarea, [data-testid="stText"] { font-family: 'DM Sans', sans-serif; }
header[data-testid="stHeader"] { background: transparent; }
header[data-testid="stHeader"] * { color: var(--ink); }
.block-container { max-width: 760px; padding-top: 2.5rem; padding-bottom: 8rem; }

/* Left sidebar */
[data-testid="stSidebar"] { background: var(--paper); border-right: 1px solid var(--line); }
.brand { font: 700 1.5rem 'DM Sans', sans-serif; color: var(--ink); }
.brand span { color: var(--coral); display: inline-block; animation: spin 7s linear infinite; }
.note { background: #E3DDD0; padding: 12px 14px; margin-top: 2rem; color: var(--ink); }
.note small { display: block; color: var(--muted); }

/* Hero */
.hero { text-align: center; color: var(--ink); margin-bottom: 1.5rem; }
.hero .line { display: block; font: 700 clamp(2.4rem, 5.5vw, 4.4rem)/1.05 'DM Sans', sans-serif;
    letter-spacing: -.04em; animation: rise .8s ease both; }
.hero .story { font-family: 'Playfair Display', Georgia, serif; font-style: italic; animation-delay: .2s;
    background: linear-gradient(100deg, #EC6A4C 35%, #F4B23F 50%, #EC6A4C 65%) 0 0 / 250% 100%;
    -webkit-background-clip: text; background-clip: text; color: transparent;
    padding-bottom: .12em; animation: rise .8s .2s ease both, shine 4s linear infinite; }
.hero .last { animation-delay: .4s; }
.hero p { color: var(--muted); max-width: 440px; margin: 1rem auto 0; animation: rise .8s .6s ease both; }

/* Messages */
[data-testid="stChatMessage"] { background: transparent; border-bottom: 1px solid var(--line);
    border-radius: 0; padding: 16px 0; animation: rise .5s ease both; }
[data-testid="stChatMessage"] :is(p, li, ol, ul, h1, h2, h3, h4, strong, em, td, th),
[data-testid="stText"], [data-testid="stText"] * { color: var(--ink) !important; }
[data-testid="stText"] { white-space: pre-wrap; }
[data-testid^="stChatMessageAvatar"] { border-radius: 50%; background: var(--coral); color: white; }
[data-testid^="stChatMessageAvatar"] * { color: white !important; }
[data-testid="stChatMessage"]:has([data-testid="stText"]) [data-testid^="stChatMessageAvatar"] { background: var(--ink); }

/* Loading text */
[data-testid="stSpinner"] * { color: var(--coral) !important; font-family: 'DM Mono', monospace; }
[data-testid="stSpinner"] p { animation: blink 1.1s ease-in-out infinite; }

/* Input box */
[data-testid="stBottom"], [data-testid="stBottom"] > div, [data-testid="stBottomBlockContainer"] { background: var(--paper); }
[data-testid="stBottomBlockContainer"] { max-width: 760px; padding-bottom: 58px; }
[data-testid="stChatInput"] > div { background: var(--card); border: 1px solid var(--line); border-radius: 2px;
    box-shadow: 6px 6px 0 #DED8CA; transition: box-shadow .25s, transform .25s; }
[data-testid="stChatInput"] > div:focus-within { border-color: var(--coral); transform: translate(-2px,-2px);
    box-shadow: 9px 9px 0 #F3C3B6; }
[data-testid="stChatInput"] [data-baseweb="textarea"], [data-testid="stChatInput"] [data-baseweb="base-input"] { background: transparent; }
[data-testid="stChatInput"] textarea { color: var(--ink); -webkit-text-fill-color: var(--ink); caret-color: var(--coral); }
[data-testid="stChatInput"] textarea::placeholder { color: var(--muted); -webkit-text-fill-color: var(--muted); }
[data-testid="stChatInput"] button { background: var(--coral); color: white; border-radius: 50%; }

/* Pagination and download */
.stButton button, .stDownloadButton button { width: 100%; border-radius: 2px; border: 1px solid var(--ink);
    background: var(--card); color: var(--ink); transition: transform .2s, box-shadow .2s; }
.stButton button:hover:enabled, .stDownloadButton button:hover:enabled {
    transform: translateY(-3px); box-shadow: 4px 4px 0 var(--coral); color: var(--ink); border-color: var(--ink); }
.stButton button:disabled { opacity: .4; }

/* Right panel (wide screens only) */
.rail { display: none; }
@media (min-width: 1200px) {
    .rail { display: block; position: fixed; right: 0; top: 0; bottom: 34px; width: 230px; overflow-y: auto;
        padding: 64px 18px 18px; border-left: 1px solid var(--line); color: var(--muted); z-index: 99; }
    [data-testid="stMain"], [data-testid="stBottom"] { padding-right: 230px; }
}
.film { height: 100px; margin-top: 10px; padding: 12px; display: flex; flex-direction: column; justify-content: flex-end;
    color: white; font-size: .72rem; transition: transform .3s, box-shadow .3s; animation: slide .7s ease both; }
.film b { font: italic 700 1.15rem 'Playfair Display', Georgia, serif; }
.film:hover { transform: translateX(-8px) scale(1.03); box-shadow: 0 10px 22px rgba(21,17,14,.3); }
.f1 { background: linear-gradient(160deg,#8C8C86,#1F2A2E); }
.f2 { background: linear-gradient(160deg,#4F7A78,#17110E); animation-delay: .2s; }
.f3 { background: linear-gradient(160deg,#6A1F1B,#0B0807); animation-delay: .4s; }

/* Scrolling ticker */
.ticker { position: fixed; left: 0; right: 0; bottom: 0; height: 34px; overflow: hidden; white-space: nowrap;
    background: var(--ink); z-index: 1000000; }
.ticker div { display: inline-block; animation: scroll 28s linear infinite; }
.ticker span { font: .72rem/34px 'DM Mono', monospace; color: #F8F5EE; padding-right: 3rem; }

@keyframes rise { from { opacity: 0; transform: translateY(24px); } }
@keyframes slide { from { opacity: 0; transform: translateX(50px); } }
@keyframes shine { to { background-position: -250% 0; } }
@keyframes spin { to { transform: rotate(360deg); } }
@keyframes blink { 50% { opacity: .35; } }
@keyframes scroll { to { transform: translateX(-50%); } }
@media (prefers-reduced-motion: reduce) { * { animation: none !important; transition: none !important; }
    .hero .story { color: var(--coral); } }
</style>
"""
st.markdown(STYLE, unsafe_allow_html=True)


@st.cache_resource(show_spinner="Loading AI backend...")
def start_backend():
    from chat import memory
    from chat.service import chat

    return chat, memory


chat, memory = start_backend()

st.sidebar.markdown(
    '<div class="brand"><span>✦</span> CineGraph</div>'
    '<div class="note">Hybrid intelligence<small>Graph + semantic search</small></div>',
    unsafe_allow_html=True,
)

TICKER = "<span>The future of movie discovery ✦ Hybrid RAG ✦ Graph RAG ✦ Normal RAG ✦</span>" * 6
st.markdown(
    '<div class="hero"><span class="line">Ask the</span><span class="line story">story</span>'
    '<span class="line last">behind the story.</span>'
    '<p>Ask about movies in English, Hindi or Hinglish.</p></div>'
    '<div class="rail">Start with a question. Follow the connections.'
    '<div class="film f1">2016<b>Arrival</b>Sci-fi / Drama</div>'
    '<div class="film f2">2006<b>The Prestige</b>Mystery / Drama</div>'
    '<div class="film f3">2018<b>Andhadhun</b>Thriller / Crime</div></div>'
    f'<div class="ticker"><div>{TICKER}</div></div>',
    unsafe_allow_html=True,
)

messages = st.session_state.setdefault("messages", [])


def ask(text, shown=None):
    messages.append(("user", shown or text))
    with st.spinner("connecting the dots..."):
        messages.append(("assistant", chat(text)))


user_input = st.chat_input("Ask about a movie")
if user_input and user_input.strip():
    ask(user_input.strip())

for role, text in messages:
    with st.chat_message(role, avatar=":material/auto_awesome:" if role == "assistant" else ":material/person:"):
        if role == "assistant":
            st.markdown(text.replace("\n", "  \n"))
        else:
            st.text(text)

# Pagination and CSV download for large results
state = memory.page_state
if state:
    pages = (len(state["rows"]) + config.PAGE_SIZE - 1) // config.PAGE_SIZE
    previous, following, download = st.columns(3)
    if previous.button("⬅ Previous page", disabled=state["page"] <= 1):
        ask(f"/page {state['page'] - 1}")
        st.rerun()
    if following.button("Next page ➡", disabled=state["page"] >= pages):
        ask(f"/page {state['page'] + 1}")
        st.rerun()
    if state["path"]:
        csv_file = Path(state["path"])
        download.download_button("Download CSV", csv_file.read_bytes(), csv_file.name, "text/csv")