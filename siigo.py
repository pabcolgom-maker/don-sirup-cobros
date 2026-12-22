"""Read-only Siigo API starter. Never issues financial documents."""
import json, os, urllib.request, urllib.parse
BASE='https://api.siigo.com'
def configured():return all(os.getenv(k) for k in ('SIIGO_USERNAME','SIIGO_ACCESS_KEY','SIIGO_PARTNER_ID'))
def request(path,token=None,body=None,opener=urllib.request.urlopen):
    headers={'Content-Type':'application/json','Partner-Id':os.environ['SIIGO_PARTNER_ID']}
    if token:headers['Authorization']='Bearer '+token
    req=urllib.request.Request(BASE+path,headers=headers,data=json.dumps(body).encode() if body is not None else None,method='POST' if body is not None else 'GET')
    with opener(req,timeout=20) as r:return json.load(r)
def read_page(kind,page=1,opener=urllib.request.urlopen):
    if kind not in ('customers','products','invoices','vouchers'):raise ValueError('Recurso no permitido')
    if not isinstance(page,int) or not 1<=page<=10000:raise ValueError('Página inválida')
    if not configured():raise ValueError('Configura las credenciales oficiales de Siigo fuera de GitHub.')
    auth=request('/auth',body={'username':os.environ['SIIGO_USERNAME'],'access_key':os.environ['SIIGO_ACCESS_KEY']},opener=opener)
    return request('/v1/'+kind+'?'+urllib.parse.urlencode({'page':page,'page_size':25}),token=auth['access_token'],opener=opener)
