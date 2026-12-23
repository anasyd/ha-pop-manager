"""Whistle speech recognition on a paired Pop, via its restricted worker key."""

import asyncio
from collections.abc import AsyncIterable
import json
import logging
from pathlib import Path
import struct
import time

import asyncssh

from homeassistant.components import stt
from homeassistant.helpers import entity_registry as er

from .pop import credentials

_LOGGER = logging.getLogger(__name__)
_MAX_BYTES = 30 * 16000 * 2  # Matches whistle-worker's 480000 int16 samples.


async def async_setup_entry(hass, entry, async_add_entities):
    """Expose a native Assist speech engine."""
    async_add_entities([PopWhistle(entry)])


async def _pcm(stream):
    audio = bytearray()
    iterator = aiter(stream)
    try:
        async for chunk in iterator:
            if len(audio) + len(chunk) > _MAX_BYTES:
                raise ValueError("Audio exceeds the worker limit")
            audio.extend(chunk)
    finally:
        if hasattr(iterator, "aclose"):
            await iterator.aclose()
    if not audio or len(audio) % 2:
        raise ValueError("Expected complete PCM samples")
    return bytes(audio)


async def _transcribe(pop, pcm):
    hass = pop.hass
    hints = hass.data.get("pop_manager_vocab", "").strip().encode()
    if len(hints) > 8192 or b"\0" in hints:
        raise ValueError("Invalid vocabulary")
    payload = struct.pack("<I", len(hints)) + hints + pcm
    async with asyncio.timeout(20), pop.lock:
        entry = hass.config_entries.async_entry_for_domain_unique_id("esphome", pop.mac)
        if not entry or not (host := entry.data.get("host")):
            raise RuntimeError("The Pop must be paired with ESPHome")
        key, server = await hass.async_add_executor_job(
            credentials, Path(hass.config.path(".pop_voice"))
        )
        async with asyncssh.connect(
            host, username="root", client_keys=[key], known_hosts=([server], [], []),
            agent_path=None, config=None, connect_timeout=6,
            server_host_key_algs=["ssh-ed25519"],
        ) as connection:
            response = await connection.run(
                "whistle", input=payload, encoding=None, check=True, timeout=12
            )
    if len(response.stdout) > 65536:
        raise ValueError("Invalid response length")
    result = json.loads(response.stdout)
    if not isinstance(result, dict) or not isinstance(result.get("text"), str):
        raise ValueError("Invalid Whistle response")
    return result["text"].strip()


async def _fallback(hass, metadata, pcm):
    """Replay once to HAOS's own Wyoming Whisper only when explicitly enabled."""
    async def frames():
        for offset in range(0, len(pcm), 3200):
            yield pcm[offset:offset + 3200]

    registry = er.async_get(hass)
    for entry in hass.config_entries.async_entries("wyoming"):
        if entry.data.get("host") != "core-whisper":
            continue
        for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
            if entity.domain != "stt" or entity.disabled_by:
                continue
            engine = stt.async_get_speech_to_text_entity(hass, entity.entity_id)
            if engine and engine.available and engine.check_metadata(metadata):
                async with asyncio.timeout(30):
                    return await engine.async_process_audio_stream(metadata, frames())
    raise RuntimeError("Local core-whisper fallback unavailable")


class PopWhistle(stt.SpeechToTextEntity):
    """Assist supplies endpoint detection and mono PCM to the English model."""

    _attr_name = "Pop Whistle"
    supported_languages = ["en"]
    supported_formats = [stt.AudioFormats.WAV]
    supported_codecs = [stt.AudioCodecs.PCM]
    supported_bit_rates = [stt.AudioBitRates.BITRATE_16]
    supported_sample_rates = [stt.AudioSampleRates.SAMPLERATE_16000]
    supported_channels = [stt.AudioChannels.CHANNEL_MONO]
    audio_processing = stt.SpeechAudioProcessing(
        requires_external_vad=True,
        prefers_auto_gain_enabled=False,
        prefers_noise_reduction_enabled=False,
    )

    def __init__(self, entry):
        self._attr_unique_id = f"{entry.entry_id}_whistle"
        self._pop = entry.runtime_data

    async def async_process_audio_stream(
        self, metadata: stt.SpeechMetadata, stream: AsyncIterable[bytes]
    ) -> stt.SpeechResult:
        if not self.check_metadata(metadata):
            return stt.SpeechResult(None, stt.SpeechResultState.ERROR)
        pcm = None
        try:
            pcm = await _pcm(stream)
            start = time.monotonic()
            text = await _transcribe(self._pop, pcm)
            self._pop.hass.data.setdefault("pop_manager_timings", {})["whistle"] = round(
                (time.monotonic() - start) * 1000, 1
            )
            return stt.SpeechResult(text, stt.SpeechResultState.SUCCESS)
        except (asyncssh.Error, EOFError, OSError, RuntimeError, ValueError) as exc:
            _LOGGER.warning("Whistle transcription failed (%s)", type(exc).__name__)
            if pcm and self._pop.hass.data.get("pop_manager_fallback") is True:
                try:
                    return await _fallback(self._pop.hass, metadata, pcm)
                except Exception as fallback_error:
                    _LOGGER.warning("Local Whisper fallback failed (%s)", type(fallback_error).__name__)
            return stt.SpeechResult(None, stt.SpeechResultState.ERROR)
