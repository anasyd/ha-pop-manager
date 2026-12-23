"""Test on HA's Python runtime with no live microphone, SSH or device required."""
import asyncio
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch

from homeassistant.components import stt
from custom_components.cactus_needle import stt as impl


async def chunks(*frames):
    for frame in frames:
        yield frame


async def main():
    lookup = Mock(return_value=NS(data={"host": "pop.local"}))
    hass = NS(
        data={"pop_manager_vocab": "palak\nchai"},
        config_entries=NS(async_entry_for_domain_unique_id=lookup),
        config=NS(path=lambda key: "/test/" + key),
        async_add_executor_job=AsyncMock(return_value=("worker", "pin")),
    )
    pop = NS(hass=hass, lock=asyncio.Lock(), mac="test-mac")
    entities = []
    await impl.async_setup_entry(hass, NS(entry_id="test", runtime_data=pop), entities.extend)
    engine, = entities
    assert engine.unique_id == "test_whistle"
    assert engine.audio_processing.requires_external_vad
    metadata = stt.SpeechMetadata("en", stt.AudioFormats.WAV, stt.AudioCodecs.PCM,
                                  stt.AudioBitRates.BITRATE_16,
                                  stt.AudioSampleRates.SAMPLERATE_16000,
                                  stt.AudioChannels.CHANNEL_MONO)
    transcribe = engine.async_process_audio_stream
    error = stt.SpeechResultState.ERROR
    with patch.object(impl.asyncssh, "connect") as connect:
        run = AsyncMock(return_value=NS(stdout=b'{"text":" hello "}') )
        connect.return_value.__aenter__.return_value = NS(run=run)
        for frame in (b"", b"1", bytes(960002)):
            assert (await transcribe(metadata, chunks(frame))).result == error
        connect.assert_not_called()
        result = await transcribe(metadata, chunks(b"123", b"4"))
        assert result.text == "hello" and result.result == stt.SpeechResultState.SUCCESS
        assert hass.data["pop_manager_timings"]["whistle"] >= 0
        lookup.assert_called_once_with("esphome", "test-mac")
        assert connect.call_args.kwargs["known_hosts"] == (["pin"], [], [])
        run.assert_awaited_once_with("whistle", input=b"\x0a\0\0\0palak\nchai1234",
                                    encoding=None, check=True, timeout=12)
        run.return_value = NS(stdout=b"{}")
        assert (await transcribe(metadata, chunks(b"12"))).result == error
        run.side_effect = TimeoutError()
        assert (await transcribe(metadata, chunks(b"12"))).result == error
        assert not pop.lock.locked()
        hass.data["pop_manager_fallback"] = True
        hass.config_entries.async_entries = Mock(return_value=[
            NS(entry_id="external", data={"host":"outside"}),
            NS(entry_id="local", data={"host":"core-whisper"}),
        ])

        async def replay(meta, frames):
            assert meta == metadata
            assert b"".join([chunk async for chunk in frames]) == b"12"
            return stt.SpeechResult("fallback", stt.SpeechResultState.SUCCESS)

        with patch.object(impl.er, "async_get"), patch.object(
            impl.er, "async_entries_for_config_entry",
            return_value=[NS(entity_id="stt.whisper", domain="stt", disabled_by=None)],
        ) as list_engines, patch.object(stt, "async_get_speech_to_text_entity") as get:
            get.return_value.async_process_audio_stream = replay
            assert (await transcribe(metadata, chunks(b"12"))).text == "fallback"
            assert list_engines.call_count == 1 and list_engines.call_args.args[1] == "local"
    print("Pop Whistle tests passed")


asyncio.run(main())
