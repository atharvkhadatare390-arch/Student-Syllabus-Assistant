import asyncio
import os
import re
import requests
import edge_tts
from google import genai
from google.genai import types

DEFAULT_ELEVENLABS_VOICE_ID = "2bNrEsM0omyhLiEyFEB3"

# Free Indian Female Teacher voices via Edge-TTS when ElevenLabs API key is not provided
EDGE_VOICES = {
    "English": "en-IN-NeerjaNeural",
    "Hindi (हिंदी)": "hi-IN-SwaraNeural",
}


def normalize_text_for_speech(text: str, output_lang: str = "English") -> str:
    """
    Cleans Markdown, code/ASCII diagrams, and LaTeX math symbols so TTS engines
    pronounce equations and technical explanations smoothly without reading raw symbols.
    """
    cleaned = re.sub(r"```[\s\S]*?```", " ", text)
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    cleaned = cleaned.replace("$$", " ").replace("$", " ")
    cleaned = re.sub(r"^#{1,6}\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = cleaned.replace("**", "").replace("__", "").replace("*", " ")

    cleaned = cleaned.replace(r"\{", " of ").replace(r"\}", " ")
    math_spoken = [
        (r"\\mathcal\{L\}\s*\^\{?-1\}?", " inverse Laplace transform "),
        (r"\\mathcal\{L\}", " Laplace transform "),
        (r"\\int_\{?0\}?\^\{?\\infty\}?", " integral from zero to infinity of "),
        (r"\\int", " integral of "),
        (r"\\infty", " infinity "),
        (r"\\sum", " summation of "),
        (r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r" \1 divided by \2 "),
        (r"\\dfrac\{([^{}]+)\}\{([^{}]+)\}", r" \1 divided by \2 "),
        (r"\\sqrt\{([^{}]+)\}", r" square root of \1 "),
        (r"\\alpha", " alpha "),
        (r"\\beta", " beta "),
        (r"\\gamma", " gamma "),
        (r"\\theta", " theta "),
        (r"\\lambda", " lambda "),
        (r"\\pi", " pi "),
        (r"\\sigma", " sigma "),
        (r"\\omega", " omega "),
        (r"\\delta", " delta "),
        (r"\\Delta", " delta "),
        (r"\\sin", " sine "),
        (r"\\cos", " cosine "),
        (r"\\tan", " tangent "),
        (r"\\sinh", " hyperbolic sine "),
        (r"\\cosh", " hyperbolic cosine "),
        (r"\\ln", " natural log of "),
        (r"\\log", " log of "),
        (r"\\le\b", " less than or equal to "),
        (r"\\ge\b", " greater than or equal to "),
        (r"\\neq\b", " not equal to "),
        (r"\\approx\b", " approximately equal to "),
        (r"\\to\b", " approaches "),
        (r"\\rightarrow\b", " gives "),
        (r"\\Rightarrow\b", " therefore "),
        (r"\\cdot", " times "),
        (r"\\times", " times "),
        (r"\\text\{([^}]*)\}", r" \1 "),
        (r"\\mathrm\{([^}]*)\}", r" \1 "),
        (r"\^\{([^}]+)\}", r" to the power \1 "),
        (r"\^([0-9a-zA-Z]+)", r" to the power \1 "),
        (r"_\{([^}]+)\}", r" sub \1 "),
    ]
    for pat, rep in math_spoken:
        cleaned = re.sub(pat, rep, cleaned)

    cleaned = re.sub(r"\\[a-zA-Z]+", " ", cleaned)
    cleaned = re.sub(r"[|#\-=_~^<>]+", " ", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    return cleaned.strip()


def _generate_spoken_lecture_script(
    study_text: str,
    output_lang: str,
    api_key: str,
) -> str:
    """Uses Gemini to turn structured notes into a warm, natural classroom lecture script."""
    key = api_key or os.environ.get("GEMINI_API_KEY", "")
    if not key:
        return normalize_text_for_speech(study_text, output_lang)[:3500]

    client = genai.Client(api_key=key)
    lang_instruction = (
        "Speak in natural, clear Hinglish/Hindi (Devanagari script for Hindi explanations, keeping standard English technical terms clear)."
        if "Hindi" in output_lang
        else "Speak in clear, engaging Indian university professor English."
    )

    prompt = f"""
Convert the study material below into a natural, encouraging spoken classroom lecture script.
RULES:
- {lang_instruction}
- Write plain spoken sentences ONLY — NO markdown (`#`, `*`, `**`), NO LaTeX backslashes, NO bullet symbols, and NO code blocks.
- Read mathematical equations naturally in words (e.g., "e to the power minus 3 t", "1 divided by s minus a").
- Walk the student through the key concepts and solved examples step by step like a patient teacher.
- Keep the total script between 250 and 550 words so it sounds crisp and focused.

STUDY MATERIAL:
{study_text[:14000]}
"""
    for model_name in ("gemini-3.5-flash-lite", "gemini-3.5-flash"):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.4,
                    max_output_tokens=1500,
                ),
            )
            if response.text and response.text.strip():
                return normalize_text_for_speech(response.text, output_lang)
        except Exception:
            continue

    return normalize_text_for_speech(study_text, output_lang)[:3500]


