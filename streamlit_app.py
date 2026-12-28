import base64
import html
import os
import re
import tempfile
import time
import wave
from urllib.parse import quote

import edge_tts
import numpy as np
import requests
import streamlit as st
from google.auth.transport.requests import Request
from google.oauth2 import id_token
from moviepy import AudioFileClip, VideoClip, VideoFileClip
from PIL import Image, ImageOps

W, H, FADE = 720, 1280, 0.6
VOICES = {
    "مصري - امرأة (سلمى)": "ar-EG-SalmaNeural",
    "مصري - رجل (شاكر)": "ar-EG-ShakirNeural",
    "سعودي - امرأة (زارية)": "ar-SA-ZariyahNeural",
    "سعودي - رجل (حامد)": "ar-SA-HamedNeural",
    "إماراتي - امرأة (فاطمة)": "ar-AE-FatimaNeural",
    "إماراتي - رجل (حمدان)": "ar-AE-HamdanNeural",
}

PROJECT = "lara-show"
ADMIN_UID = "EkR92IGfg8QbwR3TPZ1a4qtvo5m1"
API_KEY = "AIzaSyAVP8GeK3LGTMum57hFFN6WEHKE-tvOKVQ"  # مفتاح Firebase العام، نفسه في الموقع
SITE_URL = "https://vlarashow.github.io/lara-game/"
DB = (f"https://firestore.googleapis.com/v1/projects/{PROJECT}"
      "/databases/(default)/documents")
DOC = DB + "/site/videoApp"
DEFAULTS = {
    "bg": "#09060f", "panel": "#160f22", "button": "#7c3aed",
    "title": "🎬 صانع الفيديو Lara.vo", "make": "✨ اصنع الفيديو",
    "write": "✍️ اكتب النص", "download": "⬇️ تنزيل الفيديو",
    "share": "📤 مشاركة التطبيق",
    "support": "🛟 الدعم", "manage": "⚙️ الإدارة",
}


@st.cache_data(ttl=60)
def load_settings():
    settings = dict(DEFAULTS)
    try:
        reply = requests.get(DOC, params={"key": API_KEY}, timeout=8)
        if reply.ok:
            for name, value in reply.json().get("fields", {}).items():
                if name in settings:
                    settings[name] = value.get("stringValue") or settings[name]
    except (requests.RequestException, ValueError):
        pass
    for name in ("bg", "panel", "button"):
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", settings[name]):
            settings[name] = DEFAULTS[name]
    return settings


def check_login():
    """يتحقق من حساب موقع لارا، ومن الحظر والتوثيق."""
    token = st.query_params.get("lt")
    if not token:
        return
    del st.query_params["lt"]
    for name in ("user", "token", "login_error"):
        st.session_state.pop(name, None)
    try:
        claims = id_token.verify_firebase_token(token, Request(), audience=PROJECT)
        provider = claims.get("firebase", {}).get("sign_in_provider")
        if (claims.get("iss") != f"https://securetoken.google.com/{PROJECT}"
                or provider == "anonymous"):
            return
        uid = claims["sub"]
        auth = {"Authorization": f"Bearer {token}"}
        ban = requests.get(f"{DB}/banned/{uid}", headers=auth, timeout=8)
        if ban.status_code == 200:
            st.session_state.login_error = "حسابك محظور من استخدام التطبيق"
            return
        profile = requests.get(f"{DB}/users/{uid}", headers=auth, timeout=8)
        if ban.status_code != 404 or profile.status_code not in (200, 404):
            st.session_state.login_error = "تعذر التحقق من الحساب، أعد فتح التطبيق"
            return
        fields = profile.json().get("fields", {}) if profile.ok else {}
    except Exception:
        st.session_state.login_error = "تعذر تسجيل الدخول، أعد فتح التطبيق"
        return
    st.session_state.token = token
    st.session_state.user = {
        "uid": uid, "expires": claims["exp"],
        "name": claims.get("name") or claims.get("email", "مستخدم").split("@")[0],
        "verified": fields.get("isVerified", {}).get("booleanValue", False),
    }


def current_user():
    user = st.session_state.get("user")
    return user if user and time.time() < user["expires"] else None


def is_admin():
    user = current_user()
    return bool(user) and user["uid"] == ADMIN_UID


def save_settings(values):
    if not is_admin():
        return "انتهت الجلسة، أعد فتح التطبيق من موقع لارا"
    try:
        reply = requests.patch(
            DOC, timeout=8,
            headers={"Authorization": f"Bearer {st.session_state.token}"},
            json={"fields": {k: {"stringValue": v} for k, v in values.items()}})
    except requests.RequestException:
        return "تعذر الاتصال، حاول مرة أخرى"
    if not reply.ok:
        return f"تعذر الحفظ ({reply.status_code}): راجع قواعد Firestore"
    load_settings.clear()
    return ""


