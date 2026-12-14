"""대전어상 루트 사이트 생성 라이브러리.

값의 출처(지어낸 값 금지, 없으면 빌드 실패):
- 가게 사실: <메뉴 저장소>/seo/store.json
- 질문·답: <메뉴 저장소>/seo/faq.json  ({메뉴명}은 menu.json 가격으로 치환)
- 가격·메뉴명·조합 문구: <메뉴 저장소>/menu.json
- 화면 배치 선택: _data/home.json
- 소식: _data/news/*.json (승인본만)
메뉴 저장소 위치: 환경변수 DAEJEON_MENU_SRC (기본 ~/Downloads/3). 읽기만 한다.
"""
import datetime
import html
import unicodedata
import json
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = pathlib.Path(os.environ.get('DAEJEON_MENU_SRC', '~/Downloads/3')).expanduser()
BASE = 'https://daejeon-uhsang.github.io'
GA_ID = 'G-5HZ7QFKDK9'  # 공개 측정 ID(메뉴판과 같은 스트림)
NAVER_VERIFY = '33ec54a5c5c223de47436a7a98ee5feaed0bd40a'
GOOGLE_VERIFY = '4gPEdGPH3S7AzFkNcOk5FT0_lksKuqqevqmVoS9Vxe0'
OG_IMAGE = BASE + '/menu/art/og.jpg'
DAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']

e = lambda s: html.escape(str(s if s is not None else ''), quote=True)
oneline = lambda s: re.sub(r'\s+', ' ', str(s or '')).strip()


RESERVED_SLUGS = {'index', 'img'}


def norm_date(v, what):
    if not isinstance(v, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', v):
        die(f'{what}: 날짜는 YYYY-MM-DD 문자열')
    try:
        datetime.date.fromisoformat(v)
    except ValueError:
        die(f'{what}: 없는 날짜 {v}')
    return v


def check_decision(v, name):
    if not isinstance(v, str) or not re.fullmatch(r'[A-Za-z0-9._-]{3,40}', v):
        die(f'{name}: decision 은 승인 결정 번호 문자열(영문·숫자·-_. 3~40자)')


def check_slug(v, name):
    if not isinstance(v, str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,80}', v) or v in RESERVED_SLUGS:
        die(f'{name}: slug 는 영문 소문자·숫자·하이픈(예약어 {sorted(RESERVED_SLUGS)} 불가)')


RELATED_RE = r'/(?:menu/(?:guide/[a-z0-9-]+\.html)?|qa/(?:[a-z0-9-]+\.html)?|guide/(?:[a-z0-9-]+\.html)?|news/(?:[0-9a-z-]+\.html)?)'


def check_related(rel, name):
    """소식의 관련 링크(선택): [{"href": "/menu/guide/x.html", "label": "..."}], 사이트 안 주소만, 최대 4개."""
    if not isinstance(rel, list) or len(rel) > 4:
        die(f'{name}: related 는 최대 4개 목록')
    for r in rel:
        if not isinstance(r, dict) or not isinstance(r.get('href'), str) or not re.fullmatch(RELATED_RE, r['href']):
            die(f'{name}: related href 는 사이트 안 주소(/menu/·/menu/guide/*.html·/qa/·/guide/·/news/)만')
        if not isinstance(r.get('label'), str) or not (2 <= len(r['label']) <= 40):
            die(f'{name}: related label 은 2~40자')


def check_photos(d, photos, kind, name, check_files=True):
    if not isinstance(photos, list) or len(photos) > 5:
        die(f'{name}: photos 는 최대 5장')
    for ph in photos:
        if not isinstance(ph, str) or not re.fullmatch(rf'/{kind}/img/[a-z0-9-]+\.webp', ph):
            die(f'{name}: photos 는 /{kind}/img/*.webp')
        if check_files and not (ROOT / ph.lstrip('/')).is_file():
            die(f'{name}: 사진 파일이 없습니다 {ph}')


def die(msg):
    sys.exit('빌드 실패: ' + msg)


def load_json(p):
    try:
        return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))
    except (OSError, ValueError) as ex:
        die(f'{p} 를 읽을 수 없습니다 ({ex})')


