# Recolecta convocatorias (special issues / collections) de editoriales que lo permiten en su robots.txt.
# Fuentes: BioMed Central / SpringerOpen, Springer Nature (link.springer.com/*/collections), Nature (collections), Frontiers (research topics).
# NO incluye Elsevier (robots Disallow: /), MDPI (bloquea el acceso), Wiley, Taylor & Francis ni SAGE (no permiten recogida automática).
# Uso: python -I harvest_si.py <revistas.json> <salida.json>
import json, re, sys, time, html, urllib.request, urllib.parse, datetime, concurrent.futures as cf

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36',
      'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8', 'Accept-Language': 'en-US,en;q=0.9'}
TIMEOUT = 30

def get(url):
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                raw = r.read()
                if r.headers.get('Content-Encoding') == 'gzip':
                    import gzip; raw = gzip.decompress(raw)
                return raw.decode('utf-8', 'ignore')
        except Exception as e:
            if i == 2: return ''
            time.sleep(2 * (i + 1))
    return ''

MONTHS = {m: i + 1 for i, m in enumerate(['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december'])}
def parse_date(t):
    if not t: return None
    t = html.unescape(t).strip()
    m = re.search(r'(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})', t)
    if m and m.group(2).lower() in MONTHS:
        return '%04d-%02d-%02d' % (int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))
    m = re.search(r'([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})', t)
    if m and m.group(1).lower() in MONTHS:
        return '%04d-%02d-%02d' % (int(m.group(3)), MONTHS[m.group(1).lower()], int(m.group(2)))
    m = re.search(r'(\d{4})-(\d\d)-(\d\d)', t)
    return m.group(0) if m else None

def clean(t):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', t))).strip()

def bmc(domain, jname):
    out = []
    s = get('https://%s/articles/collections' % domain)
    for m in re.finditer(r'<article class="app-card-collection">(.*?)</article>', s, re.S):
        c = m.group(1)
        a = re.search(r'href="(/collections/[^"]+)"[^>]*>\s*(.*?)</a>', c, re.S)
        if not a: continue
        st = re.search(r'Submission status</dt>\s*<dd>\s*([^<]+)', c)
        dl = re.search(r'Submission deadline</dt>\s*<dd>\s*([^<]+)', c)
        desc = re.search(r'app-card-collection__text">(.*?)</div>', c, re.S)
        out.append(dict(title=clean(a.group(2)), url='https://%s%s' % (domain, a.group(1)), journal=jname, publisher='BMC',
                        status=(st.group(1).strip() if st else ''), deadline=parse_date(dl.group(1) if dl else ''),
                        desc=clean(desc.group(1))[:340] if desc else ''))
    return out

def springer(jid, jname):
    out = []
    s = get('https://link.springer.com/journal/%s/collections' % jid)
    for m in re.finditer(r'href="(/collections/[A-Za-z0-9]+)"[^>]*>\s*(.*?)</a>(.{0,2400}?)(?=href="/collections/|</main)', s, re.S):
        tail = re.sub(r'\s+', ' ', m.group(3))
        st = re.search(r'(?:Submission status|status)\D{0,40}?(Open|Closed)', tail, re.I)
        dl = re.search(r'(\d{1,2} [A-Za-z]+ \d{4})', tail)
        t = clean(m.group(2))
        if not t or len(t) < 4: continue
        out.append(dict(title=t, url='https://link.springer.com' + m.group(1), journal=jname, publisher='Springer',
                        status=(st.group(1) if st else ''), deadline=parse_date(dl.group(1) if dl else ''), desc=''))
    return out

def nature(path, jname):
    out = []
    s = get('https://www.nature.com/%s/collections' % path)
    for m in re.finditer(r'<article[^>]*>(.*?)</article>', s, re.S):
        c = m.group(1)
        a = re.search(r'href="((?:https://www\.nature\.com)?/collections/[a-z]+)"', c)
        tt = re.search(r'<h3[^>]*>\s*(?:<a[^>]*>)?\s*(.*?)\s*(?:</a>)?\s*</h3>', c, re.S)
        if not a or not tt: continue
        txt = clean(c)
        openf = re.search(r'Open for submissions', c, re.I)
        dl = re.search(r'(?:Submission status|deadline)[^<]{0,40}(\d{1,2} [A-Za-z]+ \d{4})', txt)
        desc = re.search(r'</h3>\s*(?:<[^>]+>\s*)*([^<]{30,})', c)
        url = a.group(1) if a.group(1).startswith('http') else 'https://www.nature.com' + a.group(1)
        out.append(dict(title=clean(tt.group(1)), url=url, journal=jname, publisher='Nature',
                        status='Open' if openf else 'Upcoming', deadline=parse_date(dl.group(1) if dl else ''),
                        desc=clean(desc.group(1))[:340] if desc else ''))
    def fill(it):
        if not it['deadline']:
            ds = get(it['url'])
            m = re.search(r'Submission deadline\s*(?:</[^>]+>\s*)*([0-3]?\d [A-Za-z]+ \d{4})', re.sub(r'<[^>]+>', ' ', ds))
            it['deadline'] = parse_date(m.group(1) if m else None)
            if re.search(r'Submission status\s*(?:</[^>]+>\s*)*Closed', re.sub(r'<[^>]+>', ' ', ds), re.I): it['status'] = 'Closed'
        return it
    with cf.ThreadPoolExecutor(max_workers=5) as ex:
        out = list(ex.map(fill, out))
    return out

