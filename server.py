"""Optional private single-business server. Deploy behind HTTPS and configure email owned by Don Sirup."""
import base64, datetime as dt, hashlib, hmac, http.cookies, http.server, json, mimetypes, os, pathlib, re, secrets, smtplib, sqlite3, ssl, subprocess, threading, time, uuid
from email.message import EmailMessage
from urllib.parse import urlsplit, parse_qs
import siigo
ROOT=pathlib.Path(__file__).resolve().parent
PUBLIC={'index.html','pedidos.html','shop.js','styles.css','core.js','app.js','pdf.js','manifest.webmanifest','sw.js','logo-pdf.js','icons/brand-logo.png','icons/brand-emblema.png','icons/icon-192.png','icons/icon-512.png'}
def env(name,default=''):return os.environ.get(name,default)
def password_hash(password,salt=None):
    salt=salt or secrets.token_bytes(16)
    return salt.hex()+':'+hashlib.scrypt(password.encode(),salt=salt,n=2**14,r=8,p=1).hex()
def verify(password,encoded):
    try:return hmac.compare_digest(password_hash(password,bytes.fromhex(encoded.split(':')[0])),encoded)
    except (ValueError,TypeError):return False
def initial():return {'schema':1,'issuer':{'name':'Don Sirup','legal':'','id':'','email':'','phone':'','address':'Cali, Colombia','payment':'','prefix':'CC','next':1},'clients':[],'products':[],'accounts':[],'documents':[],'orders':[],'inventory':[]}
def init_db(path):
    path=pathlib.Path(path);path.parent.mkdir(parents=True,exist_ok=True);con=sqlite3.connect(path)
    con.executescript('''CREATE TABLE IF NOT EXISTS state(id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL, payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS users(email TEXT PRIMARY KEY, password_hash TEXT NOT NULL, roles TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS outbox(account_id TEXT PRIMARY KEY, status TEXT NOT NULL, recipient TEXT NOT NULL, stamp TEXT NOT NULL, message_id TEXT);''')
    con.execute('INSERT OR IGNORE INTO state VALUES(1,0,?)',(json.dumps(initial(),ensure_ascii=False),));con.commit();con.close();os.chmod(path,0o600)
def checked_state(d):
    # Cross-check complex validation with the same dependency-free JS module.
    raw=json.dumps(d,ensure_ascii=False).encode()
    if len(raw)>2_000_000:raise ValueError('El tamaño del respaldo excede el límite.')
    result=subprocess.run(['node','--input-type=module','-e',"import {validateBackup} from './core.js';let s='';for await(const c of process.stdin)s+=c;validateBackup(JSON.parse(s));"],input=raw,capture_output=True,cwd=ROOT,timeout=5)
    if result.returncode:raise ValueError('Estado inválido: verifica los datos y los totales de las cuentas.')
    return json.dumps(d,ensure_ascii=False)
