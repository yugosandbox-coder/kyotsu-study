"""Find official answer PDFs; extract review candidates, never silently change scoring keys."""
import datetime as dt, hashlib, json, pathlib, re, subprocess, time, urllib.parse, urllib.request
from html.parser import HTMLParser
ROOT=pathlib.Path(__file__).resolve().parent
BASE='https://www.dnc.ac.jp'
class Links(HTMLParser):
    def __init__(self): super().__init__(); self.links=[]; self.href=None; self.parts=[]
    def handle_starttag(self,tag,attrs):
        if tag=='a': self.href=dict(attrs).get('href'); self.parts=[]
    def handle_data(self,data):
        if self.href: self.parts.append(data)
    def handle_endtag(self,tag):
        if tag=='a' and self.href: self.links.append((self.href,''.join(self.parts).strip())); self.href=None

def fetch(url,limit=10_000_000):
    if urllib.parse.urlsplit(url).hostname!='www.dnc.ac.jp': raise ValueError('Nonofficial URL')
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Kyotsu-study educational answer-source checker/1.0'}),timeout=30) as r:
        if urllib.parse.urlsplit(r.url).hostname!='www.dnc.ac.jp': raise ValueError('Nonofficial redirect')
        data=r.read(limit+1)
        if len(data)>limit: raise ValueError('Size limit')
        return data

def links(url):
    p=Links(); p.feed(fetch(url).decode('utf-8',errors='replace'));return [(urllib.parse.urljoin(url,u),n) for u,n in p.links if urllib.parse.urlsplit(urllib.parse.urljoin(url,u)).hostname=='www.dnc.ac.jp']

def subject(label):
    n=re.sub(r'\s','',label)
    if '訂正' in n or '補足' in n:return None
    if re.match(r'^国語\(?PDF',n,re.I):return 'japanese'
    if n.startswith(('歴史総合，日本史探究','歴史総合、日本史探究')):return 'history'
    if n.startswith(('リーディング','英語（リーディング）','英語(リーディング)')):return 'english'
    return None

def main():
    review=ROOT/'review';review.mkdir(exist_ok=True)
    catalog=[]; manifest=[]; errors=[]; yearnow=dt.date.today().year
    for year in range(max(2025,yearnow-2),yearnow+2):
        ry=year-2018
        for kind,suffix,jlabel in [('main','honsiken','本試験'),('sub','tuisaisiken','追・再試験')]:
            page=None; found=[]
            for base in ['kako_shiken_jouhou','kakomondai']:
                candidate=f'{BASE}/kyotsu/{base}/r{ry}/r{ry}_{suffix}_seikai.html'
                try:
                    ls=links(candidate); fs=[(u,subject(n)) for u,n in ls if subject(n) and ('pdf' in u.lower())];
                    if fs:page=candidate;found=fs;break
                except Exception:pass
            if not page: continue
            catalog.append({'label':f'{year}年度 {jlabel} 公式正答一覧','url':page})
            for url,s in found:
                ident=f'{year}-{kind}-{s}'
                try:
                    data=fetch(url);assert data.startswith(b'%PDF-'),'Not PDF'
                    path=review/(ident+'.pdf');path.write_bytes(data)
                    proc=subprocess.run(['pdftotext','-layout',str(path),str(review/(ident+'.txt'))],capture_output=True,timeout=30)
                    path.unlink(missing_ok=True)
                    manifest.append({'id':ident,'source':url,'sha256':hashlib.sha256(data).hexdigest(),'text_extracted':proc.returncode==0,'status':'review_required'})
                except Exception as exc: errors.append({'id':ident,'error':str(exc)})
                time.sleep(.3)
    if catalog:
        (ROOT/'catalog.json').write_text(json.dumps(catalog,ensure_ascii=False,indent=2),encoding='utf-8')
    (review/'manifest.json').write_text(json.dumps({'checked_at':dt.datetime.now(dt.timezone.utc).isoformat(),'sources':manifest,'errors':errors},ensure_ascii=False,indent=2),encoding='utf-8')
    print(f'{len(catalog)} official pages, {len(manifest)} PDF sources, {len(errors)} errors; reviewed keys unchanged.')
if __name__=='__main__': main()
