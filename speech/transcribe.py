"""Speech-to-text via Azure AI Speech.

Primary provider is Azure AI Speech (azure-cognitiveservices-speech). Set
AZURE_SPEECH_KEY and AZURE_SPEECH_REGION in .env. The import is lazy so the
rest of the project runs without the Speech SDK installed.
"""
import os
import wave
import contextlib


def _wav_seconds(path: str) -> float:
    with contextlib.closing(wave.open(path, "r")) as w:
        return w.getnframes() / float(w.getframerate())


def transcribe_azure(path: str) -> str:
    """Transcribe one wav file with Azure AI Speech (continuous recognition).

    Expects 16 kHz mono PCM wav (the samples in ./samples are already that).
    """
    import azure.cognitiveservices.speech as speechsdk  # lazy

    key = os.environ["AZURE_SPEECH_KEY"]
    region = os.environ["AZURE_SPEECH_REGION"]
    speech_config = speechsdk.SpeechConfig(subscription=key, region=region)
    speech_config.speech_recognition_language = "en-US"
    audio_config = speechsdk.audio.AudioConfig(filename=path)
    recognizer = speechsdk.SpeechRecognizer(speech_config=speech_config, audio_config=audio_config)

    chunks, done = [], False

    def _recognized(evt):
        if evt.result.reason == speechsdk.ResultReason.RecognizedSpeech and evt.result.text:
            chunks.append(evt.result.text)

    def _stop(_evt):
        nonlocal done
        done = True

    recognizer.recognized.connect(_recognized)
    recognizer.session_stopped.connect(_stop)
    recognizer.canceled.connect(_stop)
    recognizer.start_continuous_recognition()
    import time
    while not done:
        time.sleep(0.2)
    recognizer.stop_continuous_recognition()
    return " ".join(chunks).strip()


def transcribe(path: str) -> dict:
    """Return {transcript, duration_sec, provider}. Uses Azure AI Speech when
    configured; raises a clear error otherwise."""
    if not (os.environ.get("AZURE_SPEECH_KEY") and os.environ.get("AZURE_SPEECH_REGION")):
        raise RuntimeError(
            "Azure AI Speech is not configured. Set AZURE_SPEECH_KEY and AZURE_SPEECH_REGION "
            "in .env to transcribe audio, or use the pre-built data/calls.json for the demo."
        )
    return {
        "transcript": transcribe_azure(path),
        "duration_sec": round(_wav_seconds(path), 1),
        "provider": "azure-ai-speech",
    }
