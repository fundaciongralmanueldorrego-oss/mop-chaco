"""Discover public survey publications; never turn unreviewed material into statistics."""
import datetime as dt, hashlib, html, json, re, time, unicodedata
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]/'public'/'data'

def norm(s): return ''.join(c for c in unicodedata.normalize('NFD',s.lower()) if not unicodedata.combining(c))
def get(url):
    for attempt in range(2):
        try:
            with urlopen(Request(url,headers={'User-Agent':'MOP-Chaco/1.0 (public research catalog)','Accept':'text/html,application/rss+xml,application/xml'}),timeout=18) as response:
                raw=response.read(3_000_001)
                if len(raw)>3_000_000: raise ValueError('Respuesta excede límite')
                return raw.decode(response.headers.get_content_charset() or 'utf-8',errors='replace')
        except (OSError,ValueError) as e:
            if attempt: raise
            time.sleep(2)
class Links(HTMLParser):
    def __init__(self): super().__init__(); self.links=[]; self.current=None
    def handle_starttag(self,tag,attrs):
        if tag=='a': self.current=[dict(attrs).get('href',''),[]]
    def handle_data(self,data):
        if self.current: self.current[1].append(data)
    def handle_endtag(self,tag):
        if tag=='a' and self.current:
            self.links.append((self.current[0], ' '.join(' '.join(self.current[1]).split())));self.current=None

def linklist(url):
    p=Links();p.feed(get(url));return [(urljoin(url,u),t) for u,t in p.links if u]
def safe_url(url):
    p=urlsplit(url);return p.scheme=='https' and bool(p.hostname) and not p.username and not p.password

def item(source,url,title,date=None,note='Pendiente de verificar población, fecha de campo, metodología y resultados de Chaco.'):
    if not safe_url(url): raise ValueError('Enlace inválido')
    return {'id':hashlib.sha256(url.encode()).hexdigest()[:24],'source':source,'title':title[:280],'url':url,'date':date,'note':note}

def ar():
    base='https://arlabs.com.ar/galeria'; found=[]
    for url,title in linklist(base):
        p=urlsplit(url); name=norm(p.path)
        if p.hostname=='arlabs.com.ar' and re.search(r'(presentacion.encuesta|informe.chaco)',name):
            found.append(item('AR Labs',url,'Publicación AR Labs · '+p.path.rsplit('/',1)[-1].replace('_',' ').replace('-',' '),note='Revisar acceso autorizado y ficha técnica. No se extrae contenido restringido.'))
    return found

def cb():
    found=[]
    for url,title in linklist('https://cbglobaldata.com/es/rankings/'):
        p=urlsplit(url);n=norm(p.path)
        if p.hostname=='cbglobaldata.com' and re.search(r'(ranking.*gobernadores|gobernadores.*intendentes)',n) and not n.rstrip('/').endswith('/gobernadores'):
            found.append(item('CB Global Data',url,'Informe federal · '+p.path.rstrip('/').split('/')[-1].replace('-',' '),note='Informe federal: verificar únicamente segmento chaqueño antes de incorporar datos.'))
    return found

def news(source,query):
    url='https://news.google.com/rss/search?'+urlencode({'q':query,'hl':'es-419','gl':'AR','ceid':'AR:es-419'})
    root=ET.fromstring(get(url)); found=[]
    for node in root.findall('./channel/item')[:30]:
        title=html.unescape(node.findtext('title') or '').strip(); href=node.findtext('link') or ''; txt=norm(title)
        if not title or not safe_url(href): continue
        if not any(t in txt for t in ('chaco','chaquen','resistencia','barranqueras','saenz pena','castelli','villa angela','fontana')): continue
        if not any(t in txt for t in ('encuesta','sondeo','opinion','percepcion','estudio','relevamiento')): continue
        d=node.findtext('pubDate'); date=None
        if d:
            from email.utils import parsedate_to_datetime
            try: date=parsedate_to_datetime(d).date().isoformat()
            except (ValueError,TypeError): pass
        found.append(item(source,href,title,date,'Hallazgo de buscador de noticias; la fecha es de publicación, no de trabajo de campo. Confirmar autoría y ámbito chaqueño.'))
    return found

def load(name): return json.loads((ROOT/f'{name}.json').read_text(encoding='utf-8'))
def save(name,payload):
    p=ROOT/f'{name}.json'; tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');tmp.replace(p)
def validate(studies):
    ids=set()
    for s in studies:
        assert s['id'] not in ids and safe_url(s['url']); ids.add(s['id'])
        assert all(s.get(k) for k in ['source','title','territory','period','population','methodology','limitations','reviewed_at'])
        for m in s['metrics']:
            assert m['unit']=='percent' and isinstance(m['value'],(int,float)) and 0<=m['value']<=100

def main():
    studies=load('studies')['items']; validate(studies)
    old=load('candidates')['items']; by_url={x['url']:x for x in old}; reviewed_urls={s['url'] for s in studies}
    collectors=[('AR Labs',ar),('CB Global Data',cb),('Solmoirago',lambda:news('Solmoirago','Chaco Solmoirago encuesta')),('Consultora del Interior',lambda:news('Consultora del Interior','Chaco "Consultora del Interior" encuesta')),('UNNE / CONICET',lambda:news('UNNE / CONICET','Chaco UNNE CONICET encuesta percepción')),('Organismos públicos',lambda:news('Organismos públicos','Chaco municipio encuesta consulta ciudadana'))]
    logs=[]
    for name,fn in collectors:
        try:
            items=fn(); added=0
            for x in items:
                if x['url'] in reviewed_urls or x['url'] in by_url: continue
                by_url[x['url']]=x; added+=1
            logs.append({'source':name,'status':'ok' if items else 'no_candidates','detected':len(items),'new':added})
        except Exception as e:
            logs.append({'source':name,'status':'error','error':str(e)[:300]})
        print(json.dumps(logs[-1],ensure_ascii=False),flush=True)
    save('candidates',{'schema_version':1,'items':list(by_url.values())})
    errors=sum(x['status']=='error' for x in logs); total=len(logs)
    save('status',{'schema_version':1,'checked_at':dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),'summary':f'{total-errors}/{total} conectores respondieron; {errors} con error. Los hallazgos no son resultados validados.','sources':logs})
    # Workflow publishes the actual status even during an external outage; the next step then marks the outage.
    return errors,total
if __name__=='__main__': main()
