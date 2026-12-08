import html
import json
import os
import re
import sys
import threading
import time
import uuid
from pathlib import Path

import requests
import streamlit as st

API_URL = os.getenv("API_URL", "http://127.0.0.1:8000")
HISTORY_DIR = Path(os.getenv("HISTORY_DIR", "./history"))
MAX_QUESTION_LENGTH = 500
ALLOWED_TYPES = ["pdf", "docx", "txt", "md", "png", "jpg", "jpeg"]
MAX_CHATS = 50
MAX_SAVED_MESSAGES = 200
VIEWS = ["Chat", "Quiz"]
ID_RE = re.compile(r"^[0-9a-f]{32}$")

SUGGESTIONS = [
    ("lightbulb", "Summarize the key concepts in my notes"),
    ("functions", "What are the main formulas covered?"),
    ("menu_book", "Explain the core definitions in simple terms"),
    ("quiz", "Which topics are most likely to appear in the exam?"),
]

st.set_page_config(
    page_title="ASTU Study Companion",
    page_icon="🎓",
    layout="centered",
    initial_sidebar_state="auto",
)

# --------------------------------------------------------------------------- #
# Styling: follows the device's light/dark setting, adapts to phone/tablet/desktop
# --------------------------------------------------------------------------- #
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Serif:wght@600&display=swap');

    :root {
        color-scheme: light;
        --bg:#f6f8fb; --glow:#dfe9fb; --ink:#162033; --muted:#5d6b82; --line:#dde3ec;
        --surface:#ffffff; --surface-2:#fafbfd; --hover:#f1f4f9;
        --accent:#1f4e9e; --accent-2:#2f7de1; --accent-soft:#e8eefa; --user-line:#d3def3;
        --code-bg:#eef2f8; --code-ink:#1f4e9e;
        --alert-bg:#fdecea; --alert-line:#f1c0ba; --alert-ink:#7a1c14;
        --shadow:rgba(22,32,51,.06); --shadow-strong:rgba(31,78,158,.45); --btn:#1f4e9e;
    }
    @media (prefers-color-scheme: dark) {
        :root {
            color-scheme: dark;
            --bg:#0e1420; --glow:#172a52; --ink:#e6ebf5; --muted:#9aa8c0; --line:#27324a;
            --surface:#151d2e; --surface-2:#192238; --hover:#1f2a42;
            --accent:#7db0ff; --accent-2:#4a8cf0; --accent-soft:#1a2a4a; --user-line:#26395f;
            --code-bg:#1f2a42; --code-ink:#9cc4ff;
            --alert-bg:#3a1a1a; --alert-line:#6b2b2b; --alert-ink:#ffc9c4;
            --shadow:rgba(0,0,0,.35); --shadow-strong:rgba(0,0,0,.6); --btn:#2f6fd0;
        }
    }

    html, body, [class*="css"], .stMarkdown, button, input, textarea {
        font-family:'IBM Plex Sans', system-ui, -apple-system, 'Segoe UI', sans-serif;
    }
    .stApp {
        background: radial-gradient(900px 380px at 50% -120px, var(--glow) 0%, rgba(0,0,0,0) 70%), var(--bg);
        color: var(--ink);
    }
    [data-testid="stAppViewContainer"], [data-testid="stMain"] {color: var(--ink);}
    #MainMenu, footer, [data-testid="stMainMenu"], [data-testid="stToolbarActions"], .stAppDeployButton {display:none;}
    [data-testid="stExpandSidebarButton"], [data-testid="stSidebarCollapseButton"] button {color:var(--ink) !important;}
    header[data-testid="stHeader"] {background:transparent;}
    .block-container {max-width:740px; padding-top:1.6rem; padding-bottom:7rem;}

    /* ---------- Hero ---------- */
    .hero {
        position:relative; overflow:hidden;
        background:linear-gradient(135deg, #14336b 0%, #1f4e9e 55%, #2f7de1 120%);
        border-radius:18px; padding:1.7rem 1.8rem 1.6rem 1.8rem; margin-bottom:1.4rem;
        box-shadow:0 10px 30px -12px var(--shadow-strong);
    }
    .hero::after {
        content:""; position:absolute; right:-60px; top:-70px; width:240px; height:240px;
        border-radius:50%; background:radial-gradient(circle, rgba(255,255,255,.18), rgba(255,255,255,0) 70%);
    }
    .hero .hero-title, .hero h1 {
        font-family:'IBM Plex Serif', Georgia, serif; font-weight:600; font-size:1.85rem;
        color:#ffffff !important; margin:0 0 .35rem 0; line-height:1.2; padding:0;
    }
    .hero .hero-sub {color:rgba(255,255,255,.86) !important; line-height:1.55; margin:0; max-width:52ch; font-size:.97rem;}
    .hero .hero-badge {
        display:inline-block; margin-top:.9rem; padding:.22rem .7rem; border-radius:999px;
        background:rgba(255,255,255,.14); color:#ffffff !important; font-size:.78rem; font-weight:500;
        border:1px solid rgba(255,255,255,.22);
    }

    /* ---------- Suggestions & small buttons ---------- */
    .starter-title {font-weight:600; color:var(--ink) !important; font-size:.95rem; margin:.2rem 0 .65rem 0;}
    .st-key-starters button, .st-key-toolbar button {
        background:var(--surface) !important; color:var(--ink) !important;
        border:1px solid var(--line) !important;
    }
    .st-key-starters button p, .st-key-toolbar button p {color:inherit !important;}
    .st-key-starters button {
        justify-content:flex-start; text-align:left; height:auto; min-height:3.6rem;
        padding:.8rem 1rem; border-radius:12px; font-weight:500; line-height:1.35;
        box-shadow:0 1px 2px var(--shadow);
        transition:border-color .15s, box-shadow .15s, transform .15s;
    }
    .st-key-starters button > div {justify-content:flex-start; width:100%;}
    .st-key-starters button p {text-align:left; white-space:normal; overflow:visible; text-overflow:clip;}
    .st-key-starters button:hover {
        border-color:var(--accent) !important; color:var(--accent) !important;
        box-shadow:0 6px 16px -8px var(--shadow-strong); transform:translateY(-1px);
    }
    .st-key-starters button span[data-testid="stIconMaterial"] {color:var(--accent);}
    .st-key-toolbar button {border-radius:999px; font-size:.85rem; padding:.2rem .9rem;}

    /* ---------- Chat ---------- */
    [data-testid="stChatMessage"] {
        background:var(--surface); border:1px solid var(--line); border-radius:14px;
        padding:1rem 1.15rem; margin-bottom:.8rem; gap:.9rem; box-shadow:0 1px 2px var(--shadow);
        color:var(--ink);
    }
    [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
        background:var(--accent-soft); border-color:var(--user-line); box-shadow:none;
    }
    [data-testid="stChatMessage"] :is(p, li, span, strong, em, h1, h2, h3, h4, td, th, label) {color:var(--ink);}
    [data-testid="stChatMessage"] p {line-height:1.68;}
    [data-testid="stChatMessage"] code {background:var(--code-bg); color:var(--code-ink); border-radius:5px;}
    [data-testid="stChatMessage"] pre {background:var(--code-bg);}
    [data-testid="stChatMessage"] pre code {color:var(--ink);}
    [data-testid="stChatMessage"] a {color:var(--accent);}

    [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] * {color:var(--muted);}
    [data-testid="stSpinner"], [data-testid="stSpinner"] * {color:var(--ink);}

    [data-testid="stAlert"], [data-testid="stAlertContainer"] {
        background:var(--alert-bg) !important; border:1px solid var(--alert-line) !important; border-radius:10px !important;
    }
    [data-testid="stAlert"], [data-testid="stAlert"] *,
    [data-testid="stChatMessage"] [data-testid="stAlert"] :is(p, span, li, strong, code) {color:var(--alert-ink) !important;}
    [data-testid="stAlert"] code {background:rgba(255,255,255,.12) !important;}

    /* ---------- Sources ---------- */
    [data-testid="stExpander"] {border:1px solid var(--line); border-radius:10px; background:var(--surface-2);}
    [data-testid="stExpander"] details, [data-testid="stExpander"] summary {
        background:var(--surface-2) !important; color:var(--ink) !important;
    }
    [data-testid="stExpander"] summary:hover {background:var(--hover) !important;}
    [data-testid="stExpander"] summary * {color:var(--ink) !important;}
    .src {background:var(--surface); border:1px solid var(--line); border-radius:8px;
        padding:.65rem .85rem; margin-bottom:.55rem;}
    .src-head {display:flex; justify-content:space-between; gap:1rem; font-size:.88rem;
        color:var(--ink); font-weight:600;}
    .src-head span:first-child {overflow:hidden; text-overflow:ellipsis; white-space:nowrap; min-width:0;}
    .src-page {color:var(--muted) !important; font-weight:500; white-space:nowrap;}
    .meter {height:4px; background:var(--line); border-radius:2px; margin:.45rem 0; overflow:hidden;}
    .meter > span {display:block; height:100%; background:linear-gradient(90deg, var(--accent), var(--accent-2));}
    .src-snippet {font-size:.84rem; color:var(--muted) !important; line-height:1.55;}

    /* ---------- Message box ---------- */
    [data-testid="stBottom"], [data-testid="stBottom"] > div {
        background:transparent !important; padding-bottom:env(safe-area-inset-bottom);
    }
    [data-testid="stChatInput"], [data-testid="stChatInput"] > div {background:var(--surface) !important;}
    [data-testid="stChatInput"] {border-radius:14px; box-shadow:0 8px 24px -14px var(--shadow-strong);}
    [data-testid="stChatInput"] textarea {color:var(--ink) !important; background:var(--surface) !important;}
    [data-testid="stChatInput"] textarea::placeholder {color:var(--muted) !important; opacity:1;}
    [data-testid="stChatInput"] button, [data-testid="stChatInput"] svg {color:var(--muted);}

    [data-testid="stChatInput"] textarea:focus, [data-testid="stChatInput"] textarea:focus-visible {outline:none !important; box-shadow:none !important;}
    [data-testid="stChatInput"] > div {border:1px solid var(--line) !important; border-radius:14px;}
    [data-testid="stChatInput"] > div:focus-within, [data-testid="stChatInput"]:focus-within {
        border-color:var(--accent) !important; box-shadow:0 0 0 1px var(--accent) !important;
    }

    /* ---------- Sidebar: history ---------- */
    [data-testid="stSidebar"] {background:var(--surface); border-right:1px solid var(--line);}
    [data-testid="stSidebar"] .block-container {padding-top:1.2rem;}
    .brand {font-family:'IBM Plex Serif', Georgia, serif; font-weight:600; font-size:1.1rem;
        color:var(--ink); margin:0 0 .8rem 0;}
    .side-label {font-weight:600; font-size:.85rem; color:var(--muted); margin:1.1rem 0 .4rem 0;}
    .st-key-newchat button {
        background:var(--btn) !important; border:none !important; border-radius:10px; min-height:2.6rem;
    }
    .st-key-newchat button, .st-key-newchat button p, .st-key-newchat button span {color:#ffffff !important;}
    .st-key-history button {
        background:transparent !important; border:1px solid transparent !important; color:var(--ink) !important;
        justify-content:flex-start; text-align:left; border-radius:9px; min-height:2.4rem; padding:.3rem .6rem;
    }
    .st-key-history button:hover {background:var(--hover) !important;}
    .st-key-history button > div {justify-content:flex-start; width:100%; min-width:0;}
    .st-key-history button p {
        white-space:nowrap; overflow:hidden; text-overflow:ellipsis; text-align:left;
        color:var(--ink) !important; font-size:.9rem;
    }
    .st-key-history button span[data-testid="stIconMaterial"] {color:var(--muted);}
    .st-key-history [data-testid="stHorizontalBlock"] {flex-direction:row !important; flex-wrap:nowrap !important; gap:.25rem !important; align-items:center;}
    .st-key-history [data-testid="stColumn"] {min-width:0 !important;}
    .st-key-history [data-testid="stColumn"]:first-child {flex:1 1 auto !important; width:auto !important;}
    .st-key-history [data-testid="stColumn"]:last-child {flex:0 0 2.6rem !important; width:2.6rem !important;}
    .chat-active {
        background:var(--accent-soft); border:1px solid var(--user-line); border-radius:9px;
        padding:.45rem .65rem; font-size:.9rem; font-weight:600; color:var(--ink);
        white-space:nowrap; overflow:hidden; text-overflow:ellipsis;
    }

    /* ---------- Device adaptation ---------- */
    button, [data-testid="stChatInput"] {touch-action:manipulation;}
    @media (pointer: coarse) {
        .st-key-starters button, .st-key-toolbar button, .st-key-history button {min-height:2.9rem;}
    }
    @media (max-width: 640px) {
        .block-container {padding-left:.9rem; padding-right:.9rem; padding-top:1rem;}
        .hero {padding:1.25rem 1.15rem; border-radius:14px;}
        .hero .hero-title, .hero h1 {font-size:1.45rem;}
        .hero .hero-sub {font-size:.92rem;}
        [data-testid="stChatMessage"] {padding:.8rem .85rem;}
    }
    @media (min-width: 1100px) {.block-container {max-width:780px;}}

    button:focus-visible, textarea:focus-visible {outline:2px solid var(--accent) !important; outline-offset:2px;}
    @media (prefers-reduced-motion: reduce) {* {transition:none !important;}}

    /* ---------- Study views ---------- */
    .st-key-nav {margin-bottom:1rem;}
    .qres {background:var(--surface); border:1px solid var(--line); border-left:4px solid var(--line);
        border-radius:10px; padding:.8rem 1rem; margin-bottom:.7rem; color:var(--ink); line-height:1.6;}
    .qres.ok {border-left-color:#2e9e5b;}
    .qres.bad {border-left-color:#d64545;}
    .qexp {color:var(--muted); font-size:.88rem; margin-top:.4rem;}
    </style>
    """,
    unsafe_allow_html=True,
)


# --------------------------------------------------------------------------- #
# Chat history (saved on the server, one folder per browser link)
# --------------------------------------------------------------------------- #
def _user_dir(uid: str) -> Path:
    d = HISTORY_DIR / uid
    d.mkdir(parents=True, exist_ok=True)
    return d


def list_chats(uid: str) -> list[dict]:
    chats = []
    for p in _user_dir(uid).glob("*.json"):
        if not ID_RE.fullmatch(p.stem):
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            chats.append({"id": p.stem, "title": data.get("title", "Chat"), "updated": data.get("updated", 0)})
        except Exception:
            continue  # skip unreadable/corrupt files
    return sorted(chats, key=lambda c: c["updated"], reverse=True)


def load_chat(uid: str, cid: str):
    if not ID_RE.fullmatch(cid):
        return None
    try:
        return json.loads((_user_dir(uid) / f"{cid}.json").read_text(encoding="utf-8"))
    except Exception:
        return None


def save_chat(uid: str, cid: str, messages: list[dict]) -> None:
    first = next((m["content"] for m in messages if m["role"] == "user"), "")
    first_line = first.strip().splitlines()[0] if first.strip() else ""
    title = "Uploaded files" if first_line.startswith("Attached:") or not first_line else first_line
    title = title if len(title) <= 48 else title[:47].rstrip() + "…"
    payload = {
        "id": cid,
        "title": title,
        "updated": time.time(),
        "messages": messages[-MAX_SAVED_MESSAGES:],
    }
    path = _user_dir(uid) / f"{cid}.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)  # atomic: never leaves a half-written file
    for old in list_chats(uid)[MAX_CHATS:]:
        delete_chat(uid, old["id"])


def delete_chat(uid: str, cid: str) -> None:
    if ID_RE.fullmatch(cid):
        (_user_dir(uid) / f"{cid}.json").unlink(missing_ok=True)


def _detail(resp: requests.Response, fallback: str) -> str:
    try:
        detail = resp.json().get("detail")
        if isinstance(detail, str):
            return detail
    except Exception:
        pass
    return f"{fallback} ({resp.status_code})."


# --------------------------------------------------------------------------- #
# API helpers
# --------------------------------------------------------------------------- #
def _call(method: str, path: str, timeout: int = 90, **kw):
    try:
        r = requests.request(method, f"{API_URL}{path}", timeout=timeout, **kw)
        if r.status_code >= 400:
            return None, _detail(r, "Request failed")
        return r, None
    except requests.exceptions.ConnectionError:
        return None, "Can't reach the study service. Start it with `uvicorn api:app --port 8000`."
    except requests.exceptions.Timeout:
        return None, "The request took too long. Please try again."
    except Exception as e:
        return None, f"Unexpected error: {e}"


def api_json(method: str, path: str, timeout: int = 90, **kw):
    r, err = _call(method, path, timeout, **kw)
    if err:
        return None, err
    try:
        return r.json(), None
    except ValueError:
        return None, "Unexpected response from the study service."


def api_ask(question: str):
    return api_json("POST", "/ask", json={"question": question})


def api_upload(file):
    # Scanned files are read with OCR, which can take a while.
    return api_json("POST", "/upload", timeout=900, files={"file": (file.name, file.getvalue())})


def api_documents():
    data, err = api_json("GET", "/documents")
    return (data["documents"] if data else []), err


# --------------------------------------------------------------------------- #
# Rendering
# --------------------------------------------------------------------------- #
def render_sources(sources: list):
    if not sources:
        return
    label = "Source" if len(sources) == 1 else "Sources"
    with st.expander(f"{label} ({len(sources)})"):
        for s in sources:
            pct = max(0, min(100, round(s["score"] * 100)))
            st.markdown(
                f"""
                <div class="src">
                    <div class="src-head">
                        <span>{html.escape(str(s['file']))}</span>
                        <span class="src-page">Page {html.escape(str(s['page']))} · {pct}% match</span>
                    </div>
                    <div class="meter"><span style="width:{pct}%"></span></div>
                    <div class="src-snippet">{html.escape(str(s['snippet']))}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def render_message(msg: dict):
    with st.chat_message(msg["role"]):
        if msg.get("error"):
            st.error(msg["content"])
        else:
            st.markdown(msg["content"])
            render_sources(msg.get("sources", []))


# --------------------------------------------------------------------------- #
# Built-in backend: on Streamlit Community Cloud there is no separate server, so
# the FastAPI service is started inside this app. Set API_URL to use an external one.
# --------------------------------------------------------------------------- #
@st.cache_resource(show_spinner="Starting the study service...")
def start_backend() -> bool:
    import uvicorn

    try:
        requests.get(f"{API_URL}/health", timeout=1)
        return True  # a backend is already running (e.g. you started uvicorn yourself)
    except requests.exceptions.RequestException:
        pass

    # `streamlit run src/ui.py` only puts src/ on the import path, so add the project
    # root as well; that is what lets `from src import ...` resolve.
    here = Path(__file__).resolve().parent
    for p in (here, here.parent):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))

    try:
        from src.api import app  # api.py inside src/
    except ModuleNotFoundError as e:
        if e.name not in ("src", "src.api"):
            raise
        from api import app  # api.py next to ui.py

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8000, log_level="info"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(120):
        try:
            requests.get("http://127.0.0.1:8000/health", timeout=1)
            return True
        except requests.exceptions.RequestException:
            time.sleep(0.5)
    raise RuntimeError("the service did not start within 60 seconds")


if "API_URL" not in os.environ:
    try:
        start_backend()
    except Exception as e:
        st.error(f"Could not start the study service: {e}")
        st.stop()


# --------------------------------------------------------------------------- #
# State
# --------------------------------------------------------------------------- #
if "uid" not in st.session_state:
    uid = str(st.query_params.get("u", ""))
    st.session_state.uid = uid if ID_RE.fullmatch(uid) else uuid.uuid4().hex
st.query_params["u"] = st.session_state.uid  # bookmark this link to keep your history
uid = st.session_state.uid

st.session_state.setdefault("messages", [])
st.session_state.setdefault("chat_id", None)
st.session_state.setdefault("view", "Chat")
st.session_state.setdefault("quiz_n", 0)
pending = st.session_state.pop("pending", None)


def reset_chat():
    st.session_state.messages = []
    st.session_state.chat_id = None


def start_new_chat():  # button callback
    reset_chat()
    st.session_state.view = "Chat"


def open_chat(cid: str):  # button callback
    saved = load_chat(uid, cid)
    if saved:
        st.session_state.messages = saved.get("messages", [])
        st.session_state.chat_id = cid
        st.session_state.view = "Chat"


# --------------------------------------------------------------------------- #
# Views
# --------------------------------------------------------------------------- #
def chat_view():
    submitted = st.chat_input(
        "Ask a question, or attach a file",
        accept_file="multiple",
        file_type=ALLOWED_TYPES,
        max_chars=MAX_QUESTION_LENGTH,
    )
    text, files = "", []
    if submitted:
        text = (submitted.text or "").strip()
        files = list(submitted.files or [])
    elif pending:
        text = pending
    has_input = bool(text or files)

    if st.session_state.messages:
        with st.container(key="toolbar"):
            st.button("New chat", icon=":material/add:", key="toolbar_new", on_click=start_new_chat)
    elif not has_input:
        st.markdown('<p class="starter-title">Try one of these</p>', unsafe_allow_html=True)
        with st.container(key="starters"):
            cols = st.columns(2)
            for i, (icon, label) in enumerate(SUGGESTIONS):
                if cols[i % 2].button(label, icon=f":material/{icon}:", key=f"starter_{i}", use_container_width=True):
                    st.session_state.pending = label
                    st.rerun()
        st.caption("Tip: attach PDF, Word, text or Markdown files, or photos and scans (PNG/JPG). Scanned pages are read automatically.")

    for msg in st.session_state.messages:
        render_message(msg)

    if not has_input:
        return

    content = text
    if files:
        names = ", ".join(f"`{f.name}`" for f in files)
        content = (text + "\n\n" if text else "") + f"Attached: {names}"
    user_msg = {"role": "user", "content": content}
    st.session_state.messages.append(user_msg)
    render_message(user_msg)

    if files:
        lines, failed = [], 0
        with st.spinner("Adding your files (scanned pages are read with OCR, which can take a minute)..."):
            for f in files:
                data, err = api_upload(f)
                if err:
                    failed += 1
                    lines.append(f"Could not add `{f.name}`: {err}")
                else:
                    verb = "Updated" if data.get("replaced") else "Added"
                    unit = "section" if data["chunks"] == 1 else "sections"
                    lines.append(f"{verb} `{data['file']}` ({data['chunks']} {unit}). You can ask about it now.")
        notice = {"role": "assistant", "content": "\n\n".join(lines), "sources": [], "error": failed == len(files)}
        st.session_state.messages.append(notice)
        render_message(notice)

    if text:
        with st.spinner("Reading your materials..."):
            data, err = api_ask(text)
        if err:
            reply = {"role": "assistant", "content": err, "sources": [], "error": True}
        else:
            reply = {"role": "assistant", "content": data["answer"], "sources": data.get("sources", [])}
        st.session_state.messages.append(reply)
        render_message(reply)

    try:
        if not st.session_state.chat_id:
            st.session_state.chat_id = uuid.uuid4().hex
        save_chat(uid, st.session_state.chat_id, st.session_state.messages)
    except OSError:
        st.toast("Could not save this chat to history.")


def quiz_view():
    docs, err = api_documents()
    if err:
        st.error(err)
        return
    names = [d["file"] for d in docs]
    if not names:
        st.markdown("Add study materials first by attaching a file in **Chat**, then come back to be quizzed.")
        return

    quiz, qid = st.session_state.get("quiz"), st.session_state.quiz_n
    if quiz is None:
        st.markdown("Practise with multiple-choice questions written from your own materials.")
        with st.form("quiz_setup"):
            topic = st.text_input(
                "Topic (optional)", max_chars=200,
                placeholder="e.g. normalization, Newton's laws. Leave empty for a mix.",
            )
            scope = st.selectbox("Material", ["All materials"] + names)
            c1, c2 = st.columns(2)
            n = c1.slider("Questions", 3, 10, 5)
            level = c2.selectbox("Difficulty", ["Easy", "Medium", "Hard"], index=1)
            go = st.form_submit_button("Generate quiz", type="primary", icon=":material/quiz:")
        if go:
            with st.spinner("Writing your quiz..."):
                data, err = api_json(
                    "POST", "/quiz", timeout=120,
                    json={"topic": topic.strip(), "file": None if scope == "All materials" else scope,
                          "num_questions": n, "difficulty": level},
                )
            if err:
                st.error(err)
            else:
                st.session_state.quiz = {"questions": data["questions"], "submitted": False, "answers": {}}
                st.session_state.quiz_n += 1
                st.rerun()
        return

    qs = quiz["questions"]
    if not quiz["submitted"]:
        with st.form("quiz_form"):
            for i, q in enumerate(qs):
                st.markdown(f"**{i + 1}. {q['question']}**")
                st.radio("Answer", q["options"], index=None, key=f"q{qid}_{i}", label_visibility="collapsed")
            done = st.form_submit_button("Submit answers", type="primary")
        if done:
            quiz["answers"] = {i: st.session_state.get(f"q{qid}_{i}") for i in range(len(qs))}
            quiz["submitted"] = True
            st.rerun()
        if st.button("Cancel quiz"):
            st.session_state.quiz = None
            st.rerun()
        return

    score = sum(1 for i, q in enumerate(qs) if quiz["answers"].get(i) == q["options"][q["answer_index"]])
    st.markdown(f"### Score: {score} / {len(qs)}")
    st.progress(score / len(qs))
    for i, q in enumerate(qs):
        chosen, correct = quiz["answers"].get(i), q["options"][q["answer_index"]]
        ok = chosen == correct
        wrong = "" if ok else f"<br>Correct answer: <b>{html.escape(correct)}</b>"
        st.markdown(
            f'<div class="qres {"ok" if ok else "bad"}"><b>{i + 1}. {html.escape(q["question"])}</b>'
            f'<br>Your answer: {html.escape(chosen or "No answer")}{wrong}'
            f'<div class="qexp">{html.escape(q["explanation"])}</div></div>',
            unsafe_allow_html=True,
        )
    c1, c2 = st.columns(2)
    if c1.button("Retake this quiz", use_container_width=True):
        quiz["submitted"], quiz["answers"] = False, {}
        st.session_state.quiz_n += 1
        st.rerun()
    if c2.button("New quiz", type="primary", use_container_width=True):
        st.session_state.quiz = None
        st.rerun()


# --------------------------------------------------------------------------- #
# Main area
# --------------------------------------------------------------------------- #
st.markdown(
    """
    <div class="hero">
        <h1 class="hero-title">ASTU Study Companion</h1>
        <p class="hero-sub">Ask about your lecture notes, textbooks and scanned pages, or test yourself with a quiz.
        Every answer comes only from your course materials and shows the pages it used.</p>
        <span class="hero-badge">Grounded in your documents</span>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.container(key="nav"):
    chosen_view = st.segmented_control("Section", VIEWS, key="view", label_visibility="collapsed")
view = chosen_view or "Chat"

if view == "Chat":
    chat_view()
else:
    quiz_view()

# --------------------------------------------------------------------------- #
# Sidebar (built last so a chat saved in this run shows up immediately)
# --------------------------------------------------------------------------- #
with st.sidebar:
    st.markdown('<div class="brand">ASTU Study Companion</div>', unsafe_allow_html=True)
    with st.container(key="newchat"):
        st.button("New chat", icon=":material/add:", use_container_width=True, key="side_new", on_click=start_new_chat)

    st.markdown('<div class="side-label">Recent chats</div>', unsafe_allow_html=True)
    chats = list_chats(uid)
    if not chats:
        st.caption("Your conversations are saved here automatically.")
    with st.container(key="history"):
        for c in chats:
            when = time.strftime("%d %b %Y, %H:%M", time.localtime(c["updated"]))
            col_a, col_b = st.columns([6, 1], vertical_alignment="center")
            if c["id"] == st.session_state.chat_id and view == "Chat":
                col_a.markdown(f'<div class="chat-active" title="{html.escape(c["title"])}">{html.escape(c["title"])}</div>', unsafe_allow_html=True)
            else:
                col_a.button(c["title"], key=f"open_{c['id']}", help=when, use_container_width=True,
                             on_click=open_chat, args=(c["id"],))
            if col_b.button("", icon=":material/delete:", key=f"del_{c['id']}", help="Delete this chat"):
                delete_chat(uid, c["id"])
                if c["id"] == st.session_state.chat_id:
                    reset_chat()
                st.rerun()

    st.caption("History is stored on this server and tied to this page's link. Bookmark the link to keep it.")