class Data:
    def __init__(self, today=None):
        self.today = norm_date(today, '--today') if today else datetime.date.today().isoformat()
        self.store = load_json(SRC / 'seo' / 'store.json')
        self.faq_raw = load_json(SRC / 'seo' / 'faq.json')['items']
        self.menu = load_json(SRC / 'menu.json')
        self.menu_guides = [g for g in load_json(SRC / 'seo' / 'guides.json')['items'] if g.get('approved')]
        self.home = load_json(ROOT / '_data' / 'home.json')
        self.items = {}
        self.prices = {}
        for s in self.menu['sections']:
            for it in s.get('items', []):
                if it['id'] in self.items:
                    die(f'menu.json 에 ID 중복: {it["id"]}')
                self.items[it['id']] = it
                pt = self.price_text(it)
                self.prices[it['name']] = pt
                self.prices['병:' + it['name']] = it.get('priceBottle') or ''
                self.prices['잔:' + it['name']] = it.get('priceGlass') or ''
        for new, old in self.home.get('nameAliases', {}).items():  # 정식 명칭 정정: menu.json 이 아직 옛 이름이면 가격 조회만 옛 이름으로 연결
            for pre in ('', '병:', '잔:'):
                if pre + old in self.prices and pre + new not in self.prices:
                    self.prices[pre + new] = self.prices[pre + old]
        self._apply_fixes()
        self._check_store()
        sm = [int(re.sub(r'\D', '', it['priceBottle'] or it['priceGlass'])) for it in self.items.values() if it['name'].startswith('전통주 샘플러')]
        if not sm:
            die('menu.json 에 전통주 샘플러가 없음')
        self.sampler_min = f'{min(sm):,}'
        self.faq = self._faq()
        self.news = self._news()
        self.guides = self._guides()

    @staticmethod
    def price_text(it):
        return ' / '.join(x for x in [it.get('priceBottle'), it.get('priceGlass')] if x)

    def fill(self, text, src):
        def one(m):
            if not self.prices.get(m.group(1)):
                die(f'{src}: 메뉴 "{m.group(1)}" 가격을 menu.json에서 찾지 못했습니다')
            return self.prices[m.group(1)]
        return re.sub(r'\{([^{}]+)\}', one, text)

    def _apply_fixes(self):
        """원본(store·faq)에 아직 남은 사실 오류를 루트 사이트에서만 먼저 바로잡는다. 원본이 고쳐지면 자연히 아무 일도 하지 않는다."""
        for fx in self.home.get('textFixes', []):
            for obj in [self.store] + self.faq_raw:
                for k, v in list(obj.items()):
                    if isinstance(v, str) and fx['old'] in v:
                        obj[k] = v.replace(fx['old'], fx['new'])

    def _check_store(self):
        s = self.store
        for k in ('name', 'alternateName', 'description', 'telephone', 'telephoneDisplay', 'address', 'geo',
                  'hours', 'sameAs', 'bookingUrl', 'notes', 'localNote', 'servesCuisine', 'priceRange'):
            if not s.get(k):
                die(f'store.json 에 {k} 가 없습니다')
        for k in ('streetAddress', 'addressLocality', 'addressRegion'):
            if not s['address'].get(k):
                die(f'store.json address.{k} 없음')
        self.sns = {}
        for key, host in (('instagram', 'instagram.com'), ('naver', 'place.naver.com'), ('kakao', 'place.map.kakao.com'),
                          ('google', 'maps.google.com')):
            u = [x for x in s['sameAs'] if host in x]
            if not u:
                die(f'store.json sameAs 에 {host} 없음')
            self.sns[key] = u[0]
        for k in ('hours',):
            for h in s[k]:
                if not all(h.get(x) for x in ('days', 'opens', 'closes', 'label')):
                    die('store.json hours 항목 불완전')
        for cid in ('f101', 'f102b', 'f201', 'f201b', 'f402', 'f110'):
            if cid not in self.items:
                die(f'menu.json 에 {cid} 없음')
        # 12/14 d20261214-35 예약 A안: 상품별 네이버 예약(손님용 m.booking 주소만, 파트너센터 주소 금지)
        if s['bookingUrl'] != 'https://m.booking.naver.com/booking/6/bizes/1058283':
            die('store.json bookingUrl 은 손님용 업체 예약 주소(m.booking …/bizes/1058283)만 허용(파트너센터 주소 금지)')
        bi = s.get('bookingItems') or []
        if [x.get('id') for x in bi] != ['6066436', '8239817']:
            die('store.json bookingItems 는 일반(6066436)·뭉티기(8239817) 순서 2개')
        for x in bi:
            if not re.fullmatch(r'https://m\.booking\.naver\.com/booking/6/bizes/1058283/items/' + x['id'], x.get('url', '')):
                die(f'store.json bookingItems 주소 오류 {x.get("url")}')
            if not all(x.get(k) for k in ('naverName', 'label', 'sub')):
                die('store.json bookingItems naverName·label·sub 필요')
        self.book_general, self.book_mungtigi = bi
        if not s.get('bookingGroupNote'):
            die('store.json bookingGroupNote 없음')
        self.addr = f'{s["address"]["addressRegion"]} {s["address"]["addressLocality"]} {s["address"]["streetAddress"]}'
        self.hours_label = ' · '.join(h['label'] for h in s['hours'])
        st = ' '.join(s['hours'][0]['label'].split())
        self.hours_short = f'{s["hours"][0]["label"]} · {s["hours"][1]["label"]}'
        self.call = 'tel:' + s['telephone']
        g = s['geo']
        self.directions = f'https://map.kakao.com/link/to/{s["name"]},{g["latitude"]},{g["longitude"]}'

    def _faq(self):
        h = self.home
        out, slugs = [], set()
        for f in self.faq_raw:
            if f['q'] not in h['qaSlugs']:
                die(f'_data/home.json qaSlugs 에 질문이 없습니다: {f["q"]}')
            slug, cat = h['qaSlugs'][f['q']]
            check_slug(slug, 'qaSlugs')
            if cat not in h['qaCategories']:
                die(f'분류 오류: {cat}')
            if slug in slugs:
                die(f'슬러그 중복: {slug}')
            slugs.add(slug)
            out.append({'q': f['q'], 'a': self.fill(f['a'], 'faq.json'), 'slug': slug, 'cat': cat})
        extra = set(h['qaSlugs']) - {f['q'] for f in self.faq_raw}
        if extra:
            die(f'home.json qaSlugs 에만 있는 질문(faq.json에 없음): {sorted(extra)}')
        for sl in h['homeFaqSlugs']:
            if sl not in slugs:
                die(f'homeFaqSlugs 슬러그 없음: {sl}')
        return out

    def _news(self):
        out = []
        for p in sorted((ROOT / '_data' / 'news').glob('*.json')):
            out.append(validate_news(self, load_json(p), p.name))
        out.sort(key=lambda n: (n['date'], n['slug']), reverse=True)
        return out


    def _guides(self):
        out = []
        for p in sorted((ROOT / '_data' / 'guides').glob('*.json')):
            out.append(validate_guide(self, load_json(p), p.name))
        out.sort(key=lambda g: (g['modified'], g['slug']), reverse=True)
        return out


# ---------------------------------------------------------------- 소식·안내글 검증
def validate_news(d, n, name='소식', check_files=True):
    req = ('slug', 'date', 'category', 'title', 'body', 'photos', 'instagram_url', 'menu_ids', 'decision')
    for k in req:
        if k not in n:
            die(f'{name}: {k} 없음')
    check_slug(n['slug'], name)
    norm_date(n['date'], name + ' date')
    if n.get('modified'):
        norm_date(n['modified'], name + ' modified')
    if n['category'] not in d.home['newsCategories']:
        die(f'{name}: category 는 {d.home["newsCategories"]} 중 하나')
    if not (5 <= len(n['title']) <= 40):
        die(f'{name}: 제목은 5~40자')
    if not oneline(n['body']):
        die(f'{name}: 본문 비어 있음')
    check_decision(n['decision'], name)
    if not isinstance(n['instagram_url'], str) or not n['instagram_url'].startswith('https://www.instagram.com/'):
        die(f'{name}: instagram_url 형식')
    check_photos(d, n['photos'], 'news', name, check_files)
    for mid in n['menu_ids']:
        if mid not in d.items:
            die(f'{name}: menu_ids {mid} 가 menu.json에 없음')
    check_related(n.get('related', []), name)
    n = dict(n)
    n['modified'] = n.get('modified') or n['date']
    n['body_filled'] = d.fill(n['body'], name)
    return n


def validate_guide(d, g, name='안내글', check_files=True):
    """검색어별 안내 글(/guide/<slug>.html). 소식과 달리 날짜 없는 주소, 분류 대신 대상 검색어(keyword)."""
    for k in ('slug', 'date', 'title', 'keyword', 'body', 'photos', 'menu_ids', 'decision'):
        if k not in g:
            die(f'{name}: {k} 없음')
    check_slug(g['slug'], name)
    if g['slug'] in {x['slug'] for x in d.menu_guides}:
        die(f'{name}: slug 가 /menu/guide/ 안내글과 같음(중복 글 방지)')
    norm_date(g['date'], name + ' date')
    if g.get('modified'):
        norm_date(g['modified'], name + ' modified')
    if not (5 <= len(g['title']) <= 60):
        die(f'{name}: 제목은 5~60자')
    if not oneline(g['keyword']) or not oneline(g['body']):
        die(f'{name}: keyword·body 필요')
    check_decision(g['decision'], name)
    if g.get('description') and not (30 <= len(g['description']) <= 160):
        die(f'{name}: description 은 30~160자')
    check_photos(d, g['photos'], 'guide', name, check_files)
    for mid in g['menu_ids']:
        if mid not in d.items:
            die(f'{name}: menu_ids {mid} 가 menu.json에 없음')
    g = dict(g)
    g['modified'] = g.get('modified') or g['date']
    g['body_filled'] = d.fill(g['body'], name)
    return g


