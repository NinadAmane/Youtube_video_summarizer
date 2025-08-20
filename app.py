import streamlit as st
import os
import uuid
from dotenv import load_dotenv
import google.generativeai as genai
from urllib.parse import urlparse, parse_qs
from typing import Optional, List

# NOTE: We lazy-import heavy/optional deps (whisper, yt_dlp) inside functions
# to keep Streamlit Cloud deploys lighter when only transcript-based flow is used.

# -----------------------
# Config: API key loading
# -----------------------

def _load_api_key() -> Optional[str]:
    # Prefer Streamlit secrets on Streamlit Cloud
    try:
        key = st.secrets.get("GOOGLE_API_KEY")  # type: ignore[attr-defined]
    except Exception:
        key = None
    if not key:
        load_dotenv()
        key = os.getenv("GOOGLE_API_KEY")
    return key

API_KEY = _load_api_key()
if not API_KEY:
    st.warning("GOOGLE_API_KEY not set. Add it to Streamlit Secrets or a local .env file.")
else:
    genai.configure(api_key=API_KEY)

# -----------------------
# Prompt
# -----------------------

PROMPT = """You are an expert video summarizer. Your task is to analyze the full transcript of a YouTube video and generate a clear, concise summary of the key points discussed.

Please follow these instructions:

- Summarize the video in bullet points or numbered lists.
- Highlight the most important information, facts, or insights.
- Avoid filler or redundant content.
- Keep the summary within 700 words.
- Use simple and readable language.

Transcript starts here:
"""

# -----------------------
# Utilities
# -----------------------

def get_video_id(youtube_url: str) -> Optional[str]:
    query = urlparse(youtube_url)
    if query.hostname == 'youtu.be':
        return query.path[1:]
    if query.hostname in ('www.youtube.com', 'youtube.com', 'm.youtube.com'):
        if query.path == '/watch':
            return parse_qs(query.query).get('v', [None])[0]
        if query.path.startswith('/embed/'):
            return query.path.split('/')[2]
        if query.path.startswith('/shorts/'):
            return query.path.split('/')[2]
    return None


def fetch_transcript_text(video_id: str, target_lang: str = "en") -> Optional[str]:
    """Try to fetch transcript using youtube-transcript-api. Returns joined text or None."""
    try:
        from youtube_transcript_api import YouTubeTranscriptApi, TranscriptsDisabled, NoTranscriptFound
    except Exception:
        st.error("youtube-transcript-api is not installed. Add it to requirements.txt.")
        return None

    try:
        # Try transcript in target language or an auto-translated transcript
        transcripts: List[dict] = []
        try:
            transcripts = YouTubeTranscriptApi.get_transcript(video_id, languages=[target_lang])
        except NoTranscriptFound:
            # Try auto-generated translated transcript
            transcript_list = YouTubeTranscriptApi.list_transcripts(video_id)
            try:
                transcript = transcript_list.find_transcript([target_lang])
            except Exception:
                # Try translation to target language from any available
                try:
                    transcript = transcript_list.find_manually_created_transcript(transcript_list._manually_created_transcripts.keys())
                except Exception:
                    transcript = None
            if transcript and transcript.is_translatable:
                transcripts = transcript.translate(target_lang).fetch()
            else:
                raise NoTranscriptFound
        text = " ".join([seg.get("text", "") for seg in transcripts])
        return text.strip() or None
    except TranscriptsDisabled:
        return None
    except Exception:
        return None


def fetch_auto_captions_via_ytdlp(video_url: str, lang: str = "en") -> Optional[str]:
    """Fetch auto-captions (VTT) using yt-dlp without downloading audio. Returns plain text or None.
    This path works on Streamlit Cloud (no FFmpeg required).
    """
    try:
        from yt_dlp import YoutubeDL
    except Exception:
        return None

    temp_dir = os.path.join("temp_captions")
    os.makedirs(temp_dir, exist_ok=True)
    base = str(uuid.uuid4())
    outtmpl = os.path.join(temp_dir, f"{base}.%(ext)s")

    ydl_opts = {
        'skip_download': True,
        'writesubtitles': True,
        'writeautomaticsub': True,
        'subtitlesformat': 'vtt/best',
        'subtitleslangs': [lang],
        'outtmpl': outtmpl,
        'quiet': True,
        'no_warnings': True,
    }
    vtt_path = None
    try:
        with YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(video_url, download=True)
            # Try to find a generated VTT file in temp_dir
            for fname in os.listdir(temp_dir):
                if fname.startswith(base) and fname.endswith('.vtt'):
                    vtt_path = os.path.join(temp_dir, fname)
                    break
        if not vtt_path or not os.path.exists(vtt_path):
            return None
        # Minimal VTT to text conversion (drop headers, timestamps, cues)
        text_lines: List[str] = []
        with open(vtt_path, 'r', encoding='utf-8', errors='ignore') as f:
            for line in f:
                s = line.strip()
                if not s:
                    continue
                if s.startswith("WEBVTT"):
                    continue
                if "-->" in s:  # timestamp line
                    continue
                if s.isdigit():  # cue number
                    continue
                text_lines.append(s)
        plain = " ".join(text_lines).strip()
        return plain or None
    except Exception:
        return None
    finally:
        # Cleanup temp files
        try:
            for fname in os.listdir(temp_dir):
                if fname.startswith(base):
                    try:
                        os.remove(os.path.join(temp_dir, fname))
                    except Exception:
                        pass
        except Exception:
            pass


