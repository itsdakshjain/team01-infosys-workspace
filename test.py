"""
Product Information Extractor — Streamlit UI
Run: streamlit run app.py
"""

import os
import json
import base64
import requests
import streamlit as st
from PIL import Image

# ─── CONFIG ──────────────────────────────────────────────────────────────────
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
MODEL = "qwen/qwen-2-vl-7b-instruct"
API_URL = "https://openrouter.ai/api/v1/chat/completions"

SYSTEM_PROMPT = """You are a product information extraction assistant.
Given a product image, extract ALL available information and return ONLY a valid JSON object.
No markdown, no explanation — just raw JSON.

Extract fields such as (include only what is visible):
- product_name
- brand
- model / sku
- price
- currency
- category
- description
- ingredients / materials
- nutritional_info (if food)
- weight / volume / dimensions
- quantity / units
- barcode / upc / ean
- country_of_origin
- manufacturer
- warnings
- certifications
- expiry_date / best_before
- color / variant
- tags (list of keywords)
- confidence_score (0-1, your confidence in the extraction)
"""
# ─────────────────────────────────────────────────────────────────────────────

# ─── PAGE SETUP ──────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Product Info Extractor",
    page_icon="🔍",
    layout="wide",
)

# ─── CUSTOM CSS ──────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Syne:wght@400;700;800&family=DM+Mono:wght@400;500&display=swap');

html, body, [class*="css"] {
    font-family: 'Syne', sans-serif;
}

/* Background */
.stApp {
    background: #0d0d0d;
    color: #f0ece3;
}

/* Hide default header */
header[data-testid="stHeader"] { background: transparent; }

