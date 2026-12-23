"""Loopback-only listener and streaming file service."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import subprocess
import tempfile
import threading
from urllib.parse import parse_qs, urlsplit

import lab

STATIC = {'/': ('index.html', 'text/html; charset=utf-8'),
          '/desktop.js': ('desktop.js', 'text/javascript'),
          '/style.css': ('style.css', 'text/css'), '/app.js': ('app.js', 'text/javascript')}
MEDIA = re.compile(r'/media/([0-9a-f]{20})/((?:original|(?:live|scan)-[abc])\.(wav|csv))')


def byte_range(value, size):
    if value is None:
        return 0, size
    match = re.fullmatch(r'bytes=([0-9]*)-([0-9]*)', value)
    if not match or len(value) > 64:
        raise ValueError
    left, right = match.groups()
    if left:
        start = int(left)
        stop = min(size, int(right)+1) if right else size
    else:
        start, stop = max(0, size-int(right)), size
    if start >= stop:
        raise ValueError
    return start, stop


def transfer(source, dest, length):
    while length:
        block = source.read(min(256 * 1024, length))
        if not block:
            raise ValueError('Incomplete file.')
        dest.write(block)
        length -= len(block)


class Studio(ThreadingHTTPServer):
    def __init__(self, port, root=lab.RESULTS):
        self.root = root
        self.lock = threading.Lock()
        super().__init__(('127.0.0.1', port), Handler)
        self.url = f'http://127.0.0.1:{self.server_port}'


class Handler(BaseHTTPRequestHandler):
    timeout = 60

    def log_message(self, *args):
        pass  # Don't log personal filenames.

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
        super().end_headers()

    def reply(self, status, obj):
        data = json.dumps(obj, allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(data)

    def allowed(self):
        host = self.headers.get('Host')
        origin = self.headers.get('Origin')
        # A link from another app may open the public shell. Keep every private
        # resource and action restricted to requests from the studio itself.
        navigation = (self.command == 'GET' and self.path == '/'
                      and self.headers.get('Sec-Fetch-Mode') == 'navigate')
        if (host in (f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}')
                and (origin == 'http://'+host or (not origin and self.command != 'POST'))
                and (navigation or self.headers.get('Sec-Fetch-Site') in (None,'none','same-origin'))):
            return True
        self.reply(403, {'error':'Use the local studio URL.'})
        return False

    def do_GET(self):
        if not self.allowed():
            return
        url = self.path.partition('?')[0]
        media = MEDIA.fullmatch(url)
        if url == '/report.json':
            return self.reply(200, {'episodes':lab.library(self.server.root)})
        if url in STATIC:
            name, mime = STATIC[url]
            path = lab.BASE/'web'/name
        elif media:
            uid, name, kind = media.groups()
            path = self.server.root/uid/name
            mime = 'audio/wav' if kind == 'wav' else 'text/csv'
        else:
            return self.reply(404, {'error':'Unknown resource.'})
        if not path.is_file():
            return self.reply(404, {'error':'File unavailable.'})
        size = path.stat().st_size
        request = self.headers.get('Range')
        try:
            first, end = byte_range(request, size)
        except ValueError:
            self.send_response(416)
            self.send_header('Content-Range', f'bytes */{size}')
            self.end_headers()
            return
        self.send_response(206 if request else 200)
        self.send_header('Content-Type', mime)
        self.send_header('Accept-Ranges', 'bytes')
        if request:
            self.send_header('Content-Range', f'bytes {first}-{end-1}/{size}')
        if mime == 'text/csv':
            self.send_header('Content-Disposition', f'attachment; filename="{name}"')
        self.send_header('Content-Length', str(end-first))
        self.end_headers()
        if self.command != 'HEAD':
            with path.open('rb') as file:
                file.seek(first)
                try:
                    transfer(file, self.wfile, end-first)
                except (ConnectionError, TimeoutError):
                    pass  # Seeking or switching tracks cancels an in-flight read.

    do_HEAD = do_GET

    def do_POST(self):
        if not self.allowed():
            return
        if self.path.partition('?')[0] != '/analyze':
            return self.reply(404, {'error':'Unknown action.'})
        length = self.headers.get('Content-Length', '')
        if ('Transfer-Encoding' in self.headers or not re.fullmatch('[0-9]{1,12}', length)
                or not 0 < int(length) <= lab.MAX_UPLOAD):
            return self.reply(413, {'error':'Choose a nonempty file up to 1 GiB.'})
        if not self.server.lock.acquire(False):
            return self.reply(409, {'error':'Wait for the current analysis to finish.'})
        try:
            name = parse_qs(urlsplit(self.path).query).get('name',['Recording'])[0]
            title = Path(name).stem.strip()[:180] or 'Recording'
            root = self.server.root
            root.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=root) as tmp:
                path = Path(tmp)/'upload'
                with path.open('wb') as out:
                    transfer(self.rfile, out, int(length))
                result = lab.analyze(path, root, {'title':title})
            self.reply(200, {'id':result['id']})
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            self.reply(400, {'error':str(exc)})
        finally:
            self.server.lock.release()
