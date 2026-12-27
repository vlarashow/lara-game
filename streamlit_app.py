import os
import tempfile

import edge_tts
import streamlit as st
from moviepy import AudioFileClip, ColorClip, ImageClip

W, H = 720, 1280
VOICES = {"صوت رجل": "ar-SA-HamedNeural", "صوت امرأة": "ar-SA-ZariyahNeural"}


def make_video(text, voice, image, folder):
    audio_path = os.path.join(folder, "audio.mp3")
    edge_tts.Communicate(text, voice).save_sync(audio_path)
    audio = AudioFileClip(audio_path)

    if image is None:
        clip = ColorClip(size=(W, H), color=(30, 40, 90))
    else:
        image_path = os.path.join(folder, "image" + os.path.splitext(image.name)[1])
        with open(image_path, "wb") as file:
            file.write(image.getvalue())
        clip = ImageClip(image_path)
        clip = clip.resized(max(W / clip.w, H / clip.h))
        clip = clip.cropped(x_center=clip.w / 2, y_center=clip.h / 2, width=W, height=H)

    output = os.path.join(folder, "video.mp4")
    video = clip.with_duration(audio.duration).with_audio(audio)
    video.write_videofile(output, fps=24, codec="libx264", audio_codec="aac", logger=None)
    audio.close()
    with open(output, "rb") as file:
        return file.read()


st.title("صانع الفيديو")
text = st.text_area("نص الإعلان", max_chars=300)
voice = st.selectbox("الصوت", list(VOICES))
image = st.file_uploader("صورة الخلفية (اختياري)", type=["jpg", "jpeg", "png"])

if st.button("اصنع الفيديو"):
    if not text.strip():
        st.warning("اكتب النص أولاً")
    else:
        try:
            with st.spinner("جاري صنع الفيديو..."), tempfile.TemporaryDirectory() as folder:
                data = make_video(text.strip(), VOICES[voice], image, folder)
            st.video(data)
            st.download_button("تنزيل الفيديو", data, "video.mp4", "video/mp4")
        except Exception as error:
            st.error(f"حدث خطأ: {error}")
