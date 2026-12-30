import base64,http.server,json,threading,unittest
import zocalhost
class Echo(http.server.BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def do_POST(self):
  data=self.rfile.read(int(self.headers['Content-Length']))
  self.send_response(201);self.end_headers();self.wfile.write(data)
class ForwardTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Echo);threading.Thread(target=cls.server.serve_forever,daemon=True).start()
 @classmethod
 def tearDownClass(cls):cls.server.shutdown();cls.server.server_close()
 def request(self,**patch):
  msg={'id':'synthetic','method':'POST','path':'/demo','host':'myapp.zocalho.st','headers':[],'body':base64.b64encode(b'hello').decode(),**patch}
  return zocalhost.forward_local(msg,self.server.server_port)
 def test_forward(self):
  r=self.request();self.assertEqual(r['status'],201);self.assertEqual(base64.b64decode(r['body']),b'hello')
 def test_absolute_path_rejected(self):self.assertEqual(self.request(path='http://example.com/')['status'],502)
 def test_double_slash_rejected(self):self.assertEqual(self.request(path='//example.com/')['status'],502)
 def test_wrong_host_rejected(self):self.assertEqual(self.request(host='example.com')['status'],502)
 def test_connect_rejected(self):self.assertEqual(self.request(method='CONNECT')['status'],502)
 def test_header_injection_rejected(self):self.assertEqual(self.request(headers=[['X-Bad','hi\r\nHost: evil']])['status'],502)
 def test_large_request_rejected(self):self.assertEqual(self.request(body=base64.b64encode(b'x'*(zocalhost.MAX_REQ+1)).decode())['status'],413)
if __name__=='__main__':unittest.main()

