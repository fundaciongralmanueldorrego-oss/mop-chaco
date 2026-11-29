"""MOP: bounded public discovery and provisional extraction. No automated validation."""
import datetime as dt, hashlib, html, json, re, sys, time, unicodedata, ssl
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlencode, urlunsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET
from email.utils import parsedate_to_datetime
ROOT=Path(__file__).resolve().parents[1]/'public'/'data'

def norm(s): return ' '.join(re.sub(r'[^a-z0-9]+',' ',''.join(c for c in unicodedata.normalize('NFD',str(s).lower()) if not unicodedata.combining(c))).split())
def get(url):
    for attempt in range(2):
        try:
            with urlopen(Request(url,headers={'User-Agent':'MOP-Chaco/3.0 (public research catalog)','Accept':'text/html,application/rss+xml,application/xml'}),timeout=15) as response:
                if urlsplit(response.geturl()).scheme!='https': raise ValueError('Redirección no HTTPS')
                raw=response.read(3_000_001)
                if len(raw)>3_000_000: raise ValueError('Respuesta excede límite')
                return raw.decode(response.headers.get_content_charset() or 'utf-8',errors='replace')
        except (OSError,ValueError) as e:
            if attempt or isinstance(getattr(e,'reason',None),ssl.SSLCertVerificationError): raise
            time.sleep(1)
class Doc(HTMLParser):
    def __init__(self): super().__init__(convert_charrefs=True);self.links=[];self.a=None;self.text=[];self.rows=[];self.row=None;self.cell=None
    def handle_starttag(self,tag,attrs):
        if tag=='a': self.a=[dict(attrs).get('href',''),[]]
        if tag=='tr': self.row=[]
        if tag in ('td','th') and self.row is not None: self.cell=[]
    def handle_data(self,data):
        self.text.append(data)
        if self.a is not None: self.a[1].append(data)
        if self.cell is not None: self.cell.append(data)
    def handle_endtag(self,tag):
        if tag=='a' and self.a is not None: self.links.append((self.a[0],' '.join(' '.join(self.a[1]).split())));self.a=None
        if tag in ('td','th') and self.cell is not None and self.row is not None: self.row.append(' '.join(' '.join(self.cell).split()));self.cell=None
        if tag=='tr' and self.row is not None: self.rows.append(self.row);self.row=None;self.cell=None

def parse(raw): p=Doc();p.feed(raw);return p

def safe(url):
    try:
        p=urlsplit(url);return p.scheme=='https' and bool(p.hostname) and not p.username and not p.password
    except ValueError:return False

def canon(url):
    p=urlsplit(url);path=p.path.rstrip('/') or '/';return urlunsplit((p.scheme,p.netloc.lower(),path,p.query if 'news.google.com' in p.netloc else '', ''))
def item(source,url,title,date=None,note='Pendiente de verificar población, metodología y resultados de Chaco.',**kw):
    if not safe(url): raise ValueError('Enlace inválido')
    return {'id':hashlib.sha256(canon(url).encode()).hexdigest()[:24],'source':source,'title':title[:280],'url':url,'date':date,'note':note,**kw}

OUTSIDE=('chaco paraguayo','chaco boliviano','camiri','kareimba','boqueron','infonegocios paraguay','abc color','encuesta agropecuaria','encuesta abierta de interes sobre el chino','region chaqueña de camiri','chaco central paraguay')
NATIONAL=('de los argentinos','de los hogares argentinos','a nivel nacional','del pais','encuesta nacional','en todo el pais','argentina en general')
LOCAL=('chaco','chaquen','resistencia','barranqueras','saenz pena','castelli','villa angela','fontana','charata','quitilipi','machagai','las brenas','tres isletas','puerto bermejo','san martin','puerto vilelas','general vedia','la leonesa','las palmas','pampa del infierno','juana alicia','impenetrable')
# Do not infer locality solely from the publisher's name or country setting.
def local_title(title):
    t=norm(re.split(r'\s[-–—|]\s',title,maxsplit=1)[0]);return any(x in t for x in LOCAL)
def outside(x):
    t=norm(x.get('title',''));head=norm(re.split(r'\s[-–—|]\s',x.get('title',''),maxsplit=1)[0]);return any(norm(y) in t for y in OUTSIDE) or (any(y in head for y in NATIONAL) and not local_title(x.get('title','')))

def rss(name,query):
    url='https://news.google.com/rss/search?'+urlencode({'q':query,'hl':'es-419','gl':'AR','ceid':'AR:es-419'})
    root=ET.fromstring(get(url));found=[]
    if root.find('channel') is None:raise ValueError('RSS sin canal')
    for node in root.findall('./channel/item')[:45]:
        title=html.unescape(node.findtext('title') or '').strip();href=node.findtext('link') or '';n=norm(title)
        if not title or not safe(href) or not local_title(title):continue
        if not any(t in n for t in ('encuesta','sondeo','opinion','percepcion','estudio','relevamiento','satisfaccion','consulta ciudadana')):continue
        date=None
        try:date=parsedate_to_datetime(node.findtext('pubDate') or '').date().isoformat()
        except (ValueError,TypeError,OverflowError):pass
        source=node.findtext('source') or 'Medio por confirmar'
        x=item(name,href,title,date,'Hallazgo periodístico; autoría del estudio, fecha de campo, territorio y metodología por confirmar.',publisher=source)
        if not outside(x):found.append(x)
    return found

