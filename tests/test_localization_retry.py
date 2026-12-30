"""Offline failure injection through the real localization command."""
from email.utils import formatdate
import io
from pathlib import Path
import ssl
import sys
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import build_simple_card_localization as b


def http(code, delay="0"):
    return HTTPError("https://mtgch.com", code, "error", {"Retry-After": delay}, None)


class Recovery(unittest.TestCase):
    @patch("time.sleep")
    def test_transport(self, sleep):
        timeout = URLError(TimeoutError("handshake timed out"))
        for errors in ([timeout], [timeout, TimeoutError()], [http(503), http(429, "12")]):
            with patch("urllib.request.urlopen", side_effect=[*errors, io.BytesIO(b"ok")]) as send:
                self.assertEqual(b._download(b.MTGCH_RESULT_URL, {}, 2), b"ok")
                self.assertEqual(send.call_count, len(errors) + 1)
        sleep.assert_called_with(12)
        for error, count in ((timeout, 3), (http(400), 1), (http(403), 1), (http(429, "300"), 1),
                             (URLError(ssl.SSLCertVerificationError()), 1)):
            with patch("urllib.request.urlopen", side_effect=error) as send:
                with self.assertRaises(OSError):
                    b._download(b.MTGCH_RESULT_URL, {}, 2)
                self.assertEqual(send.call_count, count)
        with patch("urllib.request.urlopen", return_value=io.BytesIO(b"not json")) as send:
            with self.assertRaises(b.LocalizationBuildError):
                b._live_page(["Island"], 1)
            self.assertEqual(send.call_count, 1)

    @patch("time.sleep")
    def test_image_read_timeout(self, sleep):
        class Slow(io.BytesIO):
            def read(self, size):
                raise TimeoutError()

        with patch("urllib.request.urlopen", side_effect=[Slow(), io.BytesIO(b"image")]) as send:
            self.assertEqual(b._live_image("https://images.mtgch.com/zhs/test"), b"image")
            self.assertEqual(send.call_count, 2)
            self.assertEqual([c.args[0] for c in sleep.call_args_list],
                             [b.IMAGE_REQUEST_INTERVAL_SECONDS, 3])

    @patch("time.sleep")
    def test_retry_after_date_and_deadline(self, sleep):
        with patch("time.time", return_value=1000):
            self.assertEqual(b._retry_delay(http(429, formatdate(1020, usegmt=True)), 1), 20)
        with patch("urllib.request.urlopen", side_effect=TimeoutError()) as send, \
                patch("time.monotonic", side_effect=[0, 0, 103]):
            with self.assertRaises(TimeoutError):
                b._download(b.MTGCH_RESULT_URL, {}, 2)
            self.assertEqual(send.call_count, 1)
            sleep.assert_not_called()

    def test_size_limit(self):
        with patch("urllib.request.urlopen", return_value=io.BytesIO(b"abc")) as send:
            with self.assertRaises(b.LocalizationBuildError):
                b._download(b.MTGCH_RESULT_URL, {}, 2)
            self.assertEqual(send.call_count, 1)


if __name__ == "__main__":
    unittest.main()
