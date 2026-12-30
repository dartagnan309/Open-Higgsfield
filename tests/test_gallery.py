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

    def test_local_cost_and_remote_settings(self):
        from localgen import wan2gp
        from unittest.mock import AsyncMock
        estimate = self.client.get('/studio/api/estimate?model=local/dreamshaper-8&kind=image').json()
        self.assertEqual(estimate, {'available': True, 'local': True, 'total': 0})
        api = '/studio/api/local/wan2gp'
        self.assertFalse(self.client.get(api).json()['target'])
        target = 'http://127.0.0.1:7866/mcp'
        with patch.object(wan2gp, '_check_remote', new_callable=AsyncMock) as check:
            self.assertEqual(self.client.post(api, json={'target':target}).status_code, 200)
            check.assert_awaited_once_with(target)
        self.assertTrue(self.client.get(api).json()['remote'])
        self.assertEqual(self.client.delete(api).status_code, 200)
        self.assertFalse(self.client.get(api).json()['target'])

    def test_quote(self):
        from providers.vercel import VercelGateway, _row
        provider = VercelGateway()
        model = 'bfl/flux-2-klein-4b'
        with patch.object(provider, '_load', return_value=[_row({'id':model})]):
            query = dict(kind='image', model=model, n='3')
            self.assertEqual(provider._quote(query)['total'], 0.042)
            self.assertFalse(provider._quote(dict(query, n='bad'))['available'])
            self.assertFalse(provider._quote(dict(query, model='unknown'))['available'])


class RemoteWorkerTest(unittest.IsolatedAsyncioTestCase):
    async def test_remote_job_roundtrip(self):
        import httpx
        import json
        from localgen import wan2gp

        calls = []

        def reply(request):
            if request.url.path == '/clip.mp4':
                return httpx.Response(200, content=b'example clip')
            self.assertEqual(request.url.path, '/mcp')
            data = json.loads(request.content)
            method = data['method']
            result = {}
            if method == 'tools/list':
                result = {'tools': [{'name': 'wangp_generate'}, {'name': 'wangp_get_job'}]}
            if method == 'tools/call':
                name = data['params']['name']
                calls.append(name)
                if name == 'wangp_generate':
                    self.assertEqual(data['params']['arguments']['source']['prompt'], 'Ocean')
                payload = {
                    'wangp_get_model_availability': {},
                    'wangp_generate': {'job_id': 'job'},
                    'wangp_get_job': {'done': True, 'result': {'success': True, 'gallery_items': [{'media_id': 'clip'}]}},
                    'wangp_create_gallery_download': {'download_url': '/clip.mp4'},
                }[name]
                result = {'structuredContent': payload}
            return httpx.Response(200, json={'result': result, 'id': data.get('id')})

        client = httpx.AsyncClient
        target = 'http://localhost:7866'
        with patch.object(wan2gp.httpx, 'AsyncClient', side_effect=lambda **kw: client(transport=httpx.MockTransport(reply), **kw)):
            await wan2gp.check(target)
            model = wan2gp.MODELS['local/wan2gp-wan22-t2v']
            result = await wan2gp._run_remote(target, model, {'prompt': 'Ocean'}, None)
        self.assertEqual(result.content, b'example clip')
        self.assertIn('wangp_get_job', calls)