def prose(text):
    """빈 줄로 문단 나누기, '## ' 로 시작하면 소제목."""
    out = []
    for p in re.split(r'\n\s*\n', text):
        p = p.strip()
        if not p:
            continue
        out.append(f'<h2>{e(p[3:].strip())}</h2>' if p.startswith('## ') else '<p>' + '<br>'.join(e(x.strip()) for x in p.split('\n')) + '</p>')
    return ''.join(out)


# ---------------------------------------------------------------- 공통 조각
def head(d, title, desc, path, ld=None, extra='', robots='', verify=False):
    url = BASE + path
    ld = list(ld or [])
    mod = next((x['dateModified'] for x in ld if isinstance(x, dict) and x.get('dateModified')), d.today)
    if not any(isinstance(x, dict) and x.get('@type') == 'WebPage' for x in ld):
        ld.append({'@context': 'https://schema.org', '@type': 'WebPage', 'url': url, 'name': title, 'inLanguage': 'ko',
                   'dateModified': mod, 'isPartOf': {'@id': BASE + '/#restaurant'}})
    lds = ''.join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")}</script>\n'
                  for x in (ld or []))
    return f'''<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{'<meta name="naver-site-verification" content="' + NAVER_VERIFY + '">' + chr(10) if verify else ''}{'<meta name="google-site-verification" content="' + GOOGLE_VERIFY + '">' + chr(10) if verify else ''}<title>{e(title)}</title>
<meta name="description" content="{e(oneline(desc))}">
<link rel="canonical" href="{e(url)}">
{'<meta name="robots" content="' + robots + '">' + chr(10) if robots else ''}<meta property="og:type" content="website">
<meta property="og:site_name" content="대전어상">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(oneline(desc))}">
<meta property="og:url" content="{e(url)}">
<meta property="og:updated_time" content="{mod}">
<meta name="last-modified" content="{mod}">
<meta property="og:image" content="{OG_IMAGE}">
<meta name="twitter:card" content="summary_large_image">
<meta name="color-scheme" content="only light">
<link rel="stylesheet" href="/assets/fonts/fonts.css">
<link rel="stylesheet" href="/assets/site.css">
{extra}{lds}<script async src="https://www.googletagmanager.com/gtag/js?id={GA_ID}"></script>
<script src="/assets/site.js" defer></script>
</head>
'''


def topbar(d, here=''):
    def a(href, label, key):
        cur = ' aria-current="page"' if here == key else ''
        return f'<a href="{href}"{cur}>{label}</a>'
    return f'''<header class="topbar">
<a class="logo" href="/">대전어상 <span lang="zh">大殿御床</span></a>
<nav aria-label="주요 메뉴">{a('/guide/', '안내글', 'guide')}{a('/news/', '소식', 'news')}{a('/qa/', 'Q&amp;A', 'qa')}{a('/menu/', '메뉴판', 'menu')}<a class="pc-only cta-top" href="{e(d.store['bookingUrl'])}" data-ev="reserve_click" rel="noopener">예약</a></nav>
</header>
'''


def bottombar(d):
    return f'''<div class="bottombar" role="group" aria-label="예약과 전화">
<a class="b-reserve" href="{e(d.store['bookingUrl'])}" data-ev="reserve_click" rel="noopener">네이버 예약</a>
<a class="b-call" href="{e(d.call)}" data-ev="call_click">전화 {e(d.store['telephoneDisplay'])}</a>
</div>
'''


def footer(d):
    n = d.sns
    return f'''<footer class="foot">
<p class="age"><strong>주류는 19세 미만 판매하지 않습니다.</strong> 지나친 음주는 건강을 해칩니다.</p>
<p class="links"><a href="{e(n['instagram'])}" rel="noopener">인스타그램</a> · <a href="{e(n['naver'])}" rel="noopener">네이버 플레이스</a> · <a href="{e(n['kakao'])}" rel="noopener">카카오맵</a> · <a href="/menu/">메뉴판</a> · <a href="/qa/">자주 묻는 질문</a> · <a href="/privacy.html">개인정보 처리 안내</a></p>
<div class="art-credit">
<b>배경 그림 출처</b><br>
국립고궁박물관·국립중앙박물관 소장 작품 이미지를 두 기관 누리집(e뮤지엄)에서 공공누리 제1유형(출처표시)으로 개방된 저작물로 이용했습니다. 작품별 상세 출처는 메뉴판 맨 아래에 있습니다.
</div>
<p class="small">방문 통계를 위해 Google Analytics를 사용하며, 이때 쿠키와 접속 기록(방문 페이지, 기기, 대략적 지역, IP 주소 등)이 Google(미국 등 해외 서버)에 전달·처리될 수 있습니다. 통계 목적 외에는 쓰지 않으며 이름·연락처는 받지 않습니다. 메뉴판(/menu/)에서는 화면 흐름 분석(Microsoft Clarity)과 광고 성과 측정(Meta 픽셀)도 사용합니다. 쿠키는 브라우저 설정에서 차단·삭제할 수 있고, Google 제공 차단 도구(<a href="https://tools.google.com/dlpage/gaoptout" rel="noopener">tools.google.com/dlpage/gaoptout</a>)로 거부할 수 있습니다. 문의: <a href="{e(d.call)}">{e(d.store['telephoneDisplay'])}</a>. <a href="/privacy.html">개인정보 처리 안내</a></p>
</footer>
'''


def page(d, title, desc, path, body, here='', ld=None, extra='', robots='', verify=False):
    return (head(d, title, desc, path, ld, extra, robots, verify) +
            '<body>\n<a class="skip" href="#main">본문 바로가기</a>\n' + topbar(d, here) +
            f'<main id="main">\n{body}</main>\n' + footer(d) + bottombar(d) + '</body>\n</html>\n')


# ---------------------------------------------------------------- JSON-LD
def restaurant_ld(d):
    s = d.store
    return {
        '@context': 'https://schema.org', '@type': ['Restaurant', 'BarOrPub'],
        '@id': BASE + '/#restaurant',
        'name': s['name'], 'alternateName': s['alternateName'], 'url': BASE + '/', 'dateModified': d.today,
        'description': s['description'], 'telephone': s['telephone'],
        'address': {'@type': 'PostalAddress', **s['address']},
        'geo': {'@type': 'GeoCoordinates', **s['geo']},
        'openingHoursSpecification': [{'@type': 'OpeningHoursSpecification', 'dayOfWeek': h['days'],
                                       'opens': h['opens'], 'closes': h['closes']} for h in s['hours']],
        'servesCuisine': s['servesCuisine'], 'priceRange': s['priceRange'],
        'acceptsReservations': s['acceptsReservations'],
        'hasMenu': BASE + '/menu/', 'hasMap': d.sns['google'], 'sameAs': s['sameAs'],
        'potentialAction': [{'@type': 'ReserveAction', 'name': b['naverName'],
                             'target': {'@type': 'EntryPoint', 'urlTemplate': b['url'], 'inLanguage': 'ko',
                                        'actionPlatform': ['http://schema.org/DesktopWebPlatform',
                                                           'http://schema.org/MobileWebPlatform']},
                             'result': {'@type': 'FoodEstablishmentReservation', 'name': b['naverName']}}
                            for b in (d.book_general, d.book_mungtigi)],
    }


