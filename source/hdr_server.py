import http.server, socketserver, functools, sys
class H(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header('Cross-Origin-Opener-Policy','same-origin')
        self.send_header('Cross-Origin-Embedder-Policy','require-corp')
        self.send_header('Cross-Origin-Resource-Policy','cross-origin')
        super().end_headers()
port=int(sys.argv[1]); d=sys.argv[2]
socketserver.TCPServer.allow_reuse_address=True
with socketserver.TCPServer(('127.0.0.1',port), functools.partial(H, directory=d)) as httpd:
    httpd.serve_forever()
