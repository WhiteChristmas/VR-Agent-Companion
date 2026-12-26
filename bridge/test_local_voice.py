import asyncio
import json
import os
from contextlib import aclosing, asynccontextmanager, nullcontext
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from local_voice import LocalVoice, MAX_BYTES
from speech import Speaker, play_reply
from setup_voice import verify_line
from server import serve
from voice_turns import synthesize_ahead


def frame(size):
    return size.to_bytes(4, "little")


class VoicePipeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.gpu = LocalVoice()
        self.pipe = asyncio.StreamReader()
        self.proc = SimpleNamespace(stdin=Mock(drain=AsyncMock()), stdout=self.pipe,
                                    returncode=None, kill=Mock(side_effect=self.pipe.feed_eof), wait=AsyncMock())
        self.gpu.engine, self.gpu.process = "cosy", self.proc
        self.enterContext(patch("local_voice.installed", return_value=True))
        self.addAsyncCleanup(self.gpu.close)

    async def test_resident_interrupt_drains_before_next_reply(self):
        self.gpu.resident = True
        self.pipe.feed_data(frame(2)+b"ab")
        async with aclosing(self.gpu.chunks("cosy", "旧句")) as stream:
            self.assertEqual(await anext(stream), b"ab")
        self.pipe.feed_data(frame(2)+b"cd"+frame(0)+frame(123)+frame(2)+b"xy"+frame(0)+frame(5))
        self.assertEqual([x async for x in self.gpu.chunks("cosy", "新句")], [b"xy"])
        self.assertIsNone(self.gpu.idle)
        self.proc.kill.assert_not_called()

    async def test_warmup_consumes_audio_silently_and_releases_on_switch(self):
        self.pipe.feed_data(frame(2)+b"ab"+frame(0)+frame(123))
        self.gpu.configure("cosy")
        await asyncio.gather(*self.gpu.pending)
        self.assertEqual(self.gpu.peak_mib, 123)
        self.assertIsNone(self.gpu.idle)
        self.gpu.configure("windows")
        await asyncio.gather(*self.gpu.pending)
        self.proc.kill.assert_called_once()

    async def test_cosy_worker_receives_role_instead_of_qwen_preset(self):
        self.gpu.resident = True
        speaker = Speaker(None)
        speaker.provider, speaker.gpu = "cosy", self.gpu
        with patch("speech.cosy_reference"):
            for role in ("naiwa", "dragon", "whale", "naiwa"):
                self.pipe.feed_data(frame(2) + b"ab" + frame(0) + frame(1))
                self.assertEqual(b"ab", await speaker.synthesize("fixture", character=role))
                payload = json.loads(self.proc.stdin.write.call_args.args[0])
                self.assertEqual(role, payload["preset"])

    async def test_multiple_chunks_and_memory_measurement(self):
        self.pipe.feed_data(frame(2)+b"ab"+frame(4)+b"cdef"+frame(0)+frame(123))
        chunks = [x async for x in self.gpu.chunks("cosy", "你好")]
        self.assertEqual(chunks, [b"ab", b"cdef"])
        self.assertEqual(self.gpu.peak_mib, 123)
        self.assertIsNotNone(self.gpu.idle)
        self.proc.kill.assert_not_called()

    def test_install_check_rejects_unrelated_speech(self):
        recognizer = Mock()
        recognizer.recognize.return_value = "Some unrelated sentence."
        with self.assertRaises(ValueError):
            verify_line(bytes(48000), recognizer)
        recognizer.recognize.return_value = "你好呀我是奶蛙今天想一起做点什么"
        verify_line(bytes(48000), recognizer)
        self.assertEqual(recognizer.recognize.call_args.args[0].shape, (16000,))

    async def test_close_after_first_chunk_discards_worker(self):
        self.pipe.feed_data(frame(2)+b"ab"+frame(2)+b"cd")
        async with aclosing(self.gpu.chunks("cosy", "你好")) as stream:
            self.assertEqual(await anext(stream), b"ab")
        self.proc.kill.assert_called_once()
        self.assertIsNone(self.gpu.process)

    async def test_interrupt_while_waiting_terminates_process(self):
        async def consume():
            return [x async for x in self.gpu.chunks("cosy", "你好")]
        task = asyncio.create_task(consume())
        await asyncio.sleep(0)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.proc.kill.assert_called_once()
        self.assertFalse(self.gpu.lock.locked())

    async def test_shutdown_cancels_headset_turn_before_draining_worker(self):
        # Real process exit signals EOF asynchronously, after kill() returns.
        self.proc.kill.side_effect = lambda: asyncio.get_running_loop().call_soon(self.pipe.feed_eof)
        speaker = Speaker(None)
        speaker.provider, speaker.gpu = "cosy", self.gpu
        started = asyncio.Event()
        self.proc.stdin.drain.side_effect = started.set
        runtime = Mock(speaker=speaker)
        self.gpu.checking = True

        @asynccontextmanager
        async def connections(*args, **kwargs):
            turn = asyncio.create_task(speaker.synthesize("你好"))
            try:
                yield
            finally:
                turn.cancel()
                await asyncio.gather(turn, return_exceptions=True)

        with patch.dict(os.environ, NAIWA_MODE="local"), patch("server.load_dotenv"), \
                patch("server.install_extensions"), patch("server.AgentRuntime", return_value=runtime), \
                patch("server.websockets.serve", connections), patch("server.discovery", return_value=nullcontext()), \
                patch("speech.windows_speech") as fallback:
            service = asyncio.create_task(serve("127.0.0.1", 0, None, tls=False))
            await asyncio.wait_for(started.wait(), 2)
            service.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await asyncio.wait_for(service, 2)
            fallback.assert_not_called()
        self.proc.kill.assert_called_once()
        self.proc.wait.assert_awaited_once()
        self.assertIsNone(self.gpu.process)

    async def test_oversized_chunk(self):
        self.pipe.feed_data(frame(MAX_BYTES+2))
        with self.assertRaises(ValueError):
            await anext(self.gpu.chunks("cosy", "你好"))
        self.proc.kill.assert_called_once()

    async def test_no_replay_after_partial_failure(self):
        speaker = Speaker(AsyncMock())
        speaker.gpu, speaker.provider = self.gpu, "cosy"
        self.pipe.feed_data(frame(2)+b"ab"+frame(3))
        with patch("speech.windows_speech") as fallback:
            async with aclosing(speaker.neural("不要重读")) as stream:
                self.assertEqual(await anext(stream), b"ab")
                with self.assertRaises(ValueError):
                    await anext(stream)
            fallback.assert_not_called()

    async def test_strict_preview_and_local_recovery(self):
        speaker = Speaker(AsyncMock())
        speaker.provider = "qwen"
        with patch("local_voice.installed", return_value=False), \
                patch("speech.windows_speech", AsyncMock(return_value=b"ab")) as fallback:
            with self.assertRaises(RuntimeError):
                await anext(speaker.neural("试听", strict=True))
            fallback.assert_not_called()
            self.assertEqual(await speaker.synthesize("私人记忆", local=True), b"ab")
            fallback.assert_awaited_once_with("私人记忆")
            speaker.client.aio.models.generate_content.assert_not_called()

    async def test_stream_has_one_attack_and_one_tail(self):
        speaker = Speaker(None)
        speaker.gpu, speaker.provider = self.gpu, "cosy"
        pcm = b"\x01\x10"*960
        self.pipe.feed_data((frame(len(pcm))+pcm)*2+frame(0)+frame(65))
        send = AsyncMock()
        async for part in synthesize_ahead(speaker, "你好呀", True):
            await play_reply(part, send)
        out = b"".join(c.args[0] for c in send.await_args_list)
        self.assertEqual(out[:2], b"\0\0")
        self.assertEqual(out[960:3840], (pcm+pcm)[960:])
        self.assertTrue(out.endswith(bytes(2400)))