def faq_ld(d, items):
    return {'@context': 'https://schema.org', '@type': 'FAQPage', 'dateModified': d.today,
            'mainEntity': [{'@type': 'Question', 'name': f['q'],
                            'acceptedAnswer': {'@type': 'Answer', 'text': f['a']}} for f in items]}


def news_ld(d, n):
    url = f'{BASE}/news/{n["date"]}-{n["slug"]}.html'
    pub = {'@type': 'Restaurant', 'name': d.store['name'], 'url': BASE + '/'}
    ld = {'@context': 'https://schema.org', '@type': 'NewsArticle', 'headline': n['title'],
          'datePublished': n['date'], 'dateModified': n['modified'], 'inLanguage': 'ko',
          'author': pub, 'publisher': pub, 'mainEntityOfPage': {'@type': 'WebPage', '@id': url},
          'articleSection': n['category'], 'description': oneline(n['body_filled'])[:150]}
    if n['photos']:
        ld['image'] = [BASE + p for p in n['photos']]
    return ld


# ---------------------------------------------------------------- 페이지
def fmt_date(s):
    return s.replace('-', '.')


def faq_details(f, link=True):
    more = f'<p><a class="more" href="/qa/{f["slug"]}.html" aria-label="같은 질문 단독 페이지: {e(f["q"])}">같은 질문 단독 페이지 →</a></p>' if link else ''
    return (f'<details class="qa" id="{f["slug"]}"><summary>{e(f["q"])}</summary>'
            f'<div class="ans"><p>{e(f["a"])}</p>{more}</div></details>\n')


def hours_json(d):
    out = []
    for h in d.store['hours']:
        out.append({'days': [DAYS.index(x) for x in h['days']], 'opens': h['opens'], 'closes': h['closes']})
    return json.dumps(out, separators=(',', ':'))


def intro(d):
    """본문 첫 문단. 검색어(신대방역 술집·2차·송년회·맛집)는 안내 문맥으로만 쓰고 자랑하지 않는다."""
    s = d.store
    a = s['address']
    if '걸어서 9분' not in s['localNote'] or not any('최대 20명' in x for x in s['notes']):
        die('store.json 과 대문 첫 문단(도보 9분·최대 20명)이 어긋남')
    return (f'신대방역 술집·2차·송년회 장소를 찾는 분께 안내합니다. 대전어상은 신대방역 2번 출구에서 걸어서 9분, '
            f'{a["addressLocality"]} {a["streetAddress"]}에 있는 전통주 한식주점입니다. '
            f'{d.hours_short}으로 새벽까지 열고, 단체는 최대 20명까지 앉으실 수 있습니다.')


def home_desc(d):
    s = d.store
    return (f'신대방역 술집·2차·송년회 장소로 찾는 전통주 한식주점 대전어상. 신대방역 2번 출구 도보 9분, {d.hours_short}, '
            f'백순대 내장볶음·한우 뭉티기·전통주 잔술, 네이버 예약.')


def pair_lines(d, c):
    lines = list(c['lines'])
    if c['kind'] == 'combo':
        sec = [x for x in d.menu['sections'] if x.get('combo') and set(c['ids']) <= {i['id'] for i in x['items']}]
        if not sec:
            die('menu.json 에서 조합 문구(combo)를 찾지 못함')
        if sec[0]['combo'].get('cond'):
            lines.append(sec[0]['combo']['cond'] + '.')
    else:
        lines.append(f'전통주는 메뉴판에서 고르세요(샘플러 3종 {d.sampler_min}원부터).')
    return lines


def build_home(d):
    s, h = d.store, d.home
    cards = ''
    for c in h['pairCards']:
        for i in c['ids']:
            if not d.price_text(d.items[i]):
                die(f'menu.json {i} 가격이 비어 있음')
        nm = lambda i: d.items[i]['name'].lstrip('↳ ').strip()
        title = ' + '.join(nm(i) for i in c['ids']) if c['kind'] == 'combo' else ' · '.join(nm(i) for i in c['ids'])
        prices = ' · '.join(f'{e(d.items[i]["name"])} {e(d.price_text(d.items[i]))}원' for i in c['ids'])
        lines = pair_lines(d, c)
        ps = ''.join(f'<p>{e(oneline(x))}</p>' for x in lines)
        cards += f'<article class="card"><h3>{e(title)}</h3>{ps}<p class="price">{prices}</p></article>\n'
    faq_by = {f['slug']: f for f in d.faq}
    home_faq = ''.join(faq_details(faq_by[sl]) for sl in h['homeFaqSlugs'])
    guides = ''.join(f'<li><a href="/guide/{e(g["slug"])}.html">{e(g["title"])}</a></li>' for g in d.guides[:3])
    guides += ''.join(f'<li><a href="/menu/guide/{e(g["slug"])}.html">{e(g["title"])}</a></li>' for g in d.menu_guides)
    news_html = ''
    if d.news:
        li = ''.join(f'<li data-date="{n["date"]}"><a href="/news/{n["date"]}-{n["slug"]}.html"><span class="d">{fmt_date(n["date"])}</span> {e(n["title"])}</a></li>'
                     for n in d.news[:3])
        news_html = f'<section class="sec" id="recent-news" aria-labelledby="h-news"><h2 id="h-news">최근 소식</h2><ul class="newslist">{li}</ul><p><a class="more" href="/news/">소식 전체 보기 →</a></p></section>\n'
    notes = ''.join(f'<li>{e(x)}</li>' for x in s['notes'])
    body = f'''<section class="hero" aria-label="대전어상 소개">
<div class="wrap"><h1>대전어상 <span class="h1sub">신대방역 술집 · 전통주 한식주점</span></h1></div>
</section>
<div class="wrap home-grid">
<section class="info" aria-labelledby="h-hours">
<h2 id="h-hours" class="vh">영업시간과 예약</h2>
<div class="status"><p class="badge" id="badge"></p>
<p class="hours">영업시간 {e(d.hours_short)}</p>
<p class="closed">{e(h['closedNote'])}</p></div>
<div class="book-row" role="group" aria-label="네이버 예약 바로가기"><a class="btn primary" href="{e(d.book_general['url'])}" data-ev="reserve_click" data-book="general" rel="noopener">네이버 {e(d.book_general['label'])}</a><a class="btn book-m" href="{e(d.book_mungtigi['url'])}" data-ev="reserve_click" data-book="mungtigi" rel="noopener">{e(d.book_mungtigi['label'])}<span>{e(h['mungtigiButtonSub'])}</span></a></div>
<div class="btn-row"><a class="btn" href="{e(d.call)}" data-ev="call_click">전화 걸기</a><a class="btn" href="{e(d.directions)}" data-ev="map_click" rel="noopener">길찾기</a></div>
<p class="notice">{e(h['mungtigiNotice'])}</p>
<p class="group-note">{e(s['bookingGroupNote'])}</p>
<p class="intro">{e(intro(d))}</p>
</section>
<section class="combo" aria-labelledby="h-combo">
<h2 id="h-combo">이런 조합으로 많이 드세요</h2>
{cards}<p><a class="more" href="/menu/">메뉴판에서 가격 보기 →</a></p>
</section>
</div>
<div class="wrap">
<section class="sec" aria-labelledby="h-guide"><h2 id="h-guide">가게 안내</h2>
<p>{e(s['localNote'])}</p>
<ul class="plain"><li>주소 {e(d.addr)}</li><li>전화 <a href="{e(d.call)}">{e(s['telephoneDisplay'])}</a></li>{notes}</ul>
<p><a class="more" href="{e(d.sns['naver'])}" rel="noopener">네이버 플레이스</a> · <a class="more" href="{e(d.sns['kakao'])}" rel="noopener">카카오맵</a></p></section>
{news_html}<section class="sec" aria-labelledby="h-qa"><h2 id="h-qa">자주 묻는 질문</h2>
{home_faq}<p><a class="more" href="/qa/">질문 전체 보기 →</a></p></section>
<section class="sec" aria-labelledby="h-g2"><h2 id="h-g2">안내글</h2><ul class="plain links">{guides}</ul></section>
</div>
<script type="application/json" id="hours-data">{hours_json(d)}</script>
'''
    return page(d, f'{s["name"]} · 신대방역 술집 · 전통주 한식주점 (2번 출구 도보 9분)', home_desc(d), '/', body, here='home',
                ld=[restaurant_ld(d)], verify=True)


