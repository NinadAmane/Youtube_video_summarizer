# YouTube Video Summarizer App

A Streamlit web app that summarizes YouTube videos by extracting transcripts (when available) and generating concise summaries using Google's Gemini. Optionally, it can fall back to downloading audio and transcribing with Whisper for local runs.

## Features

- Paste YouTube URL and get a summary (transcript-first, no FFmpeg needed)
- Optional local fallback: yt-dlp + Whisper transcription if no transcript is available
- Summarizes into key points (under ~700 words)
- (Optional) Add thumbnail display easily
- Clean, interactive UI using Streamlit

---

## Tech Stack

- **Frontend:** Streamlit
- **Backend:** Python
- **Transcription:** YouTube Transcript API (cloud-friendly), Whisper (local fallback)
- **Summarization:** Google Gemini (via `google-generativeai`)
- **Env:** `dotenv` / Streamlit Secrets

---

## Installation (Local)

1. Clone and create venv

```bash
git clone https://github.com/your-username/yt-video-summarizer.git
cd yt-video-summarizer
python -m venv venv
venv\Scripts\activate  # Windows
# source venv/bin/activate  # macOS/Linux
```

2. Install dependencies

```bash
pip install -r requirements.txt
```

3. Environment variable

Create a `.env` file with:

```bash
GOOGLE_API_KEY=your_gemini_api_key
```

4. (Optional, for audio fallback) FFmpeg

- Install FFmpeg and ensure it is on PATH.
- Windows: download from https://ffmpeg.org/download.html and add `.../ffmpeg/bin` to PATH.

5. Run the app locally

```bash
streamlit run app.py
```

Use "YouTube URL" mode first (transcript-first). If a transcript is unavailable, you can enable the audio fallback checkbox (requires FFmpeg + Whisper, best for local runs).

---

## Deploying to Streamlit Cloud

Streamlit Cloud supports the transcript-first flow out-of-the-box (no FFmpeg). Steps:

1. Push this repo to GitHub.
2. Go to https://share.streamlit.io/ and create a new app.
3. Select your repo, branch, and set Main file path to `app.py`.
4. Set Secrets:
   - In the app's "Settings" → "Secrets", add:

```
GOOGLE_API_KEY = your_gemini_api_key
```

5. Deploy.

Notes:
- If a video has no transcripts (disabled or unavailable), the app will show a warning. The audio fallback (yt-dlp + FFmpeg + Whisper) is not supported on Streamlit Cloud because FFmpeg is not available. For such videos, run locally to use the fallback.

---

## How it works

- Attempts to fetch transcript via `youtube-transcript-api`.
- If found, sends transcript to Gemini (`gemini-1.5-flash`) with a summarization prompt.
- If not found:
  - On Cloud: shows a warning (no FFmpeg).
  - Locally: optional fallback downloads audio with `yt-dlp`, converts to MP3, transcribes with Whisper, and summarizes with Gemini.

---

## Troubleshooting

- Missing API key: Set `GOOGLE_API_KEY` in `.env` (local) or Streamlit Secrets (cloud).
- No transcript available: Use local run and enable fallback.
- yt-dlp errors or `.mp3.mp3` files: The app now uses an output template that avoids double extensions.
- FFmpeg not found (local fallback): Install FFmpeg and add to PATH.

---

## Requirements

See `requirements.txt` (includes `youtube-transcript-api`, `google-generativeai`, `streamlit`, `yt-dlp`, `python-dotenv`, and Whisper from git).
