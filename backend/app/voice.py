import io
import os
import tempfile
from pathlib import Path

from fastapi import Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .privacy import optional_access


class Speak(BaseModel):
    text: str = Field(min_length=1, max_length=500)



def mount(app, current_user):
    voice_access = optional_access(current_user, "voice")


    @app.post("/api/voice/transcribe")
    async def transcribe(request: Request, user=Depends(voice_access)):
        audio = bytearray()
        async for chunk in request.stream():
            audio.extend(chunk)
            if len(audio) > 5_000_000:
                raise HTTPException(413, "Audio must be between 1 byte and 5 MB")
        if not audio or len(audio) > 5_000_000:
            raise HTTPException(413, "Audio must be between 1 byte and 5 MB")
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            raise HTTPException(503, "Install the optional local voice dependencies") from None
        suffix = ".wav" if request.headers.get("content-type") == "audio/wav" else ".webm"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ("clip" + suffix)
            path.write_bytes(audio)
            try:
                model = WhisperModel(os.environ.get("ATHLETE_WHISPER_MODEL", "base.en"),
                                     device="cpu", compute_type="int8", local_files_only=True)
                segments, _ = model.transcribe(str(path), beam_size=3)
                text = " ".join(segment.text.strip() for segment in segments).strip()
            except Exception as error:
                raise HTTPException(503, "Local speech model unavailable or audio not supported") from error
        return {"transcript": text}

    @app.post("/api/voice/speak")
    def speak(item: Speak, user=Depends(voice_access)):
        if os.environ.get("HF_HUB_OFFLINE") != "1":
            raise HTTPException(503, "Install voice assets offline and set HF_HUB_OFFLINE=1 before starting the server.")
        try:
            from kokoro import KPipeline
            import soundfile as sf
        except ImportError:
            raise HTTPException(503, "Install the optional local voice dependencies") from None
        try:
            pipeline = KPipeline(lang_code="a")
            output = io.BytesIO()
            with sf.SoundFile(output, mode="w", samplerate=24000, channels=1, format="WAV") as file:
                for _, _, audio in pipeline(item.text, voice="af_heart"):
                    file.write(audio)
            return Response(output.getvalue(), media_type="audio/wav")
        except Exception as error:
            raise HTTPException(503, "Local voice model unavailable") from error
