import asyncio
import unittest
from unittest.mock import patch
from discovery import discovery, eligible


class DiscoveryTest(unittest.IsolatedAsyncioTestCase):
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