def generate_gemini_content(transcript_text: str, prompt: str) -> str:
    model = genai.GenerativeModel("gemini-1.5-flash")
    response = model.generate_content(prompt + transcript_text)
    return response.text


def download_audio_to_mp3(video_url: str, output_dir: str = "downloads") -> Optional[str]:
    """Download best audio and convert to mp3 using yt-dlp + FFmpeg. Returns path or None.
    Requires FFmpeg available on PATH. Not suitable for Streamlit Cloud deploys.
    """
    try:
        from yt_dlp import YoutubeDL
    except Exception:
        st.error("yt-dlp is not installed. Add it to requirements.txt.")
        return None

    os.makedirs(output_dir, exist_ok=True)
    unique_id = str(uuid.uuid4())
    # IMPORTANT: do not include extension in outtmpl when using FFmpegExtractAudio
    outtmpl = os.path.join(output_dir, f"{unique_id}.%(ext)s")

    ydl_opts = {
        'format': 'bestaudio/best',
        'outtmpl': outtmpl,
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '192',
        }],
    }
    try:
        with YoutubeDL(ydl_opts) as ydl:
            ydl.download([video_url])
        # Resulting file should be .../{unique_id}.mp3
        mp3_path = os.path.join(output_dir, f"{unique_id}.mp3")
        if os.path.exists(mp3_path):
            return mp3_path
        return None
    except Exception as e:
        st.error(f"yt-dlp error: {e}")
        return None


def transcribe_audio(audio_path: str) -> str:
    # Lazy import whisper to avoid heavy import when not needed
    import whisper  # type: ignore
    model = whisper.load_model("base")
    result = model.transcribe(audio_path)
    return result["text"]

# -----------------------
# Streamlit UI
# -----------------------

st.set_page_config(page_title="YouTube/MP3 Summarizer", layout="centered")
st.markdown("## 🎬 YouTube Video Summarizer")
st.markdown("Paste a YouTube link to get a summary (transcript-first). Optionally, upload MP3 for local processing.")

mode = st.radio("Choose input method:", ["YouTube URL", "Upload MP3 (local)"])

if mode == "YouTube URL":
    youtube_link = st.text_input("📌 Enter YouTube video URL")
    if st.button("Summarize YouTube Video"):
        if not youtube_link:
            st.error("Please enter a YouTube URL.")
        else:
            video_id = get_video_id(youtube_link)
            if not video_id:
                st.error("Invalid YouTube URL.")
            else:
                with st.spinner("🧾 Fetching transcript..."):
                    transcript = fetch_transcript_text(video_id)
                if not transcript:
                    with st.spinner("🧾 Trying auto-captions (yt-dlp)..."):
                        transcript = fetch_auto_captions_via_ytdlp(youtube_link)
                if transcript:
                    with st.spinner("✍️ Generating summary with Gemini..."):
                        try:
                            summary = generate_gemini_content(transcript, PROMPT)
                            st.markdown("## 📝 Summary:")
                            st.write(summary)
                        except Exception as e:
                            st.error(f"Failed to generate summary: {e}")
                else:
                    st.warning("No transcript/captions available for this video. On Streamlit Cloud, audio fallback is not supported due to FFmpeg limitations.")
                    use_fallback = st.checkbox("Try audio fallback (requires FFmpeg; best for local runs)")
                    if use_fallback:
                        with st.spinner("🔊 Downloading audio (yt-dlp)..."):
                            audio_file = download_audio_to_mp3(youtube_link)
                        if not audio_file:
                            st.error("Failed to download/convert audio. Ensure FFmpeg is installed and on PATH.")
                        else:
                            try:
                                with st.spinner("🧠 Transcribing with Whisper..."):
                                    text = transcribe_audio(audio_file)
                                with st.spinner("✍️ Generating summary with Gemini..."):
                                    summary = generate_gemini_content(text, PROMPT)
                                st.markdown("## 📝 Summary:")
                                st.write(summary)
                            except Exception as e:
                                st.error(f"Error during transcription/summarization: {e}")
                            finally:
                                try:
                                    if os.path.exists(audio_file):
                                        os.remove(audio_file)
                                except Exception:
                                    pass

elif mode == "Upload MP3 (local)":
    st.markdown("This mode is designed for local runs where FFmpeg is available.")
    uploaded_file = st.file_uploader("📤 Upload an MP3 file", type="mp3")
    if uploaded_file is not None:
        temp_dir = "temp_audio"
        os.makedirs(temp_dir, exist_ok=True)
        audio_path = os.path.join(temp_dir, f"{uuid.uuid4()}.mp3")
        with open(audio_path, "wb") as f:
            f.write(uploaded_file.read())
        try:
            with st.spinner("🧠 Transcribing using Whisper..."):
                text = transcribe_audio(audio_path)
            with st.spinner("✍️ Generating summary with Gemini..."):
                summary = generate_gemini_content(text, PROMPT)
            st.markdown("## 📝 Summary:")
            st.write(summary)
        except Exception as e:
            st.error(f"Something went wrong: {e}")
        finally:
            try:
                if os.path.exists(audio_path):
                    os.remove(audio_path)
            except Exception:
                pass
