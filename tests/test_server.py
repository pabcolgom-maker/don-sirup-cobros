import unittest, tempfile, threading, pathlib, urllib.request, urllib.error, json, http.cookiejar, subprocess
import server
class PrivateServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.mail=[]
        cls.srv=server.create_server(pathlib.Path(cls.tmp.name)/'test.db',server.password_hash('test-only-passphrase'),origin='http://localhost',port=0,smtp_enabled=True,mailer=lambda a: cls.mail.append(a) or '<fake@example.test>')
        cls.base='http://127.0.0.1:'+str(cls.srv.server_port);cls.thread=threading.Thread(target=cls.srv.serve_forever,daemon=True);cls.thread.start()
    @classmethod
    def tearDownClass(cls):cls.srv.shutdown();cls.srv.server_close();cls.tmp.cleanup()
    def call(self,path,method='GET',body=None,csrf=None,origin='http://localhost',opener=None):
        if opener is None:opener=self.opener
        headers={'Origin':origin,'Content-Type':'application/json'}
        if csrf:headers['X-CSRF-Token']=csrf
        try:
            with opener.open(urllib.request.Request(self.base+path,data=json.dumps(body).encode() if body is not None else None,method=method,headers=headers),timeout=10) as r:return r.status,json.loads(r.read())
        except urllib.error.HTTPError as e:return e.code,json.loads(e.read())
    def test_private_lifecycle(self):
        self.opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.assertEqual(self.call('/api/state')[0],401)
        self.assertEqual(self.call('/api/login','POST',{'password':'bad'})[0],401)
        self.assertEqual(self.call('/api/login','POST',{'password':'test-only-passphrase'})[0],200)
        _,health=self.call('/api/health');self.assertTrue(health['authenticated']);csrf=health['csrf']
        _,data=self.call('/api/state');d=data['state'];d['issuer'].update(legal='Test legal',id='FAKE-0');d['clients'].append({'id':'c','name':'Test Client','taxId':'FAKE-1','email':'client@example.test'})
        d['accounts'].append({'id':'a','number':'CC-00001','date':'2026-12-22','due':'2026-12-29','lines':[{'desc':'Test','qty':2,'price':1000}],'discount':0,'subtotal':2000,'total':2000,'issuer':d['issuer'].copy(),'client':d['clients'][0].copy(),'status':'pending','issuedAt':'2026-12-22T00:00:00Z','sentAt':None})
        self.assertEqual(self.call('/api/state','PUT',{'revision':0,'state':d})[0],403)
        self.assertEqual(self.call('/api/state','PUT',{'revision':0,'state':d},csrf,origin='https://evil.test')[0],403)
        self.assertEqual(self.call('/api/state','PUT',{'revision':0,'state':d},csrf)[0],200)
        self.assertEqual(self.call('/api/state','PUT',{'revision':0,'state':d},csrf)[0],409)
        d['accounts'][0]['lines'][0]['price']=1500;d['accounts'][0]['total']=d['accounts'][0]['subtotal']=3000
        self.assertEqual(self.call('/api/state','PUT',{'revision':1,'state':d},csrf)[0],409)
        code,data=self.call('/api/send','POST',{'id':'a','revision':1},csrf);self.assertEqual(code,200);self.assertTrue(data['state']['accounts'][0]['sentAt']);self.assertEqual(len(self.mail),1)
        self.assertEqual(self.call('/api/send','POST',{'id':'a','revision':2},csrf)[0],409)
        self.assertEqual(len(self.mail),1)
        self.assertEqual(self.call('/api/logout','POST',{},csrf)[0],200);self.assertEqual(self.call('/api/state')[0],401)

    def test_public_orders_isolation(self):
        self.opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.assertEqual(self.call('/api/login','POST',{'password':'test-only-passphrase'})[0],200)
        _,health=self.call('/api/health');csrf=health['csrf']
        _,data=self.call('/api/state');d=data['state'];rev=data['revision']
        d['products']=[{'id':'demo-visible','name':'Ficticio','price':1234,'active':True,'published':True,'source':'SECRET','ingredients':'SECRET'},{'id':'demo-hidden','name':'No publicado','price':100,'active':True,'published':False}]
        self.assertEqual(self.call('/api/state','PUT',{'revision':rev,'state':d},csrf)[0],200)
        anon=urllib.request.build_opener()
        _,cat=self.call('/api/public/products',opener=anon);self.assertEqual(len(cat['products']),1);self.assertNotIn('SECRET',json.dumps(cat))
        request={'customer':{'name':'Test','email':'order@example.test'},'items':[{'id':'demo-hidden','qty':1}]}
        self.assertEqual(self.call('/api/public/orders','POST',request,opener=anon)[0],400)
        request['items']=[{'id':'demo-visible','qty':3,'price':1}]
        self.assertEqual(self.call('/api/public/orders','POST',request,origin='https://evil.test',opener=anon)[0],403)
        code,order=self.call('/api/public/orders','POST',request,opener=anon);self.assertEqual(code,201);self.assertEqual(order['total'],3702);self.assertNotIn('customer',order)
        self.assertEqual(self.call('/api/state',opener=anon)[0],401)
        _,latest=self.call('/api/state');o=latest['state']['orders'][0];self.assertEqual(o['total'],3702)
        o['status']='accepted';self.assertEqual(self.call('/api/state','PUT',{'revision':latest['revision'],'state':latest['state']},csrf)[0],200)
        _,latest=self.call('/api/state');latest['state']['orders'][0]['customer']['name']='changed';self.assertEqual(self.call('/api/state','PUT',{'revision':latest['revision'],'state':latest['state']},csrf)[0],409)

    def test_roles(self):
        with tempfile.TemporaryDirectory() as tmp:
            srv=server.create_server(pathlib.Path(tmp)/'roles.db',server.password_hash('test-only-own-passphrase'),origin='http://localhost',port=0,owner_email='owner@example.test')
            th=threading.Thread(target=srv.serve_forever,daemon=True);th.start();prev=self.base;self.base='http://127.0.0.1:'+str(srv.server_port)
            try:
                self.opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
                self.assertEqual(self.call('/api/login','POST',{'password':'test-only-own-passphrase'})[0],401)
                self.assertEqual(self.call('/api/login','POST',{'email':'owner@example.test','password':'test-only-own-passphrase'})[0],200)
                _,h=self.call('/api/health');self.assertEqual(set(h['roles']),{'admin','alejandro'});csrf=h['csrf']
                self.assertEqual(self.call('/api/role','POST',{'role':'alejandro'},csrf)[0],200)
                self.assertEqual(self.call('/api/users','POST',{'email':'operator@example.test','password':'test-unique-operator-passphrase','roles':['operador']},csrf)[0],201)
                self.call('/api/logout','POST',{},csrf)
                self.assertEqual(self.call('/api/login','POST',{'email':'operator@example.test','password':'test-unique-operator-passphrase'})[0],200)
                _,h=self.call('/api/health');csrf=h['csrf']
                self.assertEqual(self.call('/api/users','POST',{'email':'bad@example.test','password':'test-unique-operator-passphrase','roles':['admin']},csrf)[0],403)
                self.assertEqual(self.call('/api/role','POST',{'role':'admin'},csrf)[0],403)
                self.assertEqual(self.call('/api/siigo')[0],403)
            finally:self.base=prev;srv.shutdown();srv.server_close()
    def test_siigo_read_only_adapter(self):
        import io, os
        from unittest.mock import patch
        import siigo
        calls=[]
        def mock(req,timeout):
            calls.append((req.full_url,req.get_method()))
            if req.get_method()=='POST':
                self.assertTrue(req.full_url.endswith('/auth'))
                return io.BytesIO(b'{"access_token":"mock"}')
            self.assertTrue(req.full_url.endswith('/v1/products?page=1&page_size=25'))
            self.assertEqual(req.get_header('Authorization'),'Bearer mock')
            return io.BytesIO(b'{"results":[{"id":"fictional"}]}')
        with patch.dict(os.environ,{'SIIGO_USERNAME':'fake','SIIGO_ACCESS_KEY':'fake','SIIGO_PARTNER_ID':'fake'}):
            self.assertEqual(siigo.read_page('products',opener=mock)['results'][0]['id'],'fictional')
            with self.assertRaises(ValueError):siigo.read_page('issue_invoice',opener=mock)
        self.assertEqual(len(calls),2)