def frontiers_detail(url):
    s = get(url)
    t = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', s))
    m = re.search(r'(?:Manuscript Submission Deadline|Submission Deadline)\s+(\d{1,2} [A-Za-z]+ \d{4})', t)
    return parse_date(m.group(1) if m else None)

def frontiers(journal, jname, with_dates=True):
    out = []
    seen = set()
    for page in (1, 2):
        s = get('https://www.frontiersin.org/journals/%s/research-topics%s' % (journal, '' if page == 1 else '?page=%d' % page))
        cards = re.findall(r'<article class="CardResearchTopic[^"]*">(.*?)</article>', s, re.S)
        for c in cards:
            a = re.search(r'href="(https://www\.frontiersin\.org/research-topics/\d+/[a-z0-9\-]+)"', c)
            tt = re.search(r'CardResearchTopic__title">\s*(.*?)\s*</h2>', c, re.S)
            stt = re.search(r'CardResearchTopic__state">\s*(.*?)\s*</p>', c, re.S)
            if not a or not tt: continue
            if 'closed' in (stt.group(1).lower() if stt else ''): continue
            url = a.group(1)
            if url in seen: continue
            seen.add(url)
            out.append(dict(title=clean(tt.group(1)), url=url, journal=jname, publisher='Frontiers',
                            status='Open', deadline=None, desc=''))
        if len(cards) < 24: break
        time.sleep(0.6)
    if with_dates:
        def fill(it): it['deadline'] = frontiers_detail(it['url']); return it
        with cf.ThreadPoolExecutor(max_workers=6) as ex:
            out = list(ex.map(fill, out))
    return out

