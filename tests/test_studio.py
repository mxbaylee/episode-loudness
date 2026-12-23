from http.client import HTTPConnection
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest

import lab
from studio import Studio
from benchmark import settling


class Service(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        lab.compile_engine()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.server = Studio(0,self.root/'results')
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, data=None, **headers):
        conn = HTTPConnection('127.0.0.1', self.server.server_port, timeout=25)
        try:
            conn.request(method, path, data, headers)
            resp = conn.getresponse()
            return resp.status, resp.headers, resp.read()
        finally:
            conn.close()

    def test_scope(self):
        self.assertEqual(self.request('GET','/')[0],200)
        nav = {'Sec-Fetch-Mode':'navigate', 'Sec-Fetch-Site':'cross-site'}
        self.assertEqual(self.request('GET','/',**nav)[0],200)
        self.assertEqual(self.request('GET','/report.json',**nav)[0],403)
        self.assertEqual(self.request('GET','/',Host='example.com')[0],403)
        self.assertEqual(self.request('GET','/report.json',Origin='https://example.org')[0],403)
        self.assertEqual(self.request('POST','/analyze',b'abc')[0],403)
        for path in ('/../lab.py','/media/../original.wav','/state/','/studio.py'):
            self.assertEqual(self.request('GET',path)[0],404)
        error = self.request('POST','/analyze',b'bad',Origin=self.server.url)
        self.assertEqual(error[0],400)
        self.assertIn('error',json.loads(error[2]))
        self.assertFalse(list(self.server.root.iterdir()))

    def test_upload_and_seek(self):
        for ext in ('mp3','m4a'):
            source = self.root/('sound.'+ext)
            subprocess.run(['ffmpeg','-nostdin','-loglevel','error','-f','lavfi','-i',
                            'sine=f=500:r=44100:d=3','-ac','2', str(source)],check=True)
            status, _, data = self.request('POST','/analyze?name=New%20file.'+ext,
                                           source.read_bytes(),Origin=self.server.url)
            self.assertEqual(status,200,data)
            uid = json.loads(data)['id']
            episodes = json.loads(self.request('GET','/report.json')[2])['episodes']
            episode = next(e for e in episodes if e['id']==uid)
            self.assertEqual(episode['title'],'New file')
            self.assertEqual(episode['channels'],2)
            url = episode['tracks']['live-b']['audio']
            status, headers, wav = self.request('GET',url)
            self.assertEqual(status,200)
            self.assertEqual(headers['Content-Type'],'audio/wav')
            self.assertEqual(self.request('HEAD',url)[2],b'')
            status, headers, part = self.request('GET',url,Range='bytes=0-3')
            self.assertEqual((status,part),(206,b'RIFF'))
            self.assertEqual(headers['Content-Range'],f'bytes 0-3/{len(wav)}')
            self.assertEqual(self.request('GET',url,Range='bytes=-20')[2],wav[-20:])
            self.assertEqual(self.request('GET',url,Range='bytes=100-')[2],wav[100:])
            self.assertEqual(self.request('GET',url,Range='bytes=18-7')[0],416)
            self.assertEqual(self.request('GET',url[:-3]+'csv')[0],200)

    def test_settling(self):
        points = [[i/10,-16,0] for i in range(1,111)]
        self.assertEqual(settling(points,0,11),3)
        points[39][1]=None
        self.assertEqual(settling(points,0,11),4.1)
        self.assertEqual(settling(points,0,9),'unsettled')
        self.assertEqual(settling(points,0,7),'too short')