def build_qa_index(d):
    groups = ''
    chips = ''
    for cat in d.home['qaCategories']:
        fs = [f for f in d.faq if f['cat'] == cat]
        if not fs:
            continue
        cid = 'cat-' + str(d.home['qaCategories'].index(cat))
        chips += f'<a class="chip" href="#{cid}">{e(cat)}</a>'
        groups += f'<section class="qgroup" id="{cid}"><h2>{e(cat)}</h2>\n' + ''.join(faq_details(f) for f in fs) + '</section>\n'
    body = f'''<div class="wrap narrow">
<p class="crumb"><a href="/">← 대전어상</a></p>
<h1>자주 묻는 질문</h1>
<p class="lead">영업시간·예약·메뉴에 대해 자주 받는 질문 {len(d.faq)}가지입니다. 가격은 메뉴판과 같은 값으로 표시합니다.</p>
<nav class="chips" aria-label="분류">{chips}</nav>
{groups}<p class="help">답을 못 찾으셨다면 카카오톡 채널 '대전어상'으로 문의하시거나 전화해 주세요.</p>
<a class="btn" href="{e(d.call)}" data-ev="call_click">전화 걸기 {e(d.store['telephoneDisplay'])}</a>
</div>
'''
    return page(d, '자주 묻는 질문 · 대전어상', f'대전어상 영업시간, 예약, 주차, 단체, 뭉티기, 전통주 등 자주 묻는 질문 {len(d.faq)}가지와 답.',
                '/qa/', body, here='qa', ld=[faq_ld(d, d.faq)])


def build_qa_one(d, f, i):
    prev_ = d.faq[i - 1] if i > 0 else None
    next_ = d.faq[i + 1] if i + 1 < len(d.faq) else None
    pn = ''
    if prev_:
        pn += f'<a href="/qa/{prev_["slug"]}.html">← {e(prev_["q"])}</a>'
    if next_:
        pn += f'<a href="/qa/{next_["slug"]}.html">{e(next_["q"])} →</a>'
    news_link = '<a href="/news/">소식 보기</a>' if d.news else ''
    m = f['slug'] in d.home['mungtigiQaSlugs']
    bk, bk_key = (d.book_mungtigi, 'mungtigi') if m else (d.book_general, 'general')
    bk_label = f"{bk['label']}하기" if m else '네이버 예약하기'
    body = f'''<div class="wrap narrow">
<p class="crumb"><a href="/qa/">← 자주 묻는 질문</a></p>
<h1>{e(f['q'])}</h1>
<p class="answer">{e(f['a'])}</p>
<div class="btn-row"><a class="btn primary" href="{e(bk['url'])}" data-ev="reserve_click" data-book="{bk_key}" rel="noopener">{e(bk_label)}</a><a class="btn" href="{e(d.call)}" data-ev="call_click">전화 걸기</a></div>
<p class="rel"><a href="/menu/">메뉴판에서 가격 보기</a>{news_link}<a href="/qa/">질문 전체 보기</a></p>
<nav class="prevnext" aria-label="이전 다음 질문">{pn}</nav>
</div>
'''
    return page(d, f'{f["q"]} · 대전어상', oneline(f['a'])[:150], f'/qa/{f["slug"]}.html', body, here='qa', ld=[faq_ld(d, [f])])


def guide_ld(d, g):
    url = f'{BASE}/guide/{g["slug"]}.html'
    pub = {'@type': 'Restaurant', 'name': d.store['name'], 'url': BASE + '/'}
    ld = {'@context': 'https://schema.org', '@type': 'Article', 'headline': g['title'], 'inLanguage': 'ko',
          'datePublished': g['date'], 'dateModified': g['modified'], 'author': pub, 'publisher': pub,
          'about': g['keyword'], 'mainEntityOfPage': {'@type': 'WebPage', '@id': url}}
    if g['photos']:
        ld['image'] = [BASE + p for p in g['photos']]
    return ld


def build_guide_index(d):
    own = ''.join(f'<li><a href="/guide/{e(g["slug"])}.html"><strong>{e(g["title"])}</strong><br><span class="meta">{fmt_date(g["modified"])} · {e(g["keyword"])}</span></a></li>' for g in d.guides)
    menu = ''.join(f'<li><a href="/menu/guide/{e(g["slug"])}.html"><strong>{e(g["title"])}</strong></a></li>' for g in d.menu_guides)
    sec1 = f'<section class="sec"><h2>새 안내글</h2><ul class="plain links guidelist">{own}</ul></section>' if own else ''
    body = f'''<div class="wrap narrow">
<p class="crumb"><a href="/">← 대전어상</a></p>
<h1>안내글</h1>
<p class="lead">신대방역 술집·2차·송년회·전통주처럼 자주 찾으시는 질문에 답하는 글입니다.</p>
{sec1}<section class="sec"><h2>메뉴판 안내글</h2><ul class="plain links guidelist">{menu}</ul></section>
</div>
'''
    return page(d, '안내글 · 신대방역 술집·2차·송년회·전통주 · 대전어상', '신대방역 술집, 2차, 송년회, 전통주 입문처럼 자주 찾는 질문에 답하는 대전어상 안내글 모음.',
                '/guide/', body, here='guide')