/* Title */
.hero-title {
    font-size: 3rem;
    font-weight: 800;
    letter-spacing: -1px;
    background: linear-gradient(135deg, #f0ece3 30%, #c8ff00 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    margin-bottom: 0.2rem;
}
.hero-sub {
    color: #666;
    font-size: 1rem;
    margin-bottom: 2rem;
    letter-spacing: 0.05em;
}

/* Upload box */
[data-testid="stFileUploader"] {
    background: #161616;
    border: 1.5px dashed #333;
    border-radius: 12px;
    padding: 1rem;
    transition: border-color 0.2s;
}
[data-testid="stFileUploader"]:hover { border-color: #c8ff00; }

/* Extract button */
div.stButton > button {
    background: #c8ff00;
    color: #0d0d0d;
    font-family: 'Syne', sans-serif;
    font-weight: 700;
    font-size: 1rem;
    padding: 0.7rem 2.5rem;
    border: none;
    border-radius: 8px;
    cursor: pointer;
    width: 100%;
    letter-spacing: 0.05em;
    transition: opacity 0.2s, transform 0.1s;
}
div.stButton > button:hover { opacity: 0.85; transform: translateY(-1px); }
div.stButton > button:active { transform: translateY(0); }

/* API key input */
[data-testid="stTextInput"] input {
    background: #161616;
    color: #f0ece3;
    border: 1.5px solid #2a2a2a;
    border-radius: 8px;
    font-family: 'DM Mono', monospace;
    font-size: 0.85rem;
}
[data-testid="stTextInput"] input:focus { border-color: #c8ff00; }

/* JSON output box */
.json-block {
    background: #111;
    border: 1px solid #222;
    border-left: 3px solid #c8ff00;
    border-radius: 10px;
    padding: 1.2rem 1.5rem;
    font-family: 'DM Mono', monospace;
    font-size: 0.82rem;
    color: #c8ff00;
    overflow-x: auto;
    white-space: pre-wrap;
    word-break: break-word;
    line-height: 1.7;
}

/* Field cards */
.field-card {
    background: #161616;
    border: 1px solid #222;
    border-radius: 10px;
    padding: 0.8rem 1rem;
    margin-bottom: 0.6rem;
}
.field-label {
    font-size: 0.7rem;
    color: #555;
    text-transform: uppercase;
    letter-spacing: 0.1em;
    margin-bottom: 0.2rem;
}
.field-value {
    font-size: 0.95rem;
    color: #f0ece3;
    font-weight: 500;
}

/* Confidence bar */
.conf-bar-bg {
    background: #222;
    border-radius: 99px;
    height: 6px;
    margin-top: 6px;
}
.conf-bar-fill {
    background: #c8ff00;
    border-radius: 99px;
    height: 6px;
    transition: width 0.8s ease;
}

/* Divider */
hr { border-color: #1e1e1e; }

/* Metric */
[data-testid="metric-container"] {
    background: #161616;
    border: 1px solid #222;
    border-radius: 10px;
    padding: 0.5rem 1rem;
}
</style>
""", unsafe_allow_html=True)


# ─── HELPERS ─────────────────────────────────────────────────────────────────
def encode_image_bytes(img_bytes: bytes, mime: str = "image/png") -> str:
    return base64.b64encode(img_bytes).decode("utf-8")


def call_qwen(b64: str, mime: str, api_key: str) -> dict:
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                    {"type": "text", "text": "Extract all product information from this image and return as JSON."},
                ],
            },
        ],
        "max_tokens": 2048,
        "temperature": 0.1,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    resp = requests.post(API_URL, headers=headers, json=payload, timeout=60)
    if resp.status_code != 200:
        raise RuntimeError(f"API error {resp.status_code}: {resp.text}")

    raw = resp.json()["choices"][0]["message"]["content"].strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"raw_response": raw, "parse_error": "Model did not return valid JSON"}


def render_field(label: str, value) -> str:
    if isinstance(value, (dict, list)):
        value = json.dumps(value, indent=2)
    return f"""
    <div class="field-card">
        <div class="field-label">{label.replace('_', ' ')}</div>
        <div class="field-value">{value}</div>
    </div>
    """


# ─── LAYOUT ──────────────────────────────────────────────────────────────────
st.markdown('<div class="hero-title">Product Scanner</div>', unsafe_allow_html=True)
st.markdown('<div class="hero-sub">Upload a product image → get structured JSON data instantly using Qwen Vision AI</div>', unsafe_allow_html=True)
st.markdown("---")

left_col, right_col = st.columns([1, 1], gap="large")

with left_col:
    st.markdown("#### 🖼️ Upload Image")
    uploaded = st.file_uploader(
        "Drag & drop or click to browse",
        type=["png", "jpg", "jpeg", "webp"],
        label_visibility="collapsed",
    )

    if uploaded:
        img = Image.open(uploaded)
        st.image(img, use_container_width=True, caption=uploaded.name)
        st.caption(f"📄 {uploaded.name} · {uploaded.size // 1024} KB · {img.size[0]}×{img.size[1]}px")

    st.markdown("#### 🔑 API Key")
    api_key_input = st.text_input(
        "OpenRouter API Key",
        value=OPENROUTER_API_KEY,
        type="password",
        placeholder="sk-or-...",
        label_visibility="collapsed",
        help="Get a free key at https://openrouter.ai/",
    )
    st.caption("🔗 Get a free key at [openrouter.ai](https://openrouter.ai/)")

    extract_btn = st.button("⚡ Extract Product Info", disabled=not uploaded)


with right_col:
    st.markdown("#### 📦 Extracted Information")

    if "result" not in st.session_state:
        st.session_state.result = None
        st.session_state.raw_json = ""

    if extract_btn and uploaded:
        if not api_key_input or api_key_input == "YOUR_API_KEY_HERE":
            st.error("❌ Please enter a valid OpenRouter API key.")
        else:
            with st.spinner("🔍 Analyzing image with Qwen Vision..."):
                try:
                    mime_map = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp"}
                    ext = uploaded.name.rsplit(".", 1)[-1].lower()
                    mime = mime_map.get(ext, "image/png")
                    img_bytes = uploaded.getvalue()
                    b64 = encode_image_bytes(img_bytes, mime)
                    result = call_qwen(b64, mime, api_key_input)
                    st.session_state.result = result
                    st.session_state.raw_json = json.dumps(result, indent=2, ensure_ascii=False)
                    st.success("✅ Extraction complete!")
                except Exception as e:
                    st.error(f"❌ Error: {e}")

    if st.session_state.result:
        data = st.session_state.result

        # Tabs: Cards view | Raw JSON
        tab1, tab2 = st.tabs(["🃏 Cards View", "{ } Raw JSON"])

        with tab1:
            # Confidence score at top
            conf = data.get("confidence_score", None)
            if conf is not None:
                pct = int(float(conf) * 100)
                st.markdown(f"""
                <div class="field-card">
                    <div class="field-label">Confidence Score</div>
                    <div class="field-value">{pct}%</div>
                    <div class="conf-bar-bg"><div class="conf-bar-fill" style="width:{pct}%"></div></div>
                </div>
                """, unsafe_allow_html=True)

            # Priority fields first
            priority = ["product_name", "brand", "category", "price", "currency",
                        "model", "sku", "weight", "volume", "dimensions", "quantity",
                        "description", "color", "variant", "country_of_origin",
                        "manufacturer", "barcode", "upc", "ean",
                        "expiry_date", "best_before", "warnings", "certifications",
                        "ingredients", "materials", "nutritional_info", "tags"]

            shown = set()
            for key in priority:
                if key in data and key != "confidence_score":
                    st.markdown(render_field(key, data[key]), unsafe_allow_html=True)
                    shown.add(key)

            # Remaining fields
            for key, val in data.items():
                if key not in shown and key != "confidence_score":
                    st.markdown(render_field(key, val), unsafe_allow_html=True)

        with tab2:
            st.markdown(
                f'<div class="json-block">{st.session_state.raw_json}</div>',
                unsafe_allow_html=True,
            )
            st.download_button(
                label="⬇️ Download JSON",
                data=st.session_state.raw_json,
                file_name="product_info.json",
                mime="application/json",
            )

    else:
        st.markdown("""
        <div style="border:1.5px dashed #222; border-radius:12px; padding:3rem; text-align:center; color:#444;">
            <div style="font-size:2.5rem;">📸</div>
            <div style="margin-top:0.5rem; font-size:0.9rem;">Upload an image and click Extract to see results here</div>
        </div>
        """, unsafe_allow_html=True)