def ar():
    base='https://arlabs.com.ar/galeria';found=[]
    for href,title in parse(get(base)).links:
        url=urljoin(base,href);p=urlsplit(url);n=norm(p.path)
        if p.hostname=='arlabs.com.ar' and ('presentacion encuesta' in n or 'informe chaco' in n):
            found.append(item('AR Labs',url,title or p.path,'',note='Informe directo; consultar ficha técnica.'))
    return found

def cb():
    base='https://cbglobaldata.com/es/rankings/';found=[]
    for href,title in parse(get(base)).links:
        url=urljoin(base,href);p=urlsplit(url);n=norm(p.path)
        if p.hostname in ('cbglobaldata.com','www.cbglobaldata.com') and 'ranking' in n and ('gobernadores' in n or 'intendentes' in n) and re.search(r'20\d\d',n):
            found.append(item('CB Global Data',url,title or p.path,note='Informe federal; revisar segmento Chaco.'))
    return found

def cb_fallback():
    try:return cb()
    except Exception as e:
        rows=rss('CB Global Data','Chaco Argentina "CB Consultora" encuesta')
        if not rows:raise RuntimeError('Catálogo directo: '+str(e)+'; RSS alternativo sin hallazgos') from e
        # Report fallback explicitly, not a direct retrieval.
        for x in rows:x['note']='Catálogo directo no disponible; hallazgo alternativo en prensa. '+x['note']
        return rows

# Extract only explicit percentages under an identified problem-priority table,
# for AR Labs primary reports with Chaco, a date/year and sample disclosed.
# Keep as candidate data; never automatically promote it to reviewed studies.
def extract_ar(raw):
    d=parse(raw);text=' '.join(d.text);n=norm(text)
    if not ('chaco' in n and 'ar labs' in n and ('muestra' in n or 'casos efectivos' in n) and re.search(r'\b20\d{2}\b',n)):return []
    active=False;rows=[]
    for r in d.rows:
        if len(r)<2:active=False;continue
        header=norm(r[0]);col=norm(r[1]);
        if header in ('problema principal','problematica prioritaria','problema prioritario') and ('porcentaje' in col or '%' in r[1]): active=True;continue
        if not active:continue
        if not re.fullmatch(r'\s*\d{1,3}(?:[.,]\d+)?\s*%\s*',r[1]):active=False;continue
        v=float(r[1].replace('%','').replace(',','.').strip())
        if not 0<=v<=100 or not r[0].strip():active=False;continue
        rows.append({'label':r[0][:160],'value':v,'unit':'percent','status':'extracción preliminar no validada'})
        if len(rows)>=20:break
    return rows if len(rows)>=2 else []

def load(name,default=None):
    p=ROOT/f'{name}.json'
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else default

def save(name,payload):
    p=ROOT/f'{name}.json';tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');tmp.replace(p)

def validate(studies):
    ids=set()
    for s in studies:
        if s['id'] in ids or not safe(s['url']):raise ValueError('Ficha repetida o inválida')
        ids.add(s['id'])
        if not all(s.get(k) for k in ('source','title','territory','period','population','methodology','limitations','reviewed_at')):raise ValueError('Ficha incompleta '+s['id'])
        for m in s['metrics']:
            if m['unit']!='percent' or not isinstance(m['value'],(int,float)) or not 0<=m['value']<=100:raise ValueError('Medición inválida '+s['id'])

def registry():
    rows=[('AR Labs','https://arlabs.com.ar/galeria','Catálogo público; extracción preliminar de tablas compatibles.',ar),('CB Global Data','https://cbglobaldata.com/es/rankings/','Catálogo directo o búsqueda en medios, sin desactivar TLS.',cb_fallback)]
    configs=[('Solmoirago','Solmoirago encuesta'),('Consultora del Interior','"Consultora del Interior" encuesta'),('INDICUS','INDICUS encuesta'),('Consultora Litoral','"Consultora Litoral" encuesta'),('Gargol','Gargol encuesta'),('QSocialNow','QSocialNow encuesta'),('ISEPCi','ISEPCi relevamiento hogares'),('UNNE / CONICET','(UNNE OR CONICET) (encuesta OR percepción)'),('Defensoría del Pueblo','"Defensoría del Pueblo" encuesta satisfacción'),('Organismos públicos','(municipio OR gobierno) encuesta consulta ciudadana'),('Diario Norte','site:diarionorte.com encuesta'),('Chaco Ahora','site:chacoahora.com encuesta'),('La Voz del Chaco','site:diariolavozdelchaco.com encuesta'),('Noticias Chaco','site:noticiaschaco.com encuesta'),('Chaco Prensa','site:chacoprensa.com encuesta'),('DataChaco','site:datachaco.com encuesta'),('Diario TAG','site:diariotag.com encuesta'),('EsChaco','site:eschaco.com encuesta'),('Chaco Día por Día','site:chacodiapordia.com encuesta'),('Otras consultoras','consultora (encuesta OR sondeo)'),('Seguridad','(encuesta OR sondeo) (inseguridad OR delitos OR victimización)'),('Infraestructura','(encuesta OR consulta OR percepción) (pavimento OR calles OR rutas OR desagües OR infraestructura)'),('Agua y energía','(encuesta OR sondeo) (SAMEEP OR SECHEEP OR agua OR electricidad)'),('Salud','(encuesta OR estudio OR satisfacción) (hospital OR salud OR INSSSEP)'),('Educación','(encuesta OR sondeo) (educación OR escuelas OR docentes)'),('Empleo y economía','(encuesta OR sondeo) (empleo OR salarios OR pobreza)'),('Vivienda','(encuesta OR estudio) (vivienda OR barrios)'),('Transporte','(encuesta OR satisfacción) (transporte OR colectivos)'),('INDEC','site:indec.gob.ar (encuesta OR victimización)')]
    for name,q in configs:
        full='(Chaco OR Resistencia OR Barranqueras OR "Sáenz Peña") Argentina '+q
        rows.append((name,None,'Búsqueda de publicaciones; corroborar autoría y alcance.',lambda name=name,full=full:rss(name,full)))
    return rows