# --- Objetivo: revistas de salud / deporte / rehabilitación / oncología / calidad de vida ---
BMC = [
    ('bmcsportsscimedrehabil.biomedcentral.com', 'BMC Sports Science, Medicine and Rehabilitation', '2052-1847'),
    ('bmccancer.biomedcentral.com', 'BMC Cancer', '1471-2407'),
    ('bmcpublichealth.biomedcentral.com', 'BMC Public Health', '1471-2458'),
    ('bmcmedicine.biomedcentral.com', 'BMC Medicine', '1741-7015'),
    ('bmcgeriatr.biomedcentral.com', 'BMC Geriatrics', '1471-2318'),
    ('bmcwomenshealth.biomedcentral.com', "BMC Women's Health", '1472-6874'),
    ('bmcpsychiatry.biomedcentral.com', 'BMC Psychiatry', '1471-244X'),
    ('bmcpsychology.biomedcentral.com', 'BMC Psychology', '2050-7283'),
    ('bmcnurs.biomedcentral.com', 'BMC Nursing', '1472-6955'),
    ('bmcpalliatcare.biomedcentral.com', 'BMC Palliative Care', '1472-684X'),
    ('bmcmusculoskeletdisord.biomedcentral.com', 'BMC Musculoskeletal Disorders', '1471-2474'),
    ('bmcgenomics.biomedcentral.com', 'BMC Genomics', '1471-2164'),
    ('ijbnpa.biomedcentral.com', 'International Journal of Behavioral Nutrition and Physical Activity', '1479-5868'),
    ('hqlo.biomedcentral.com', 'Health and Quality of Life Outcomes', '1477-7525'),
    ('breast-cancer-research.biomedcentral.com', 'Breast Cancer Research', '1465-542X'),
    ('sportsmedicine-open.springeropen.com', 'Sports Medicine - Open', '2198-9761'),
    ('archpublichealth.biomedcentral.com', 'Archives of Public Health', '0778-7367'),
    ('jissn.biomedcentral.com', 'Journal of the International Society of Sports Nutrition', '1550-2783'),
    ('jorthopsurgres.biomedcentral.com', 'Journal of Orthopaedic Surgery and Research', '1749-799X'),
    ('eurapa.biomedcentral.com', 'European Review of Aging and Physical Activity', '1813-7253'),
    ('cancerci.biomedcentral.com', 'Cancer Cell International', '1475-2867'),
    ('jeatdisord.biomedcentral.com', 'Journal of Eating Disorders', '2050-2974'),
    ('bmcprimcare.biomedcentral.com', 'BMC Primary Care', '2731-4553'),
    ('bmcendocrdisord.biomedcentral.com', 'BMC Endocrine Disorders', '1472-6823'),
]
SPRINGER = [
    ('40279', 'Sports Medicine', '0112-1642'),
    ('520', 'Supportive Care in Cancer', '0941-4355'),
    ('11764', 'Journal of Cancer Survivorship', '1932-2259'),
    ('10549', 'Breast Cancer Research and Treatment', '0167-6806'),
    ('12529', 'International Journal of Behavioral Medicine', '1070-5503'),
    ('40520', 'Aging Clinical and Experimental Research', '1594-0667'),
    ('12282', 'Breast Cancer', '1340-6868'),
    ('11136', 'Quality of Life Research', '0962-9343'),
    ('11912', 'Current Oncology Reports', '1523-3790'),
    ('421', 'European Journal of Applied Physiology', '1439-6319'),
    ('40279', 'Sports Medicine', '0112-1642'),
    ('12094', 'Clinical and Translational Oncology', '1699-048X'),
    ('10389', 'Journal of Public Health', '2198-1833'),
]
NATURE = [
    ('srep', 'Scientific Reports', '2045-2322'),
    ('commsmed', 'Communications Medicine', '2730-664X'),
    ('ijo', 'International Journal of Obesity', '0307-0565'),
    ('bjc', 'British Journal of Cancer', '0007-0920'),
]
FRONTIERS = [
    ('sports-and-active-living', 'Frontiers in Sports and Active Living', '2624-9367'),
    ('oncology', 'Frontiers in Oncology', '2234-943X'),
    ('public-health', 'Frontiers in Public Health', '2296-2565'),
    ('physiology', 'Frontiers in Physiology', '1664-042X'),
    ('rehabilitation-sciences', 'Frontiers in Rehabilitation Sciences', '2673-6861'),
    ('psychology', 'Frontiers in Psychology', '1664-1078'),
    ('medicine', 'Frontiers in Medicine', '2296-858X'),
    ('nutrition', 'Frontiers in Nutrition', '2296-861X'),
    ('psychiatry', 'Frontiers in Psychiatry', '1664-0640'),
    ('aging', 'Frontiers in Aging', '2673-6217'),
]

def main():
    # jcr.json es opcional: solo pone el nombre del catálogo. La app enlaza por ISSN.
    out_path = sys.argv[2] if len(sys.argv) > 2 else sys.argv[1]
    cat = {}
    if len(sys.argv) > 2:
        try:
            for r in json.load(open(sys.argv[1], encoding='utf-8')):
                for i in (r['issn'], r['eissn']):
                    if i: cat[i] = r['name']
        except Exception: pass
    items, seen = [], set()
    def add(rows, label):
        n = 0
        for it in rows:
            if not it.get('title') or it['url'] in seen: continue
            seen.add(it['url']); it['issn'] = it.get('issn', ''); it['catName'] = cat.get(it['issn'], '')
            items.append(it); n += 1
        print('%-44s %d' % (label, n), flush=True)
    for dom, name, issn in BMC:
        rows = bmc(dom, name); [r.update(issn=issn) for r in rows]; add(rows, 'BMC ' + name); time.sleep(0.8)
    for jid, name, issn in {(j, n, i) for j, n, i in SPRINGER}:
        rows = springer(jid, name); [r.update(issn=issn) for r in rows]; add(rows, 'Springer ' + name); time.sleep(0.8)
    for path, name, issn in NATURE:
        rows = nature(path, name); [r.update(issn=issn) for r in rows]; add(rows, 'Nature ' + name); time.sleep(0.8)
    for j, name, issn in FRONTIERS:
        rows = frontiers(j, name); [r.update(issn=issn) for r in rows]; add(rows, 'Frontiers ' + name); time.sleep(0.8)
    today = datetime.date.today().isoformat()
    open_items = [i for i in items if (i['status'] or '').lower() != 'closed' and (not i['deadline'] or i['deadline'] >= today)]
    open_items.sort(key=lambda i: i['deadline'] or '9999')
    out = dict(updated=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
               sources=['BioMed Central / SpringerOpen', 'Springer Nature', 'Nature', 'Frontiers'],
               excluded=['Elsevier', 'MDPI', 'Wiley', 'Taylor & Francis', 'SAGE'],
               n=len(open_items), items=open_items)
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False)
    print('TOTAL abiertas', len(open_items), 'de', len(items))

main()