def style(c):
    b = c["button"]
    return f"""<style>
@import url('https://fonts.googleapis.com/css2?family=Aref+Ruqaa:wght@700&family=Cairo:wght@400;700;900&display=swap');
.stApp {{background: radial-gradient(900px 420px at 50% 0, {b}33, transparent), {c['bg']}; color: #f4ecff;}}
.stApp, .stApp p, .stApp label, .stApp input, .stApp textarea, .stApp button
  {{font-family: 'Cairo', sans-serif;}}
header[data-testid="stHeader"] {{background: transparent;}}
.stApp label p {{direction: rtl; text-align: right; font-weight: 700;}}
.brand {{direction: rtl; display: flex; align-items: center; justify-content: space-between;
  gap: .6rem; padding: .7rem 1rem; border-bottom: 1px solid {b}66;}}
.brand b {{font-family: 'Aref Ruqaa', serif; font-size: 1.5rem;}}
.stApp h1 {{text-align: center; direction: rtl; font-family: 'Aref Ruqaa', serif; font-size: 2.2rem;}}
[data-testid="stExpander"] details, [data-testid="stForm"],
[data-testid="stFileUploaderDropzone"]
  {{background: {c['panel']}ee !important; border: 1px solid {b}55 !important; border-radius: 24px;}}
.stTextInput input, .stTextArea textarea, [data-baseweb="select"] > div
  {{background: #00000099 !important; color: #f4ecff !important; border-radius: 16px;}}
.stButton button, .stDownloadButton button, .stLinkButton a, .stFormSubmitButton button,
[data-testid="stFileUploaderDropzone"] button {{
  border-radius: 16px; border: 1px solid {b}88; background: {b}26; color: #f4ecff; font-weight: 900;}}
.stButton button, .stDownloadButton button, .stLinkButton a, .stFormSubmitButton button {{
  width: 100%; padding: .8rem; background: linear-gradient(135deg, {b}, {b}bb);
  box-shadow: 0 8px 22px {b}55;}}
</style>
<div class="brand"><b>Lara.vo</b></div>"""


# أصوات Gemini الطبيعية: (اسم الصوت، صوت احتياطي)
PRO_VOICES = {
    "امرأة - واثقة": ("Kore", "ar-SA-ZariyahNeural"),
    "امرأة - ناعمة": ("Aoede", "ar-SA-ZariyahNeural"),
    "رجل - رصين": ("Charon", "ar-SA-HamedNeural"),
    "رجل - حيوي": ("Puck", "ar-SA-HamedNeural"),
}
DIALECTS = ["العربية الفصحى", "اللهجة العراقية", "اللهجة الخليجية", "اللهجة المصرية"]
STYLES = {
    "إعلان حماسي": "energetic, confident commercial voice-over",
    "هادئ وفخم": "calm, warm, premium brand narration",
    "ودود": "friendly, natural, conversational",
}
MAX_VIDEO_MB = 20  # أقصى حجم للفيديو المرفق
USER_LIMIT = 5    # أصوات احترافية لكل مستخدم يومياً
DAILY_LIMIT = 15  # لكل الزوار معاً، لحماية حصتك


@st.cache_resource
def usage():
    return {"day": "", "count": 0, "users": {}}


def today_usage():
    count = usage()
    today = time.strftime("%Y-%m-%d")
    if count["day"] != today:
        count.update(day=today, count=0, users={})
    return count


def remaining():
    """المتبقي للمستخدم الحالي من الأصوات الاحترافية اليوم."""
    count = today_usage()
    used = count["users"].get(current_user()["uid"], 0)
    return max(0, min(USER_LIMIT - used, DAILY_LIMIT - count["count"]))