def build_guide_one(d, i):
    g = d.guides[i]
    path = f'/guide/{g["slug"]}.html'
    imgs = ''.join(f'<img src="{e(p)}" alt="{e(g["title"])}" loading="lazy">' for p in g['photos'])
    menus = ''
    if g['menu_ids']:
        names = ', '.join(e(d.items[m]['name']) for m in g['menu_ids'])
        menus = f'<aside class="menubox">이 글에 나온 메뉴: {names} · 가격은 <a href="/menu/">메뉴판</a>에서 확인하세요.</aside>'
    desc = g.get('description') or oneline(re.sub(r'^## .*$', '', g['body_filled'], flags=re.M))[:150]
    body = f'''<article class="wrap narrow news">
<p class="crumb"><a href="/guide/">← 안내글</a></p>
<p class="meta"><span class="chip static">{e(g['keyword'])}</span></p>
<h1>{e(g['title'])}</h1>
<p class="meta">{fmt_date(g['modified'])} 갱신 · 대전어상 · 신대방역 2번 출구 도보 9분</p>
<div class="photos">{imgs}</div>
<div class="prose">{prose(g['body_filled'])}</div>
{menus}<p class="age">주류는 19세 미만 판매하지 않습니다.</p>
<div class="btn-row"><a class="btn primary" href="{e(d.store['bookingUrl'])}" data-ev="reserve_click" rel="noopener">네이버 예약하기</a><a class="btn" href="{e(d.call)}" data-ev="call_click">전화 걸기</a></div>
<p class="rel"><a href="/qa/">자주 묻는 질문</a><a href="/guide/">다른 안내글</a></p>
</article>
'''
    return page(d, f'{g["title"]} · 대전어상', desc, path, body, here='guide', ld=[guide_ld(d, g)])


def build_news_index(d):
    n = d.news
    if n:
        cats = [c for c in d.home['newsCategories'] if any(x['category'] == c for x in n)]
        chips = '<button type="button" class="chip on" aria-pressed="true" data-cat="">전체</button>' + ''.join(
            f'<button type="button" class="chip" aria-pressed="false" data-cat="{e(c)}">{e(c)}</button>' for c in cats)
        cards = ''.join(
            f'<article class="ncard" data-cat="{e(x["category"])}"><a href="/news/{x["date"]}-{x["slug"]}.html">'
            + (f'<img src="{e(x["photos"][0])}" alt="" loading="lazy">' if x['photos'] else '')
            + f'<p class="meta">{fmt_date(x["date"])} · {e(x["category"])}</p><h2>{e(x["title"])}</h2></a></article>\n' for x in n)
        inner = f'<nav class="chips" aria-label="분류">{chips}</nav>\n<div class="ngrid">{cards}</div>'
        robots = ''
    else:
        inner = (f'<p class="empty">아직 올라온 소식이 없습니다. <a href="{e(d.sns["instagram"])}" rel="noopener">인스타그램</a>에서 먼저 만나보세요.</p>')
        robots = 'noindex'
    body = f'<div class="wrap">\n<p class="crumb"><a href="/">← 대전어상</a></p>\n<h1>소식</h1>\n{inner}\n</div>\n'
    return page(d, '소식 · 대전어상', '대전어상의 주류 입고·신메뉴·뭉티기 입고·시즌 안내 소식.', '/news/', body, here='news', robots=robots)


def build_news_one(d, i):
    n = d.news[i]
    path = f'/news/{n["date"]}-{n["slug"]}.html'
    paras = prose(n['body_filled'])
    imgs = ''.join(f'<img src="{e(p)}" alt="{e(n["title"])}" loading="lazy">' for p in n['photos'])
    menus = ''
    if n['menu_ids']:
        names = ', '.join(e(d.items[m]['name'].lstrip('↳ ').strip()) for m in n['menu_ids'])
        menus = f'<aside class="menubox">이 소식의 메뉴: {names} · 가격은 <a href="/menu/">메뉴판</a>에서 확인하세요.</aside>'
    drink = n['category'] == '주류 입고' or any(w in n['body_filled'] for w in ('전통주', '막걸리', '약주', '청주', '소주', '하이볼', '와인', '맥주'))
    age = '<p class="age">주류는 19세 미만 판매하지 않습니다.</p>' if drink and '19세 미만' not in n['body_filled'] else ''
    older = d.news[i + 1] if i + 1 < len(d.news) else None
    newer = d.news[i - 1] if i > 0 else None
    pn = ''
    if older:
        pn += f'<a href="/news/{older["date"]}-{older["slug"]}.html">← {e(older["title"])}</a>'
    if newer:
        pn += f'<a href="/news/{newer["date"]}-{newer["slug"]}.html">{e(newer["title"])} →</a>'
    body = f'''<article class="wrap narrow news">
<p class="crumb"><a href="/news/">← 소식 목록</a></p>
<p class="meta"><span class="chip static">{e(n['category'])}</span></p>
<h1>{e(n['title'])}</h1>
<p class="meta">{fmt_date(n['date'])} 게시 · 대전어상</p>
<div class="photos">{imgs}</div>
<div class="prose">{paras}</div>
{menus}{age}
<div class="btn-row"><a class="btn primary" href="{e(d.store['bookingUrl'])}" data-ev="reserve_click" rel="noopener">네이버 예약하기</a><a class="btn" href="{e(n['instagram_url'])}" rel="noopener">인스타그램 원본</a></div>
<p class="rel">{''.join(f'<a href="{e(r["href"])}">{e(r["label"])}</a>' for r in n.get('related', []))}<a href="/qa/">자주 묻는 질문</a></p>
<nav class="prevnext" aria-label="이전 다음 소식">{pn}</nav>
</article>
'''
    return page(d, f'{n["title"]} · 대전어상 소식', oneline(n['body_filled'])[:150], path, body, here='news', ld=[news_ld(d, n)])


