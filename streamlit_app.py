import hmac
import os
import tempfile

import edge_tts
import numpy as np
import streamlit as st
from moviepy import AudioFileClip, VideoClip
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

CSS = """
<style>
.stApp {background: linear-gradient(160deg, #0f0c29, #302b63 55%, #6a1b6e);}
.stApp h1, .stApp label p {color: #fff; direction: rtl; text-align: right;}
.stApp h1 {text-align: center;}
.stButton button, .stDownloadButton button {
  width: 100%; border: 0; border-radius: 14px; padding: .8rem;
  background: linear-gradient(90deg, #ff4e88, #ff9a3c); color: #fff; font-weight: bold;}
</style>
"""


def prepare(file):
    """صورة أكبر قليلاً من الشاشة حتى يمكن تحريكها."""
    image = ImageOps.exif_transpose(Image.open(file)).convert("RGB")
    return ImageOps.fit(image, (int(W * 1.2), int(H * 1.2)))


def moving_frame(image, index, progress):
    """تقريب في صورة وتبعيد في التالية."""
    p = progress if index % 2 == 0 else 1 - progress
    scale = 1 - 0.16 * p
    cw, ch = image.width * scale, image.height * scale
    x, y = (image.width - cw) / 2, (image.height - ch) / 2
    return image.resize((W, H), Image.BILINEAR, box=(x, y, x + cw, y + ch))


def make_video(images, audio_path, folder):
    audio = AudioFileClip(audio_path)
    part = audio.duration / len(images)

    def frame(t):
        i = min(int(t / part), len(images) - 1)
        local = t - i * part
        current = moving_frame(images[i], i, min(local / part, 1))
        if i > 0 and local < FADE:
            previous = moving_frame(images[i - 1], i - 1, 1)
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
    """يكتب الإعلان لصاحب الموقع فقط، بعد التحقق من كلمة السر."""
    password = secret("APP_PASSWORD")
    typed = st.session_state.get("password", "")
    idea = st.session_state.get("idea", "").strip()
    if not password:
        st.session_state.note = "لم تُضبط APP_PASSWORD في إعدادات Secrets"
    elif not secret("GEMINI_API_KEY"):
        st.session_state.note = "لم يُضبط GEMINI_API_KEY في إعدادات Secrets"
    elif not hmac.compare_digest(typed.encode(), str(password).encode()):
        st.session_state.note = "كلمة السر غير صحيحة"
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


st.markdown(CSS, unsafe_allow_html=True)
st.title("🎬 صانع الفيديو")
files = st.file_uploader("الصور (حتى 6)", type=["jpg", "jpeg", "png"],
                         accept_multiple_files=True)
with st.expander("🔒 الكاتب الذكي (لصاحب الموقع)"):
    st.text_input("كلمة السر", type="password", key="password")
    st.text_input("فكرة الإعلان", max_chars=200, key="idea")
    st.button("✍️ اكتب النص", on_click=write_ad)
    if st.session_state.get("note"):
        st.info(st.session_state.note)
text = st.text_area("نص الإعلان", max_chars=400, key="ad")
voice = st.selectbox("الصوت", list(VOICES))
speed = st.slider("سرعة الكلام %", -30, 30, 0)
own = st.file_uploader("أو ارفع تسجيلك الصوتي (أفضل جودة)", type=["mp3", "m4a", "wav", "ogg"])

if st.button("✨ اصنع الفيديو"):
    if not files:
        st.warning("ارفع صورة واحدة على الأقل")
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
                    path = os.path.join(folder, "voice.mp3")
                    edge_tts.Communicate(text.strip(), VOICES[voice],
                                         rate=f"{speed:+d}%").save_sync(path)
                data = make_video([prepare(f) for f in files[:6]], path, folder)
            st.video(data)
            st.download_button("⬇️ تنزيل الفيديو", data, "video.mp4", "video/mp4")
        except Exception as error:
            st.error(f"حدث خطأ: {error}")