def collect(entry):
    name,url,method,fn=entry
    try:
        rows=fn();return rows,{'source':name,'status':'ok' if rows else 'no_candidates','detected':len(rows),'new':0}
    except Exception as e:return [],{'source':name,'status':'error','error':str(e)[:350]}

def sync():
    studies=load('studies')['items'];validate(studies)
    old=load('candidates',{'items':[]})['items'];rejected=load('excluded',{'items':[]})['items'];by_url={};by_title=set();reviewed={canon(s['url']) for s in studies};rejected_urls={x['url'] for x in rejected}
    def add(x):
        if not safe(x.get('url','')):return False
        u=canon(x['url']);t=norm(x['title'])
        if outside(x):
            if x['url'] not in rejected_urls:rejected.append(x);rejected_urls.add(x['url'])
            return False
        if u in reviewed or u in by_url or t in by_title:return False
        by_url[u]=x;by_title.add(t);return True
    for x in old:add(x)
    entries=registry()
    with ThreadPoolExecutor(max_workers=6) as pool:collected=list(pool.map(collect,entries))
    logs=[]
    for rows,log in collected:
        for x in rows:
            if add(x):log['new']+=1
        logs.append(log);print(json.dumps(log,ensure_ascii=False),flush=True)
    # A limited number of direct AR candidate pages, never search news redirect URLs for extraction.
    extraction=[]
    for x in [x for x in by_url.values() if urlsplit(x['url']).hostname=='arlabs.com.ar' and re.search(r'presentacion.encuesta|informe.chaco',urlsplit(x['url']).path) and not x.get('preliminary_metrics')][:5]:
        try:
            metrics=extract_ar(get(x['url']))
            if metrics:x['preliminary_metrics']=metrics;x['note']+=' Tabla temática extraída automáticamente; no validada.'
            extraction.append({'url':x['url'],'count':len(metrics)})
        except Exception as e:extraction.append({'url':x['url'],'error':str(e)[:250]})
    errors=sum(x['status']=='error' for x in logs);new=sum(x.get('new',0) for x in logs)
    save('candidates',{'schema_version':1,'items':list(by_url.values())});save('excluded',{'schema_version':1,'items':rejected})
    save('sources',{'schema_version':1,'items':[{'name':n,'url':u,'method':me} for n,u,me,f in entries]})
    save('status',{'schema_version':1,'checked_at':dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),'summary':f'{len(logs)-errors}/{len(logs)} conectores respondieron; {errors} errores; {new} nuevas referencias; {len(studies)} estudios documentados. Las referencias no son evidencia validada.','sources':logs,'extraction':extraction,'excluded':len(rejected)})
    return errors,len(logs)

def selftest():
    assert outside({'title':'Encuesta en Boquerón del Chaco paraguayo'}) and not outside({'title':'Encuesta de seguridad en Chaco Argentina'})
    assert not local_title('Encuesta nacional sobre empleo - Noticias Chaco')
    assert local_title('Encuesta de seguridad en Resistencia - Diario Norte')
    assert canon('https://arlabs.com.ar/informe-chaco-2026/#x')==canon('https://arlabs.com.ar/informe-chaco-2026')
    f='<p>AR Labs Chaco muestra 922 casos efectivos 2026</p><table><tr><th>Problema principal</th><th>Porcentaje (%)</th></tr><tr><td>Agua</td><td>20%</td></tr><tr><td>Seguridad</td><td>10,5%</td></tr><tr><td>Otros</td><td>no dato</td></tr></table>'
    assert [r['value'] for r in extract_ar(f)]==[20,10.5] and not extract_ar(f.replace('Chaco','Corrientes'))
    validate(load('studies')['items']);print('Pruebas de catálogo, extracción y territorio: OK')
if __name__=='__main__':
    if '--self-test' in sys.argv:selftest()
    else:sync()