def build_privacy(d):
    tel = f'<a href="{e(d.call)}">{e(d.store["telephoneDisplay"])}</a>'
    body = f'''<section class="narrow priv" style="padding-top:16px;padding-bottom:24px">
<h1>개인정보 처리 안내</h1>
<p>대전어상 홈페이지·메뉴판(daejeon-uhsang.github.io)은 이름·연락처를 직접 받지 않습니다. 예약은 네이버 예약, 문의는 전화로 진행합니다. 아래는 방문 분석·광고 성과 측정 도구를 쓰면서 자동으로 생기는 정보에 대한 안내입니다. 대문(이 사이트)에서는 Google Analytics만 쓰고, 메뉴판(/menu/)에서는 Google Analytics·Microsoft Clarity·Meta 픽셀을 씁니다.</p>
<h2>1. 처리하는 항목</h2>
<p>쿠키와 접속 기록(방문한 페이지, 기기·브라우저 종류, 대략적인 지역, IP 주소, 유입 경로), 화면에서 누른 위치·스크롤·이동 흐름. 메뉴판 주문 화면에서 손님이 직접 쓴 요청사항 글자는 화면 녹화에서 가려지도록 설정합니다.</p>
<h2>2. 이용 목적</h2>
<ul>
<li>Google Analytics: 방문 통계 파악</li>
<li>Microsoft Clarity(메뉴판): 어디를 누르고 어디서 나가는지 화면 흐름(녹화·히트맵)을 분석해 메뉴판 개선</li>
<li>Meta 픽셀(메뉴판): 광고 성과 측정(예약·전화 버튼을 누른 횟수 등)</li>
</ul>
<p>이 도구들이 이름·연락처를 요구하지는 않으며, 위 목적 외에는 쓰지 않습니다.</p>
<h2>3. 국외 이전</h2>
<ul>
<li>Google LLC(미국) 등 · 항목: 쿠키·접속 기록 · 목적: 방문 통계</li>
<li>Microsoft Corporation(미국) · 항목: 쿠키·접속 기록·화면 사용 흐름 · 목적: 이용 흐름 분석(메뉴판)</li>
<li>Meta Platforms, Inc.(미국) · 항목: 쿠키·접속 기록·버튼 클릭 이벤트 · 목적: 광고 성과 측정(메뉴판)</li>
</ul>
<p>이전 시점·방법: 홈페이지 접속 시 인터넷을 통해 자동 전송됩니다. 각 사의 구체적인 이전 시각·서버 위치는 확인하지 못했습니다.</p>
<h2>4. 거부 방법</h2>
<ul>
<li>공통: 브라우저 설정에서 쿠키 차단·삭제, 추적 방지 기능 사용</li>
<li>Google: 차단 도구(<a href="https://tools.google.com/dlpage/gaoptout" rel="noopener">tools.google.com/dlpage/gaoptout</a>) 설치. 광고 신호와 광고 개인화 기능은 사용하지 않도록 설정되어 있습니다.</li>
<li>Microsoft Clarity: Digital Advertising Alliance 옵트아웃(<a href="https://optout.aboutads.info" rel="noopener">optout.aboutads.info</a>)에서 Microsoft를 선택하거나 Protect My Choices 확장 프로그램 사용(Microsoft Clarity FAQ 안내 기준)</li>
<li>Meta: Facebook·Instagram 계정이 있으면 '광고 설정'에서 광고 활동 정보 관련 설정을 조정할 수 있습니다. 계정이 없는 방문자는 브라우저의 쿠키 차단이 기본 수단입니다.</li>
</ul>
<h2>5. 보관 기간</h2>
<ul>
<li>Google Analytics: 사용자·이벤트 단위 상세 데이터는 최대 14개월 보관 후 삭제되도록 설정합니다(집계된 통계 보고서는 별도).</li>
<li>Microsoft Clarity: 녹화 데이터는 기록 시점부터 30일 보관되며, 즐겨찾기 등으로 표시한 녹화는 더 오래(최대 9개월) 남을 수 있습니다(Clarity FAQ 기준, 조회 2026-12-14).</li>
<li>Meta: Meta 정책에 따르며 대전어상이 별도 기간을 정할 수 없습니다(구체 기간은 확인하지 못했습니다).</li>
</ul>
<h2>6. 글꼴</h2>
<p>이 홈페이지의 글꼴은 직접 보관해 제공하며, 글꼴을 불러오기 위해 Google에 접속하지 않습니다.</p>
<h2>7. 문의처</h2>
<p>대전어상 {tel}</p>
<p class="small">기준일: {d.today}</p>
</section>
'''
    return page(d, '개인정보 처리 안내 · 대전어상', '대전어상 홈페이지의 방문 통계(Google Analytics) 수집 항목·목적·국외 이전·보관 기간·거부 방법·문의처 안내입니다.', '/privacy.html', body)


# ---------------------------------------------------------------- sitemap·llms·robots
def sitemaps(d):
    urls = [('/', d.today), ('/qa/', d.today)] + [(f'/qa/{f["slug"]}.html', d.today) for f in d.faq]
    urls.append(('/guide/', max([g['modified'] for g in d.guides] or [d.today])))
    urls += [(f'/guide/{g["slug"]}.html', g['modified']) for g in d.guides]
    if d.news:
        urls.append(('/news/', max(n['modified'] for n in d.news)))
        urls += [(f'/news/{n["date"]}-{n["slug"]}.html', n['modified']) for n in d.news]
    root = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
            ''.join(f'<url><loc>{BASE}{u}</loc><lastmod>{m}</lastmod></url>\n' for u, m in urls) + '</urlset>\n')
    index = ('<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
             f'<sitemap><loc>{BASE}/sitemap-root.xml</loc><lastmod>{d.today}</lastmod></sitemap>\n'
             f'<sitemap><loc>{BASE}/menu/sitemap.xml</loc><lastmod>{d.today}</lastmod></sitemap>\n</sitemapindex>\n')
    return index, root


def llms(d):
    s = d.store
    L = [f'# {s["name"]} ({s["alternateName"]})', '', f'> {s["description"]}', '',
         f'- 주소: {d.addr}', f'- 전화: {s["telephoneDisplay"]}', f'- 영업시간: {", ".join(h["label"] for h in s["hours"])} ({d.home["closedNote"]})']
    L += [f'- {x}' for x in s['notes']]
    L += ['- 예약: 네이버 예약 ' + s['bookingUrl']] + [f'  - {b["naverName"]}({b["sub"]}): {b["url"]}' for b in (d.book_general, d.book_mungtigi)] + [f'  - {s["bookingGroupNote"]}']
    L += [f'- 홈페이지: {BASE}/', f'- 메뉴판: {BASE}/menu/ (전체 메뉴·가격: {BASE}/menu/llms.txt, 한 파일 전문: {BASE}/llms-full.txt)', '']
    L += ['## 링크'] + [f'- {u}' for u in s['sameAs']] + ['']
    if d.news:
        L += ['## 최근 소식'] + [f'- [{n["date"]} {n["title"]}]({BASE}/news/{n["date"]}-{n["slug"]}.html)' for n in d.news[:10]] + ['']
    L += ['## 자주 묻는 질문', f'전체: {BASE}/qa/']
    L += [f'- [{f["q"]}]({BASE}/qa/{f["slug"]}.html): {f["a"]}' for f in d.faq]
    L += ['', '## 안내글', f'전체: {BASE}/guide/']
    L += [f'- [{g["title"]}]({BASE}/guide/{g["slug"]}.html) ({g["keyword"]})' for g in d.guides]
    L += [f'- [{g["title"]}]({BASE}/menu/guide/{g["slug"]}.html)' for g in d.menu_guides]
    L += ['', '주류는 19세 미만 판매하지 않습니다.']
    return '\n'.join(L) + '\n'