def _synthesize_elevenlabs_mp3(
    text: str,
    elevenlabs_api_key: str,
    voice_id: str = DEFAULT_ELEVENLABS_VOICE_ID,
) -> bytes:
    """Synthesizes MP3 speech via ElevenLabs Multilingual v2 API."""
    target_voice = (voice_id or DEFAULT_ELEVENLABS_VOICE_ID).strip()
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{target_voice}"
    headers = {
        "xi-api-key": elevenlabs_api_key.strip(),
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }
    payload = {
        "text": text[:4800],
        "model_id": "eleven_multilingual_v2",
        "voice_settings": {
            "stability": 0.52,
            "similarity_boost": 0.78,
            "style": 0.25,
            "use_speaker_boost": True,
        },
    }
    resp = requests.post(url, json=payload, headers=headers, timeout=45)
    if resp.status_code != 200:
        raise RuntimeError(f"ElevenLabs API ({resp.status_code}): {resp.text[:200]}")
    return resp.content


async def _edge_tts_async(text: str, voice_name: str) -> bytes:
    communicate = edge_tts.Communicate(text=text[:4800], voice=voice_name, rate="-4%")
    chunks = []
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            chunks.append(chunk["data"])
    return b"".join(chunks)


def _synthesize_edge_tts_mp3(text: str, output_lang: str = "English") -> bytes:
    """Synthesizes MP3 speech via free Microsoft Edge Neural TTS with a fresh event loop."""
    voice_name = EDGE_VOICES.get(output_lang, EDGE_VOICES["English"])
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(_edge_tts_async(text, voice_name))
    finally:
        loop.close()


def synthesize_speech_bytes(
    spoken_text: str,
    output_lang: str = "English",
    elevenlabs_api_key: str = "",
    voice_id: str = DEFAULT_ELEVENLABS_VOICE_ID,
) -> bytes:
    """
    Synthesizes MP3 audio from normalized speech text using ElevenLabs if a key is provided,
    automatically falling back to free Indian Neural Edge-TTS.
    """
    clean_speech = normalize_text_for_speech(spoken_text, output_lang)
    if not clean_speech:
        clean_speech = "Let us review this topic step by step."

    el_key = (elevenlabs_api_key or os.environ.get("ELEVENLABS_API_KEY", "")).strip()
    if el_key:
        try:
            return _synthesize_elevenlabs_mp3(clean_speech, el_key, voice_id)
        except Exception:
            pass

    return _synthesize_edge_tts_mp3(clean_speech, output_lang)


def synthesize_with_fallback(
    spoken_text: str,
    output_lang: str = "English",
    elevenlabs_api_key: str = "",
    voice_id: str = DEFAULT_ELEVENLABS_VOICE_ID,
) -> bytes:
    """Wrapper around synthesize_speech_bytes used by video_teacher.py."""
    return synthesize_speech_bytes(
        spoken_text=spoken_text,
        output_lang=output_lang,
        elevenlabs_api_key=elevenlabs_api_key,
        voice_id=voice_id,
    )


def generate_teacher_audio(
    study_text: str,
    output_lang: str = "English",
    api_key: str = "",
    elevenlabs_api_key: str = "",
    voice_id: str = DEFAULT_ELEVENLABS_VOICE_ID,
) -> tuple[bytes, str]:
    """Generates a full spoken classroom audio lecture and returns (mp3_bytes, spoken_script)."""
    spoken_script = _generate_spoken_lecture_script(study_text, output_lang, api_key)
    audio_bytes = synthesize_speech_bytes(
        spoken_text=spoken_script,
        output_lang=output_lang,
        elevenlabs_api_key=elevenlabs_api_key,
        voice_id=voice_id,
    )
    return audio_bytes, spoken_script


def generate_voice_demo(
    output_lang: str = "English",
    elevenlabs_api_key: str = "",
    voice_id: str = DEFAULT_ELEVENLABS_VOICE_ID,
) -> bytes:
    """Generates a 5-second AI Teacher voice sample in English or Hindi."""
    if "Hindi" in output_lang:
        sample_text = (
            "नमस्ते! मैं आपकी एआई टीचर हूँ। आज हम आपके सिलेबस के महत्वपूर्ण टॉपिक्स "
            "और परीक्षा के सवालों को बहुत ही आसान तरीके से समझेंगे।"
        )
    else:
        sample_text = (
            "Hello! I am your AI Teacher. Today we will break down your syllabus concepts "
            "and solve exam numericals step by step."
        )

    return synthesize_speech_bytes(
        spoken_text=sample_text,
        output_lang=output_lang,
        elevenlabs_api_key=elevenlabs_api_key,
        voice_id=voice_id,
    )