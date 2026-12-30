import base64
import sys
from pathlib import Path

# Make the project root importable when started with: streamlit run ui/app.py
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st

import config  # loads .env before any connection is created

st.set_page_config(page_title="CineGraph AI", page_icon="🎬", layout="wide", initial_sidebar_state="expanded")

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

/* Top bar */
.topbar { position: fixed; top: 0; left: 0; right: 0; height: 56px; display: flex; align-items: center;
    justify-content: center; gap: 8px; background: var(--paper); border-bottom: 1px solid var(--line);
    font: 700 .85rem 'DM Sans', sans-serif; letter-spacing: .14em; z-index: 999980; }
.topbar i { font-style: normal; color: var(--coral); }
.topbar .logo { display: grid; place-items: center; width: 28px; height: 28px; border: 2px solid var(--ink);
    border-radius: 50%; animation: spin 9s linear infinite; }
.topbar .status { position: absolute; right: 140px; font: .7rem 'DM Mono', monospace; letter-spacing: 0; color: var(--muted); }
.status b { display: inline-block; width: 7px; height: 7px; margin-right: 6px; border-radius: 50%;
    background: #3FAE6B; animation: blink 1.6s infinite; }
header[data-testid="stHeader"] { height: 56px; z-index: 999990; pointer-events: none; }
header[data-testid="stHeader"] button, header[data-testid="stHeader"] [data-testid="stToolbarActions"] { pointer-events: auto; }
.block-container { padding-top: 5rem; }

/* Sidebar */
[data-testid="stSidebar"] { top: 56px; height: calc(100vh - 90px) !important; }
.label { font: .7rem 'DM Mono', monospace; letter-spacing: .16em; color: var(--muted); margin: .6rem 0 .2rem; }
.st-key-new button { background: var(--ink); color: white; padding: .65rem 1rem; }
.st-key-new button p { color: white; }
[class*="st-key-reel"] button, [class*="st-key-ren"] button, [class*="st-key-del"] button {
    background: transparent; border-color: transparent; padding: .2rem .4rem; min-height: 2.2rem; }
[class*="st-key-reel"] button { justify-content: flex-start; text-align: left; overflow: hidden; white-space: nowrap; }
[class*="st-key-reel"] button:hover { background: #E3DDD0; }
.empty { color: var(--muted); border: 1px dashed var(--line); padding: 14px; font-size: .9rem; }
.profile { display: flex; gap: 10px; align-items: center; margin-top: .8rem; padding-top: .9rem;
    border-top: 1px solid var(--line); line-height: 1.3; }
.profile span { display: grid; place-items: center; width: 36px; height: 36px; border-radius: 50%;
    background: var(--coral); color: white; font-size: .75rem; }
.profile small { display: block; color: var(--muted); }

/* Kicker and orbit */
.kicker { font: .7rem 'DM Mono', monospace; letter-spacing: .2em; color: var(--coral); margin-bottom: .6rem; }
.hero.small .line { display: inline-block; font-size: 2rem; margin: 0 .18em; }
.orbit { position: relative; height: 230px; margin: 0 auto; max-width: 420px; }
.ring, .core { position: absolute; left: 50%; top: 50%; translate: -50% -50%; border-radius: 50%; }
.ring { width: 270px; height: 130px; border: 1.5px solid #EC6A4C66; animation: spin 14s linear infinite; }
.r2 { width: 240px; height: 165px; border-color: #F4B23F88; animation: spin 20s linear infinite reverse; }
.r3 { width: 300px; height: 100px; border-color: #EC6A4C33; animation-duration: 9s; }
.ring::after { content: ""; position: absolute; left: -4px; top: 50%; width: 9px; height: 9px;
    border-radius: 50%; background: var(--coral); }
.core { width: 130px; height: 130px; display: grid; place-content: center; text-align: center; color: white;
    background: var(--coral); font: .72rem/1.6 'DM Mono', monospace; animation: pulse 2.8s ease-in-out infinite; }
.tag { position: absolute; background: var(--card); border: 1px solid var(--line); padding: 6px 12px;
    font: .72rem 'DM Mono', monospace; box-shadow: 4px 4px 0 #DED8CA; animation: float 4s ease-in-out infinite; }
.t1 { left: 0; top: 55px; rotate: -6deg; }
.t2 { right: 0; bottom: 50px; rotate: 5deg; animation-delay: -2s; }
[class*="st-key-tip"] button { min-height: 3.6rem; font-size: .85rem; }

/* Chat logos and names */
[data-testid="stChatMessage"] > img { width: 40px; height: 40px; border-radius: 50%;
    box-shadow: 0 0 0 3px var(--paper), 0 0 0 4px var(--line), 0 6px 12px #15110E30; transition: transform .3s; }
[data-testid="stChatMessage"]:hover > img { transform: rotate(-12deg) scale(1.1); }
[data-testid="stChatMessageContent"]::before { content: "CineGraph"; font: .7rem 'DM Mono', monospace; color: var(--coral); }
[data-testid="stChatMessage"]:has([data-testid="stText"]) [data-testid="stChatMessageContent"]::before { content: "You"; color: var(--muted); }

/* Right panel: click its button to close or open */
.rail summary { display: none; }
@media (min-width: 1200px) {
    .rail { display: block; position: fixed; right: 0; top: 56px; z-index: 99; }
    .rail summary { display: block; position: fixed; right: 14px; top: 68px; z-index: 100; cursor: pointer;
        list-style: none; border: 1px solid var(--line); background: var(--card); padding: 4px 12px;
        font: .72rem 'DM Mono', monospace; }
    .rail summary::after { content: "☰ Explore"; }
    .rail[open] summary::after { content: "✕ Close"; }
    .panel { position: fixed; right: 0; top: 56px; bottom: 34px; width: 240px; overflow-y: auto;
        padding: 56px 18px 18px; border-left: 1px solid var(--line); background: var(--paper);
        color: var(--muted); animation: slide .4s ease both; }
    .stApp:has(.rail[open]) :is([data-testid="stMain"], [data-testid="stBottom"]) { padding-right: 240px; }
}
.legend { border-top: 1px solid var(--line); margin-top: 1.5rem; padding-top: .8rem; font: .7rem/2 'DM Mono', monospace; }

@keyframes pulse { 50% { box-shadow: 0 0 0 18px #EC6A4C22; scale: 1.04; } }
@keyframes float { 50% { translate: 0 -12px; } }

/* Keep the home screen compact so it fits a laptop window */
.block-container { padding-top: 4.2rem; padding-bottom: 1rem; }
.hero { margin-bottom: 0; }
.hero .line { font-size: clamp(1.8rem, 3.4vw, 2.8rem); }
.hero .story { font-size: clamp(2.6rem, 5vw, 4rem); line-height: 1; }
.hero p { margin-top: .3rem; }
.hero.small .line { font-size: 1.7rem; }
.orbit { height: 180px; zoom: .85; margin-top: 18px; }
.block-container { max-width: 700px; }
.t1 { top: 30px; } .t2 { bottom: 30px; }
[class*="st-key-tip"] button p { white-space: normal; overflow: visible; line-height: 1.35; }

/* Top bar: menu button, then logo on the left */
.topbar { justify-content: flex-start; padding-left: 68px; box-sizing: border-box; font-size: 1rem; }
.topbar .logo { width: 32px; height: 32px; border: 0; background: var(--coral); color: white; }
.topbar .name { white-space: nowrap; }
.st-key-menu { position: fixed; top: 9px; left: 14px; width: 40px !important; z-index: 999999; }
.st-key-menu button { width: 40px; min-height: 38px; padding: 0; border-color: var(--line); }
[data-testid="stSidebarCollapseButton"], [data-testid="stExpandSidebarButton"],
[data-testid="collapsedControl"], [data-testid="stSidebarHeader"] { display: none !important; }

/* Sidebar: fixed width, opened and closed only by the menu button */
[data-testid="stSidebar"] { width: 270px !important; min-width: 270px !important; max-width: 270px !important;
    margin-left: 0 !important; transform: none !important; visibility: visible !important;
    animation: fade .3s ease; }
[data-testid="stSidebarUserContent"] { padding: 14px 14px 170px; }
.label { margin: 1.1rem 0 .3rem; }
.st-key-new button { border-radius: 8px; white-space: nowrap; }

/* History rows */
[data-testid="stSidebar"] [data-testid="stHorizontalBlock"] { flex-wrap: nowrap; gap: 2px; align-items: center; }
[data-testid="stSidebar"] [data-testid="stColumn"] { min-width: 0 !important; }
[class*="st-key-reel"] button, [class*="st-key-ren"] button, [class*="st-key-del"] button {
    border-radius: 8px; min-height: 2.3rem; box-shadow: none !important; transform: none !important; }
[class*="st-key-reel"] button > div { justify-content: flex-start; width: 100%; min-width: 0; }
[class*="st-key-reel"] button p { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: .9rem; }
[class*="st-key-reel"] button[kind="primary"] { background: var(--card); border-color: var(--line);
    border-left: 3px solid var(--coral); color: var(--ink); }
[class*="st-key-ren"] button, [class*="st-key-del"] button { padding: 0; color: var(--muted); opacity: .65; }
[class*="st-key-ren"] button:hover, [class*="st-key-del"] button:hover {
    opacity: 1; color: var(--coral) !important; background: #E3DDD0; }

/* Card and user details pinned to the bottom of the sidebar */
.side-foot { position: fixed; left: 0; bottom: 34px; width: 270px; box-sizing: border-box; padding: 10px 14px;
    background: var(--paper); border-right: 1px solid var(--line); }
.side-foot .note { margin: 0; border-radius: 8px; padding: 9px 12px; }
.side-foot .profile { margin-top: 10px; padding-top: 10px; }

.stApp .st-key-new button:hover { background: var(--coral) !important; border-color: var(--coral) !important; }
.stApp .st-key-new button:hover p { color: white; }

/* Menu button and smooth sidebar slide */
.menu summary { position: fixed; top: 9px; left: 14px; width: 40px; height: 38px; display: grid; place-items: center;
    list-style: none; cursor: pointer; border: 1px solid var(--line); background: var(--card); letter-spacing: 0; }
.menu summary::-webkit-details-marker { display: none; }
.menu summary:hover { border-color: var(--coral); color: var(--coral); }
[data-testid="stSidebar"] { animation: none; transform: translateX(0) !important; overflow: hidden;
    transition: margin-left .4s cubic-bezier(.4,0,.2,1), opacity .4s !important; }
.stApp:has(.menu[open]) [data-testid="stSidebar"] { margin-left: -270px !important; opacity: 0;
    visibility: hidden !important; transition: margin-left .4s cubic-bezier(.4,0,.2,1), opacity .4s, visibility 0s .4s !important; }
.side-foot { bottom: 0; }

/* One history row: name plus three dots */
[data-testid="stSidebar"] [data-testid="stHorizontalBlock"] { border-radius: 8px; transition: background .2s; }
[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:hover { background: #E3DDD0; }
[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has(button[kind="primary"]) {
    background: var(--card); box-shadow: inset 3px 0 0 var(--coral); }
[data-testid="stSidebar"] [class*="st-key-reel"] button[kind="primary"] { background: transparent; border-color: transparent; }
[data-testid="stSidebar"] [data-testid="stPopover"] button { border: 0; background: transparent; box-shadow: none;
    transform: none; padding: 0; min-height: 2.3rem; width: 100%; color: var(--muted); }
[data-testid="stSidebar"] [data-testid="stPopover"] button:hover { color: var(--coral); box-shadow: none; transform: none; }
[data-testid="stPopoverBody"] { min-width: 170px !important; width: 170px !important; }

/* Let clicks pass through the empty part of Streamlit's header to the menu button */
header[data-testid="stHeader"] * { pointer-events: none; }
header[data-testid="stHeader"] :is(button, button *, [data-testid="stStatusWidget"] *) { pointer-events: auto; }

[data-testid="stPopoverBody"] .stButton button { opacity: 1; color: var(--ink); }
[data-testid="stPopoverBody"] .stButton button p { color: var(--ink); }

@keyframes fade { from { opacity: 0; translate: -30px 0; } }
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

def svg_uri(body):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40">{body}</svg>'
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


USER_LOGO = svg_uri(
    '<rect width="40" height="40" fill="#15110E"/><circle cx="20" cy="16" r="7" fill="#F8F5EE"/>'
    '<path d="M7 40c0-18 26-18 26 0z" fill="#F8F5EE"/>'
)
BOT_LOGO = svg_uri(
    '<rect width="40" height="40" fill="#EC6A4C"/><circle cx="20" cy="20" r="12" fill="#fff"/>'
    '<g fill="#EC6A4C"><circle cx="20" cy="13.5" r="3"/><circle cx="26.5" cy="20" r="3"/>'
    '<circle cx="20" cy="26.5" r="3"/><circle cx="13.5" cy="20" r="3"/><circle cx="20" cy="20" r="1.5"/></g>'
)

session = st.session_state
messages = session.setdefault("messages", [])
reels = session.setdefault("reels", [])


def open_conversation(items):
    session.messages = items
    session.stale_pages = repr(memory.page_state)  # hide the previous chat's pagination


def delete_reel(index):
    removed = reels.pop(index)
    session.renaming = None
    if removed["messages"] is session.messages:
        open_conversation([])


def rename_reel(index):
    session.renaming = index


def save_name(reel):
    reel["title"] = session.new_name.strip() or reel["title"]
    session.renaming = None


def ask(text, shown=None):
    messages.append(("user", shown or text))
    if not any(reel["messages"] is messages for reel in reels):
        reels.append({"title": shown or text, "messages": messages})
    with st.spinner("connecting the dots..."):
        messages.append(("assistant", chat(text)))


with st.sidebar:
    st.button("＋ New conversation", key="new", on_click=open_conversation, args=([],), use_container_width=True)
    st.markdown('<div class="label">SAVED REELS</div>', unsafe_allow_html=True)
    saved = st.container()  # filled after the current question is handled

TICKER = "<span>The future of movie discovery ✦ Hybrid RAG ✦ Graph RAG ✦ Normal RAG ✦</span>" * 6
st.markdown(
    '<div class="topbar"><details class="menu"><summary title="Open or close sidebar">☰</summary></details><span class="logo">✦</span><span class="name">CINEGRAPH <i>AI</i></span>'
    '<span class="status"><b></b>Graph online</span></div>'
    '<details class="rail" open><summary></summary><div class="panel">Start with a question. Follow the connections.'
    '<div class="film f1">2016<b>Arrival</b>Sci-fi / Drama</div>'
    '<div class="film f2">2006<b>The Prestige</b>Mystery / Drama</div>'
    '<div class="film f3">2018<b>Andhadhun</b>Thriller / Crime</div>'
    '<div class="legend">🔴 Semantic match<br>🟡 Graph connection</div></div></details>'
    f'<div class="ticker"><div>{TICKER}</div></div>',
    unsafe_allow_html=True,
)

user_input = st.chat_input("Ask anything about a movie...")
question = session.pop("pending", None) or (user_input or "").strip()
if question:
    ask(question)

st.markdown(
    f'<div class="hero {"small" if messages else ""}"><div class="kicker">— A NEW WAY TO WATCH STORIES</div>'
    '<span class="line">Ask the</span><span class="line story">story</span><span class="line last">behind the story.</span>'
    '<p>Ask about movies in English, Hindi or Hinglish.</p></div>',
    unsafe_allow_html=True,
)

if not messages:
    st.markdown(
        '<div class="orbit"><div class="ring r1"></div><div class="ring r2"></div><div class="ring r3"></div>'
        '<div class="core">✨<br>What movie lives<br>in your head?</div>'
        '<div class="tag t1">Plot threads ↗</div><div class="tag t2">Cast connections ↗</div></div>',
        unsafe_allow_html=True,
    )
    tips = ["Best movies where time is the villain", "Explain the ending of Inception", "Films like Andhadhun with a twist"]
    for index, (column, tip) in enumerate(zip(st.columns(3), tips)):
        column.button(f"{tip} ↗", key=f"tip{index}", on_click=session.__setitem__, args=("pending", tip),
                      use_container_width=True)

for role, text in messages:
    with st.chat_message(role, avatar=BOT_LOGO if role == "assistant" else USER_LOGO):
        if role == "assistant":
            st.markdown(text.replace("\n", "  \n"))
        else:
            st.text(text)

with saved:
    for index, reel in reversed(list(enumerate(reels))):
        if session.get("renaming") == index:
            st.text_input("New name", reel["title"], key="new_name", on_change=save_name, args=(reel,))
            continue
        name, more = st.columns([6, 1])
        active = reel["messages"] is session.messages
        name.button(reel["title"], key=f"reel{index}", on_click=open_conversation, args=(reel["messages"],),
                    type="primary" if active else "tertiary", use_container_width=True)
        with more.popover(":material/more_vert:"):
            st.button(":material/edit: Rename", key=f"ren{index}", on_click=rename_reel, args=(index,),
                      use_container_width=True)
            st.button(":material/delete: Delete", key=f"del{index}", on_click=delete_reel, args=(index,),
                      use_container_width=True)
    st.markdown(
        '<div class="side-foot"><div class="note">✨ Hybrid intelligence<small>Graph + semantic search</small></div>'
        '<div class="profile"><span>G</span><div>Guest<small>Curious viewer</small></div></div></div>',
        unsafe_allow_html=True,
    )

# Pagination and CSV download for large results
state = memory.page_state
if state and repr(state) != session.get("stale_pages"):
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