def pro_speech(text, voice, dialect, style, path):
    """يولّد صوتاً طبيعياً بـ Gemini، ويعيد False إذا تعذر."""
    st.session_state.tts_error = ""
    key = secret("GEMINI_API_KEY")
    if not key:
        st.session_state.tts_error = "GEMINI_API_KEY غير موجود في Secrets"
        return False
    if not is_admin() and remaining() <= 0:
        return False
    body = {
        "contents": [{"role": "user", "parts": [{
            "text": text,
            "speechMetadata": {"style": f"{STYLES[style]}, speaking {dialect}"},
        }]}],
        "generationConfig": {"responseModalities": ["AUDIO"],
                             "speechConfig": {"voiceConfig": {"voice": voice}}},
    }
    for model in ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"):
        try:
            # طلب مباشر إلى v1beta، فأصوات 3.8 غير مقبولة في v1
            reply = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": key}, json=body, timeout=90)
            if not reply.ok:
                raise RuntimeError(f"{reply.status_code} {reply.text}")
            part = reply.json()["candidates"][0]["content"]["parts"][0]
            data = base64.b64decode(part["inlineData"]["data"])
            if data[:4] == b"RIFF":
                with open(path, "wb") as file:
                    file.write(data)
            else:
                with wave.open(path, "wb") as file:
                    file.setnchannels(1)
                    file.setsampwidth(2)
                    file.setframerate(24000)
                    file.writeframes(data)
            if not is_admin():
                count, uid = today_usage(), current_user()["uid"]
                count["count"] += 1
                count["users"][uid] = count["users"].get(uid, 0) + 1
            return True
        except Exception as error:
            print("TTS", model, error)
            st.session_state.tts_error += f"{model}: {str(error)[:250]}\n\n"
    return False


def prepare(file, folder, index):
    """صورة أكبر قليلاً من الشاشة، أو مقطع فيديو."""
    extension = os.path.splitext(file.name)[1].lower()
    if extension in (".mp4", ".mov"):
        path = os.path.join(folder, f"clip{index}{extension}")
        with open(path, "wb") as target:
            target.write(file.getvalue())
        return VideoFileClip(path, audio=False)
    image = ImageOps.exif_transpose(Image.open(file)).convert("RGB")
    return ImageOps.fit(image, (int(W * 1.2), int(H * 1.2)))


def moving_frame(image, index, progress):
    """تقريب في صورة وتبعيد في التالية."""
    p = progress if index % 2 == 0 else 1 - progress
    scale = 1 - 0.16 * p
    cw, ch = image.width * scale, image.height * scale
    x, y = (image.width - cw) / 2, (image.height - ch) / 2
    return image.resize((W, H), Image.BILINEAR, box=(x, y, x + cw, y + ch))


def scene(item, index, local, part):
    if isinstance(item, Image.Image):
        return moving_frame(item, index, min(local / part, 1))
    moment = local % max(item.duration - 0.05, 0.05)
    return ImageOps.fit(Image.fromarray(item.get_frame(moment)).convert("RGB"), (W, H))


def make_video(images, audio_path, folder):
    audio = AudioFileClip(audio_path)
    part = audio.duration / len(images)

    def frame(t):
        i = min(int(t / part), len(images) - 1)
        local = t - i * part
        current = scene(images[i], i, local, part)
        if i > 0 and local < FADE:
            previous = scene(images[i - 1], i - 1, part, part)
            current = Image.blend(previous, current, local / FADE)
        return np.asarray(current)

    output = os.path.join(folder, "video.mp4")
    video = VideoClip(frame, duration=audio.duration).with_audio(audio)
    video.write_videofile(output, fps=24, codec="libx264", audio_codec="aac",
                          preset="veryfast", logger=None)
    audio.close()
    with open(output, "rb") as file:
        return file.read()


def secret(name, default=""):
    try:
        return st.secrets.get(name, default)
    except Exception:
        return default


def write_ad():
    """يكتب الإعلان لمشرف موقع لارا فقط."""
    idea = st.session_state.get("idea", "").strip()
    if not is_admin():
        st.session_state.note = "هذه الميزة للمشرف فقط"
    elif not secret("GEMINI_API_KEY"):
        st.session_state.note = "لم يُضبط GEMINI_API_KEY في إعدادات Secrets"
    elif not idea:
        st.session_state.note = "اكتب الفكرة أولاً"
    else:
        try:
            from google import genai

            client = genai.Client(api_key=secret("GEMINI_API_KEY"))
            reply = client.models.generate_content(
                model=secret("GEMINI_MODEL", "gemini-3.5-flash-lite"),
                contents="اكتب نص إعلان صوتي قصير وجذاب بالعربية، من 3 جمل، "
                         f"دون رموز أو عناوين، عن: {idea}",
            )
            st.session_state.ad = reply.text.strip()[:400]
            st.session_state.note = "تمت الكتابة، راجع النص في الأسفل"
        except Exception as error:
            st.session_state.note = f"تعذرت الكتابة: {error}"


check_login()
cfg = load_settings()
st.markdown(style(cfg), unsafe_allow_html=True)
user = current_user()
if not user:
    st.title(cfg["title"])
    st.warning(st.session_state.get("login_error")
               or "سجّل الدخول بحسابك في موقع لارا، ثم افتح التطبيق من داخله")
    st.link_button("الذهاب إلى موقع لارا", SITE_URL)
    st.stop()

