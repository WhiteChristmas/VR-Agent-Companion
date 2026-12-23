import asyncio
import unittest
from unittest.mock import call, patch
from discovery import discovery, eligible


class DiscoveryTest(unittest.IsolatedAsyncioTestCase):
    async def test_retries_on_same_interface_with_capped_delay(self):
        ready = asyncio.Event()
        stopped = asyncio.Event()
        attempts = []

        async def publish(host, port):
            attempts.append((host, port))
            if len(attempts) == 1:
                raise RuntimeError("No adapter found")
            if len(attempts) <= 7:
                raise OSError("Network down")
            ready.set()
            try:
                await asyncio.Future()
            finally:
                stopped.set()

        with patch.dict("os.environ", VR_DISCOVERY="1"), patch("discovery.advertise", publish), \
                patch("discovery.sleep") as pause:
            async with discovery("10.2.3.4", 9876):
                await asyncio.wait_for(ready.wait(), 1)
                self.assertEqual(pause.await_args_list, [call(s) for s in (2, 4, 8, 16, 32, 60, 60)])
                self.assertEqual(attempts, [("10.2.3.4", 9876)] * 8)
            self.assertTrue(stopped.is_set())

    async def test_shutdown_cancels_pending_retry(self):
        waiting = asyncio.Event()

        async def pause(delay):
            waiting.set()
            await asyncio.Future()

        with patch.dict("os.environ", VR_DISCOVERY="1"), patch("discovery.sleep", pause), \
                patch("discovery.advertise", side_effect=OSError()) as publish:
            async with discovery("10.2.3.4", 8765):
                await asyncio.wait_for(waiting.wait(), 1)
            publish.assert_awaited_once()

    async def test_missing_dependency_does_not_retry(self):
        with patch.dict("os.environ", VR_DISCOVERY="1"), patch("discovery.sleep") as pause, \
                patch("discovery.advertise", side_effect=ImportError()) as publish:
            async with discovery("10.2.3.4", 8765):
                await asyncio.sleep(0)
            publish.assert_awaited_once()
            pause.assert_not_awaited()

    def test_private_interfaces(self):
        for host in ("127.0.0.1", "0.0.0.0", "::", "8.8.8.8", "172.32.0.5", "169.254.1.1"):
            self.assertFalse(eligible(host))
        for host in ("10.1.1.2", "172.31.0.1", "192.168.1.10"):
            self.assertTrue(eligible(host))

    async def test_optional_and_nonfatal(self):
        with patch("discovery.advertise", side_effect=OSError()) as publish:
            with patch.dict("os.environ", VR_DISCOVERY="0"):
                async with discovery("10.2.3.4", 8765):
                    await asyncio.sleep(0)
                publish.assert_not_called()
            with patch.dict("os.environ", VR_DISCOVERY="1"):
                async with discovery("10.2.3.4", 8765):
                    await asyncio.sleep(0)
                publish.assert_awaited_once()
