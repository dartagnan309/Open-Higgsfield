import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

import app
import library


class GalleryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        config = patch.multiple(library, DATA=root, FILES=root / 'files')
        config.start()
        self.addCleanup(config.stop)
        library.init()
        self.client = TestClient(app.app, base_url="http://localhost")
        self.addCleanup(self.client.close)

    def create(self, mode, urls):
        trace = library.add_creation(provider='local', mode=mode, body={}, params=None, tool='')
        library.finish_creation(trace, urls)
        return '/studio/api/history/' + trace

    def test_batch(self):
        a, b = [library.save_file(b'image', 'image/png') for _ in range(2)]
        path = self.create('images', [a, b])
        self.assertEqual(self.client.delete(path, params={'media_url': '/files/other'}).status_code, 404)
        self.assertEqual(self.client.delete(path, params={'media_url': a}).status_code, 200)
        self.assertIsNone(library.file_path(a))
        self.assertEqual(self.client.get('/studio/api/history').json()['items'][0]['media_urls'], [b])
        self.assertEqual(self.client.delete(path).status_code, 200)
        self.assertIsNone(library.file_path(b))
        self.assertEqual(self.client.delete(path).status_code, 404)

    def test_shared_video(self):
        video = library.save_file(b'clip', 'video/mp4')
        first, second = [self.create('video', [video]) for _ in range(2)]
        self.assertEqual(self.client.delete(first).status_code, 200)
        self.assertTrue(library.file_path(video))
        self.assertEqual(self.client.delete(second).status_code, 200)
        self.assertIsNone(library.file_path(video))

    def test_pending_and_other_modes(self):
        for mode, running, expected in [('video', False, 409), ('images', True, 409), ('audio', False, 404)]:
            trace = library.add_creation(provider='local', mode=mode, body={}, params=None, tool='', running=running)
            self.assertEqual(self.client.delete('/studio/api/history/' + trace).status_code, expected)
            self.assertIsNotNone(library.creation_by_id(trace))