admin = user["uid"] == ADMIN_UID
english = False
if admin:
    left, right = st.columns(2)
    english = left.toggle("English", key="english")
    right.link_button(cfg["support"], SITE_URL)


def t(arabic, other):
    return other if english else arabic


def label(name, other):
    return other if english else cfg[name]


mark = " ✅" if user["verified"] else ""
st.markdown(f'<p style="text-align:center">👤 {html.escape(user["name"])}{mark}</p>',
            unsafe_allow_html=True)
st.title(label("title", "🎬 Lara.vo Video Maker"))
files = st.file_uploader(t("صور أو فيديو (حتى 6)", "Images or videos (up to 6)"),
                         type=["jpg", "jpeg", "png", "mp4", "mov"],
                         accept_multiple_files=True)
if admin:
    with st.expander(label("manage", "⚙️ Manage")):
        st.text_input(t("فكرة الإعلان", "Ad idea"), max_chars=200, key="idea")
        st.button(label("write", "✍️ Write text"), on_click=write_ad)
        if st.session_state.get("note"):
            st.info(st.session_state.note)
        st.divider()
        with st.form("settings"):
            new = {
                "bg": st.color_picker("لون الخلفية", cfg["bg"]),
                "panel": st.color_picker("لون الخانات", cfg["panel"]),
                "button": st.color_picker("لون الأزرار", cfg["button"]),
            }
            for name, caption in [("title", "العنوان"), ("make", "زر صنع الفيديو"),
                                ("write", "زر كتابة النص"), ("download", "زر التنزيل"),
                                ("share", "زر المشاركة"), ("support", "زر الدعم"),
                                ("manage", "زر الإدارة")]:
                new[name] = st.text_input(caption, cfg[name], max_chars=50)
            save = st.form_submit_button("حفظ")
            reset = st.form_submit_button("الألوان والأسماء الأصلية")
        if save or reset:
            error = save_settings(DEFAULTS if reset else new)
            if error:
                st.error(error)
            else:
                st.rerun()
text = st.text_area(t("نص الإعلان", "Ad text"), max_chars=400, key="ad")
voice = st.selectbox(t("الصوت", "Voice"), list(PRO_VOICES))
dialect = st.selectbox(t("اللهجة", "Dialect"), DIALECTS)
tone = st.selectbox(t("أسلوب الأداء", "Style"), list(STYLES))
own = st.file_uploader(t("أو ارفع تسجيلك الصوتي (أفضل جودة)", "Or upload your recording"), type=["mp3", "m4a", "wav", "ogg"])

counter = st.empty()


def show_remaining():
    if not admin:
        counter.caption(f"🎙️ المتبقي لك اليوم: {remaining()} من {USER_LIMIT} أصوات احترافية")


show_remaining()

if st.button(label("make", "✨ Make video")):
    if not files:
        st.warning("ارفع صورة أو فيديو على الأقل")
    elif any(f.name.lower().endswith((".mp4", ".mov")) and f.size > MAX_VIDEO_MB * 1024 * 1024
             for f in files[:6]):
        st.warning(f"حجم كل فيديو يجب ألا يتجاوز {MAX_VIDEO_MB} ميغابايت")
    elif not (own or text.strip()):
        st.warning("اكتب النص أو ارفع تسجيلاً")
    else:
        try:
            with st.spinner("جاري صنع الفيديو..."), tempfile.TemporaryDirectory() as folder:
                if own:
                    path = os.path.join(folder, "own" + os.path.splitext(own.name)[1])
                    with open(path, "wb") as file:
                        file.write(own.getvalue())
                else:
                    name, backup = PRO_VOICES[voice]
                    path = os.path.join(folder, "voice.wav")
                    if not pro_speech(text.strip(), name, dialect, tone, path):
                        st.info("الصوت الاحترافي غير متاح الآن، استُخدم الصوت العادي")
                        if is_admin():
                            st.code(st.session_state.tts_error, language=None, wrap_lines=True)
                        path = os.path.join(folder, "voice.mp3")
                        edge_tts.Communicate(text.strip(), backup).save_sync(path)
                items = [prepare(f, folder, i) for i, f in enumerate(files[:6])]
                data = make_video(items, path, folder)
                for item in items:
                    item.close()
            show_remaining()
            st.video(data)
            st.download_button(label("download", "⬇️ Download"), data, "video.mp4", "video/mp4")
        except Exception as error:
            st.error(f"حدث خطأ: {error}")

st.link_button(label("share", "📤 Share"), "https://wa.me/?text=" + quote(SITE_URL))
st.code(SITE_URL, language=None)