def email_ok(v):return isinstance(v,str) and len(v)<=254 and bool(re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',v)) and not any(c in v for c in '\r\n')
def smtp_ready():return bool(env('SMTP_HOST') and env('SMTP_FROM') and email_ok(env('SMTP_FROM')))
def send_smtp(account):
    recipient=account['client'].get('email','');sender=env('SMTP_FROM')
    if not email_ok(recipient) or not email_ok(sender):raise ValueError('Correo inválido.')
    pdf=subprocess.run(['node','render-pdf.mjs'],input=json.dumps(account,ensure_ascii=False).encode(),capture_output=True,cwd=ROOT,check=True,timeout=10).stdout
    if not pdf.startswith(b'%PDF-'):raise ValueError('No se pudo generar el PDF.')
    message=EmailMessage();message['From']=sender;message['To']=recipient;message['Subject']='Cuenta de cobro '+account['number']+' | Don Sirup'
    from email.utils import make_msgid
    message['Message-ID']=make_msgid()
    message.set_content('Hola, '+account['client']['name']+'.\n\nAdjuntamos tu cuenta de cobro '+account['number']+' por COP '+f"{account['total']:,}".replace(',','.')+'.\nVence el '+account['due']+'.\n\nGracias,\n'+account['issuer']['name'])
    message.add_attachment(pdf,maintype='application',subtype='pdf',filename=account['number']+'.pdf')
    context=ssl.create_default_context();mode=env('SMTP_MODE','starttls')
    if mode not in ('ssl','starttls'):raise ValueError('SMTP_MODE inválido; requiere TLS.')
    port=int(env('SMTP_PORT','465' if mode=='ssl' else '587'))
    if mode=='ssl':client=smtplib.SMTP_SSL(env('SMTP_HOST'),port,context=context,timeout=25)
    else:client=smtplib.SMTP(env('SMTP_HOST'),port,timeout=25)
    with client as smtp:
        if mode=='starttls':smtp.ehlo();smtp.starttls(context=context);smtp.ehlo()
        if env('SMTP_USER'):smtp.login(env('SMTP_USER'),env('SMTP_PASSWORD'))
        refused=smtp.send_message(message)
        if refused:raise RuntimeError('El servidor rechazó el destinatario.')
    return message['Message-ID']
def stamp():return dt.datetime.now(dt.timezone.utc).isoformat()
def create_server(db,encoded_password,origin='http://localhost:8787',host='127.0.0.1',port=8787,mailer=send_smtp,smtp_enabled=None,owner_email=''):
    if not encoded_password or ':' not in encoded_password:raise ValueError('Configura APP_PASSWORD_HASH antes de iniciar.')
    init_db(db)
    if owner_email:
        if not email_ok(owner_email):raise ValueError('Correo titular inválido.')
        with sqlite3.connect(db) as con:con.execute('INSERT OR IGNORE INTO users VALUES(?,?,?)',(owner_email.lower(),encoded_password,json.dumps(['admin','alejandro'])))
    sessions={};attempts={};guard=threading.Lock();secure=origin.startswith('https://');smtp_enabled=smtp_ready() if smtp_enabled is None else smtp_enabled
    class Handler(http.server.BaseHTTPRequestHandler):
        server_version='DonSirup/1';sys_version=''
        def log_message(self,*args):return # do not log customer data or credential requests
        def reply(self,status,data,extra=None):
            raw=json.dumps(data,ensure_ascii=False).encode();self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
            for k,v in (extra or {}).items():self.send_header(k,v)
            self.end_headers();self.wfile.write(raw)
        def body(self):
            length=int(self.headers.get('Content-Length','0'))
            if length<=0 or length>4_000_000:raise ValueError('Tamaño de solicitud inválido.')
            obj=json.loads(self.rfile.read(length))
            if not isinstance(obj,dict):raise ValueError('Solicitud inválida.')
            return obj
        def session(self):
            try:
                c=http.cookies.SimpleCookie(self.headers.get('Cookie',''));token=c['ds_session'].value
                with guard:
                    sess=sessions.get(token)
                    if sess and sess['expiry']>time.time():return token,sess
                    sessions.pop(token,None)
            except (KeyError,http.cookies.CookieError):pass
            return None,None
        def change_auth(self,sess,login=False):
            if self.headers.get('Origin')!=origin:return False
            return login or bool(sess and hmac.compare_digest(self.headers.get('X-CSRF-Token',''),sess['csrf']))
        def state(self,con):
            rev,raw=con.execute('SELECT revision,payload FROM state WHERE id=1').fetchone();d=json.loads(raw);d.setdefault('documents',[]);d.setdefault('orders',[]);d.setdefault('inventory',[]);return rev,d
        def do_GET(self):
            path=urlsplit(self.path).path.lstrip('/')
            if path=='api/public/products':
                with sqlite3.connect(db) as con:
                    _,d=self.state(con)
                return self.reply(200,{'products':[{k:p.get(k,'') for k in ('id','name','category','unit','price','publicDescription')} for p in d['products'] if p.get('active') is True and p.get('published') is True]})
            if path=='api/health':
                _,s=self.session();return self.reply(200,{'server':True,'authenticated':bool(s),'csrf':s['csrf'] if s else '', 'smtp':smtp_enabled,'emailLogin':bool(owner_email),'role':s.get('role') if s else '', 'roles':s.get('roles',[]) if s else []})
            if path=='api/siigo':
                _,sess=self.session()
                if not sess or sess.get('role') not in ('admin','alejandro'):return self.reply(403,{'error':'Perfil no autorizado.'})
                if not siigo.configured():return self.reply(503,{'error':'Siigo no configurado.'})
                args=parse_qs(urlsplit(self.path).query)
                try:return self.reply(200,siigo.read_page(args.get('kind',['products'])[0],int(args.get('page',['1'])[0])))
                except Exception:return self.reply(502,{'error':'No se pudo consultar Siigo. Verifica configuración y permisos.'})
            if path=='api/state':
                _,s=self.session()
                if not s:return self.reply(401,{'error':'Inicia sesión.'})
                with sqlite3.connect(db) as con:
                    rev,d=self.state(con);outbox=con.execute('SELECT account_id,status FROM outbox').fetchall()
                for a in d['accounts']:
                    match=next((o[1] for o in outbox if o[0]==a['id']),None)
                    if match and match!='sent':a['mailStatus']=match
                return self.reply(200,{'revision':rev,'state':d})
            if path.startswith('api/'):return self.reply(404,{'error':'Ruta no encontrada.'})
            path=path or 'index.html'
            if path not in PUBLIC:return self.reply(404,{'error':'Ruta no encontrada.'})
            raw=(ROOT/path).read_bytes();type_='application/manifest+json' if path.endswith('.webmanifest') else mimetypes.guess_type(path)[0] or 'application/octet-stream'
            self.send_response(200);self.send_header('Content-Type',type_);self.send_header('Content-Length',str(len(raw)));self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'");self.send_header('Referrer-Policy','no-referrer');self.send_header('Cache-Control','no-cache');self.end_headers();self.wfile.write(raw)
        def do_PUT(self):self.handle_write('PUT')
        def do_POST(self):self.handle_write('POST')
        def handle_write(self,method):
            path=urlsplit(self.path).path;token,sess=self.session()
            if not self.change_auth(sess,login=path in ('/api/login','/api/public/orders')):return self.reply(403,{'error':'Origen o autorización inválida.'})
            try:body=self.body()
            except (ValueError,TypeError,json.JSONDecodeError):return self.reply(400,{'error':'Solicitud inválida.'})
            if path=='/api/public/orders' and method=='POST':
                ip='order:'+self.client_address[0];now=time.time()
                with guard:
                    recent=[x for x in attempts.get(ip,[]) if now-x<300]
                    if len(recent)>=10:return self.reply(429,{'error':'Demasiadas solicitudes. Intenta más tarde.'})
                    recent.append(now);attempts[ip]=recent
                try:
                    customer=body['customer'];items=body['items']
                    if not isinstance(customer,dict) or not isinstance(items,list) or not 1<=len(items)<=50:raise ValueError()
                    name=customer.get('name','');email=customer.get('email','');phone=customer.get('phone','')
                    if not isinstance(name,str) or not 1<=len(name.strip())<=100 or not email_ok(email) or not isinstance(phone,str) or len(phone)>40:raise ValueError()
                    with sqlite3.connect(db) as con:
                        con.execute('BEGIN IMMEDIATE');rev,d=self.state(con);lines=[];seen=set()
                        for item in items:
                            pid=item['id'];qty=item['qty']
                            if not isinstance(pid,str) or pid in seen or type(qty) is not int or not 1<=qty<=100:raise ValueError()
                            seen.add(pid)
                            p=next((p for p in d['products'] if p['id']==pid and p.get('published') is True and p.get('active') is True),None)
                            if not p:raise ValueError()
                            price=p['price']
                            if type(price) is not int or price<0:raise ValueError()
                            lines.append({'productId':pid,'desc':p['name'],'qty':qty,'price':price})
                        total=sum(l['qty']*l['price'] for l in lines)
                        if total>999999999999:raise ValueError()
                        o={'id':str(uuid.uuid4()),'date':stamp(),'customer':{'name':name.strip(),'email':email,'phone':phone},'lines':lines,'total':total,'status':'new'}
                        d['orders'].insert(0,o);raw=json.dumps(d,ensure_ascii=False)
                        if len(raw.encode())>2_000_000:raise ValueError()
                        con.execute('UPDATE state SET revision=?,payload=? WHERE id=1',(rev+1,raw));con.commit()
                    return self.reply(201,{'id':o['id'],'total':total})
                except (ValueError,KeyError,TypeError):return self.reply(400,{'error':'Verifica productos, cantidades y datos de contacto.'})
            if path=='/api/login' and method=='POST':
                ip=self.client_address[0];now=time.time()
                with guard:
                    recent=[x for x in attempts.get(ip,[]) if now-x<300]
                    if len(recent)>=8:return self.reply(429,{'error':'Demasiados intentos. Espera cinco minutos.'})
                    recent.append(now);attempts[ip]=recent
                p=body.get('password')
                identity=body.get('email','');roles=['admin','alejandro'];hash_=encoded_password
                if owner_email:
                    if not email_ok(identity):return self.reply(401,{'error':'Credenciales incorrectas.'})
                    with sqlite3.connect(db) as con:row=con.execute('SELECT password_hash,roles FROM users WHERE email=?',(identity.lower(),)).fetchone()
                    if not row:return self.reply(401,{'error':'Credenciales incorrectas.'})
                    hash_,roles=row[0],json.loads(row[1])
                if not isinstance(p,str) or len(p)>256 or not verify(p,hash_):return self.reply(401,{'error':'Clave incorrecta.'})
                token=secrets.token_urlsafe(32);s={'csrf':secrets.token_urlsafe(32),'expiry':now+12*3600,'email':identity,'roles':roles,'role':roles[0]}
                with guard:sessions[token]=s;attempts.pop(ip,None)
                cookie='ds_session='+token+'; Path=/; HttpOnly; SameSite=Strict; Max-Age=43200'+('; Secure' if secure else '')
                return self.reply(200,{'ok':True},{'Set-Cookie':cookie})
            if not sess:return self.reply(401,{'error':'Inicia sesión.'})
            if path=='/api/role' and method=='POST':
                role=body.get('role')
                if role not in sess['roles']:return self.reply(403,{'error':'Perfil no autorizado.'})
                sess['role']=role;return self.reply(200,{'role':role})
            if path=='/api/users' and method=='POST':
                if sess.get('role') not in ('admin','alejandro'):return self.reply(403,{'error':'No puedes administrar usuarios.'})
                email=body.get('email','');password=body.get('password','');roles=body.get('roles',[])
                if not email_ok(email) or not isinstance(password,str) or not 16<=len(password)<=256 or not isinstance(roles,list) or not roles or any(r not in ('admin','alejandro','operador') for r in roles):return self.reply(400,{'error':'Datos inválidos. Usa contraseña única de mínimo 16 caracteres.'})
                try:
                    with sqlite3.connect(db) as con:con.execute('INSERT INTO users VALUES(?,?,?)',(email.lower(),password_hash(password),json.dumps(sorted(set(roles)))))
                except sqlite3.IntegrityError:return self.reply(409,{'error':'El correo ya tiene una identidad.'})
                return self.reply(201,{'ok':True})
            if path=='/api/logout' and method=='POST':
                with guard:sessions.pop(token,None)
                return self.reply(200,{'ok':True},{'Set-Cookie':'ds_session=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0'+('; Secure' if secure else '')})
            if path=='/api/state' and method=='PUT':
                try:new=body['state'];raw=checked_state(new)
                except (KeyError,ValueError,subprocess.SubprocessError):return self.reply(400,{'error':'Los datos no tienen un formato válido.'})
                with sqlite3.connect(db) as con:
                    con.execute('BEGIN IMMEDIATE');rev,old=self.state(con)
                    if rev!=body.get('revision'):return self.reply(409,{'error':'Los datos cambiaron en otro dispositivo. Recarga la sesión.'})
                    # Immutable issued accounts, status changes only; cannot overwrite an existing receipt's detail or lose it.
                    by_id={a['id']:a for a in new['accounts']};immutable=['number','date','due','lines','discount','subtotal','total','issuer','client','notes','issuedAt','sentAt']
                    for a in old['accounts']:
                        if a.get('number'):
                            b=by_id.get(a['id'])
                            if not b or any(a.get(k)!=b.get(k) for k in immutable):return self.reply(409,{'error':'No se puede alterar una cuenta emitida.'})
                            if a['status']!=b['status'] and (a['status']!='pending' or b['status'] not in ('paid','cancelled')):return self.reply(409,{'error':'Cambio de estado inválido.'})
                    oldmoves={m['id']:m for m in old.get('inventory',[])}
                    newmoves={m['id']:m for m in new.get('inventory',[])}
                    if any(newmoves.get(mid)!=m for mid,m in oldmoves.items()):return self.reply(409,{'error':'No se pueden alterar movimientos de inventario.'})
                    stock={}
                    for m in reversed(new.get('inventory',[])):
                        key=(m['productId'],m['unit'])
                        if m['type']=='opening':
                            if key in stock:return self.reply(400,{'error':'Apertura duplicada.'})
                            stock[key]=m['qty']
                        elif key not in stock:return self.reply(400,{'error':'Falta apertura de inventario.'})
                        else:
                            stock[key]+=(m['qty'] if m['type']=='in' else -m['qty'])
                            if stock[key]<0:return self.reply(400,{'error':'Existencia negativa.'})
                    oldorders={o['id']:o for o in old.get('orders',[])}
                    neworders={o['id']:o for o in new.get('orders',[])}
                    for oid,o in oldorders.items():
                        b=neworders.get(oid)
                        if not b or any(o.get(k)!=b.get(k) for k in ('date','customer','lines','total')):return self.reply(409,{'error':'No se pueden alterar los datos de un pedido recibido.'})
                        if b['status']!=o['status'] and b['status'] not in {'new':['accepted','rejected'],'accepted':['converted'],'converted':[],'rejected':[]}[o['status']]:return self.reply(409,{'error':'Estado de pedido inválido.'})
                    if set(neworders)!=set(oldorders):return self.reply(409,{'error':'No se pueden agregar pedidos desde el panel.'})
                    con.execute('UPDATE state SET revision=?,payload=? WHERE id=1',(rev+1,raw));con.commit()
                return self.reply(200,{'revision':rev+1})
            if path=='/api/send' and method=='POST':
                if not smtp_enabled:return self.reply(503,{'error':'Remitente SMTP no configurado.'})
                account_id=body.get('id');recipient=''
                if not isinstance(account_id,str):return self.reply(400,{'error':'Cuenta inválida.'})
                with sqlite3.connect(db) as con:
                    con.execute('BEGIN IMMEDIATE');rev,d=self.state(con)
                    if rev!=body.get('revision'):return self.reply(409,{'error':'Recarga la sesión: los datos cambiaron.'})
                    account=next((a for a in d['accounts'] if a['id']==account_id),None)
                    if not account or account['status'] not in ('pending','paid') or not account.get('number'):return self.reply(400,{'error':'Cuenta no disponible para envío.'})
                    if not email_ok(account['client'].get('email')):return self.reply(400,{'error':'Correo del cliente inválido.'})
                    recipient=account['client']['email']
                    if account.get('sentAt') or con.execute('SELECT 1 FROM outbox WHERE account_id=?',(account_id,)).fetchone():return self.reply(409,{'error':'Envío ya registrado o en verificación. No se duplicará.'})
                    con.execute('INSERT INTO outbox VALUES(?,?,?,?,NULL)',(account_id,'sending',recipient,stamp()));con.commit()
                try:message_id=mailer(account)
                except Exception:
                    with sqlite3.connect(db) as con:con.execute("UPDATE outbox SET status='uncertain' WHERE account_id=?",(account_id,))
                    return self.reply(502,{'error':'No se pudo verificar la entrega SMTP. Revisa el buzón antes de intentar otro envío.'})
                with sqlite3.connect(db) as con:
                    con.execute('BEGIN IMMEDIATE');rev,d=self.state(con);a=next(a for a in d['accounts'] if a['id']==account_id);a['sentAt']=stamp()
                    con.execute("UPDATE outbox SET status='sent',stamp=?,message_id=? WHERE account_id=?",(a['sentAt'],str(message_id),account_id));con.execute('UPDATE state SET revision=?,payload=? WHERE id=1',(rev+1,json.dumps(d,ensure_ascii=False)));con.commit()
                return self.reply(200,{'revision':rev+1,'state':d})
            return self.reply(404,{'error':'Ruta no encontrada.'})
    return http.server.ThreadingHTTPServer((host,port),Handler)
if __name__=='__main__':
    import argparse,getpass
    parser=argparse.ArgumentParser();parser.add_argument('--make-password-hash',action='store_true');args=parser.parse_args()
    if args.make_password_hash:
        p=getpass.getpass('Clave nueva: ');p2=getpass.getpass('Confirma: ')
        if len(p)<16 or p!=p2:raise SystemExit('Usa mínimo 16 caracteres y confirma correctamente.')
        print(password_hash(p));raise SystemExit(0)
    origin=env('PUBLIC_ORIGIN','http://localhost:8787');host=env('HOST','127.0.0.1');port=int(env('PORT','8787'))
    if origin.startswith('https://') and not env('APP_OWNER_EMAIL'):raise SystemExit('Producción requiere APP_OWNER_EMAIL.')
    if not origin.startswith('https://') and (origin!='http://localhost:8787' or host!='127.0.0.1'):raise SystemExit('Producción requiere PUBLIC_ORIGIN HTTPS y proxy TLS.')
    srv=create_server(env('DATABASE_PATH',str(ROOT/'data'/'cobros.sqlite3')),env('APP_PASSWORD_HASH'),origin,host,port,owner_email=env('APP_OWNER_EMAIL'))
    print('Don Sirup: servidor privado iniciado.',flush=True);srv.serve_forever()