AI_BOTS = ['GPTBot', 'OAI-SearchBot', 'ChatGPT-User', 'ClaudeBot', 'Claude-SearchBot', 'Claude-User',
           'Google-Extended', 'Googlebot', 'Bingbot', 'PerplexityBot', 'Applebot-Extended']  # 각 사 공식 문서에서 이름 확인(2026-12-14)
ROBOTS = ''.join(f'User-agent: {b}\nAllow: /\n\n' for b in AI_BOTS) + \
    f'User-agent: *\nAllow: /\n\nSitemap: {BASE}/sitemap.xml\nSitemap: {BASE}/menu/sitemap.xml\n'


def menu_price(sec_id, it):
    b, g = it.get('priceBottle') or '', it.get('priceGlass') or ''
    if sec_id.startswith('f'):
        v = ' / '.join(x for x in (b, g) if x)
        return v + '원' if v else ''
    parts = ([f'병 {b}원'] if b else []) + ([f'잔 {g}원'] if g else [])
    return ' / '.join(parts)


def llms_full(d):
    s, h = d.store, d.home
    L = [f'# {s["name"]} ({s["alternateName"]}) 전체 안내', '',
         f'> {s["description"]}', '', f'기준일: {d.today} (가격·메뉴는 메뉴판 원본 menu.json 기준, 입고 사정에 따라 바뀔 수 있음)', '',
         '## 가게 정보', f'- 주소: {d.addr}', f'- 전화: {s["telephoneDisplay"]}',
         f'- 영업시간: {", ".join(x["label"] for x in s["hours"])} ({h["closedNote"]})']
    L += [f'- {x}' for x in s['notes']]
    L += [f'- 위치: {s["localNote"]}', f'- 예약: 네이버 예약 {s["bookingUrl"]}']
    L += [f'  - {b["naverName"]}({b["sub"]}): {b["url"]}' for b in (d.book_general, d.book_mungtigi)] + [f'  - {s["bookingGroupNote"]}']
    L += [f'- 홈페이지: {BASE}/', f'- 메뉴판: {BASE}/menu/',
          f'- 요약판: {BASE}/llms.txt', '']
    L += ['## 링크'] + [f'- {u}' for u in s['sameAs']] + ['']
    L += ['## 전체 메뉴와 가격', f'기준일 {d.today}, 가격 단위 원. 단종·판매 중지 메뉴는 넣지 않았습니다.']
    for sec in d.menu['sections']:
        L += ['', f'### {sec["title"]}']
        if sec.get('note'):
            L.append(oneline(sec['note']))
        for it in sec['items']:
            nm = it['name'].lstrip('↳ ').strip()
            row = f'- {nm}'
            pr = menu_price(sec['id'], it)
            if pr:
                row += f' — {pr}'
            if it.get('spec'):
                row += f' ({oneline(it["spec"])})'
            if it.get('desc'):
                row += f': {oneline(it["desc"])}'
            L.append(row)
    L += ['', '## 추천 조합', f'{h["pairCards"][0]["_기준"] if False else ""}'.strip()]
    L.pop()
    for c in h['pairCards']:
        nm = lambda i: d.items[i]['name'].lstrip('↳ ').strip()
        L.append(f'### {" + ".join(nm(i) for i in c["ids"]) if c["kind"] == "combo" else " · ".join(nm(i) for i in c["ids"])}')
        L += [f'- {oneline(x)}' for x in pair_lines(d, c)]
        L.append('- 가격: ' + ' · '.join(f'{nm(i)} {d.price_text(d.items[i])}원' for i in c['ids']))
    L += ['', '## 자주 묻는 질문 전문 (' + str(len(d.faq)) + '문항)', f'각 질문 페이지: {BASE}/qa/']
    for f in d.faq:
        L += ['', f'### {f["q"]}', f['a'], f'출처: {BASE}/qa/{f["slug"]}.html']
    L += ['', '## 안내글', f'전체: {BASE}/guide/']
    L += [f'- [{g["title"]}]({BASE}/guide/{g["slug"]}.html) ({g["keyword"]})' for g in d.guides]
    L += [f'- [{g["title"]}]({BASE}/menu/guide/{g["slug"]}.html)' for g in d.menu_guides]
    if d.news:
        L += ['', '## 최근 소식 전문', f'전체: {BASE}/news/']
        for n in d.news[:5]:
            L += ['', f'### {n["date"]} {n["title"]}', f'분류: {n["category"]}', oneline(n['body_filled']),
                  f'출처: {BASE}/news/{n["date"]}-{n["slug"]}.html']
    L += ['', f'최종 수정일: {d.today}', '주류는 19세 미만 판매하지 않습니다.']
    return '\n'.join(L) + '\n'


# ---------------------------------------------------------------- 금지어
def forbidden_hits(d, files):
    hits = []
    for name, text in files.items():
        if name.endswith('.css') or name.endswith('.js'):
            continue
        text = unicodedata.normalize('NFC', text)
        for ph in d.home['allowedPhrases']:
            text = text.replace(ph, '')
        flat = re.sub(r'[\s\u200b-\u200f\u2060\ufeff]+', '', html.unescape(text))
        for w in d.home['forbidden']:
            if w in text or re.sub(r'\s+', '', w) in flat:
                hits.append((name, w))
    return hits


def render_all(d):
    files = {'index.html': build_home(d), 'qa/index.html': build_qa_index(d), 'news/index.html': build_news_index(d)}
    for i, f in enumerate(d.faq):
        files[f'qa/{f["slug"]}.html'] = build_qa_one(d, f, i)
    files['privacy.html'] = build_privacy(d)
    files['guide/index.html'] = build_guide_index(d)
    for i, g in enumerate(d.guides):
        files[f'guide/{g["slug"]}.html'] = build_guide_one(d, i)
    for i, n in enumerate(d.news):
        files[f'news/{n["date"]}-{n["slug"]}.html'] = build_news_one(d, i)
    idx, root = sitemaps(d)
    files['sitemap.xml'] = idx
    files['sitemap-root.xml'] = root
    files['llms.txt'] = llms(d)
    files['llms-full.txt'] = llms_full(d)
    files['robots.txt'] = ROBOTS
    hits = forbidden_hits(d, files)
    if hits:
        die('금지어 발견: ' + ', '.join(f'{n}:"{w}"' for n, w in hits))
    return files


def write_all(d):
    files = render_all(d)
    # 소식 html은 현재 소식 목록 기준으로 정리(삭제된 소식 파일 제거)
    keep = {k for k in files if k.startswith('news/') and k != 'news/index.html'}
    for p in (ROOT / 'news').glob('20*.html'):
        if f'news/{p.name}' not in keep:
            p.unlink()
    for p in (ROOT / 'guide').glob('*.html'):
        if f'guide/{p.name}' not in files:
            p.unlink()
    for p in (ROOT / 'qa').glob('*.html'):
        if f'qa/{p.name}' not in files:
            p.unlink()
    for name, text in files.items():
        p = ROOT / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding='utf-8')
    return sorted(files)
