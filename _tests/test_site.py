"""루트 사이트 시험. 실행: python3 -m unittest discover -s _tests -v  (메뉴 저장소 ~/Downloads/3 필요, playwright는 없으면 화면 시험만 건너뜀)"""
import http.server, json, os, pathlib, re, shutil, socketserver, subprocess, sys, tempfile, threading, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / '_tools'))
import sitelib

_m = re.search(r'최종 수정일: (\d{4}-\d{2}-\d{2})', (ROOT / 'llms-full.txt').read_text(encoding='utf-8'))
D = sitelib.Data(_m.group(1) if _m else '2026-12-14')  # 마지막 빌드 날짜 기준(날짜가 바뀌어도 시험이 깨지지 않게)
PAGES = sorted(p for p in ROOT.rglob('*.html') if not any(x in p.parts for x in ('_tools', '_tests', '_data', '.git')) and not p.name.startswith('naver'))
CSS = (ROOT / 'assets' / 'site.css').read_text(encoding='utf-8')


def lum(h):
    h = h.lstrip('#'); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in c]
    return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]


def ratio(a, b):
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + .05) / (y + .05)


def tokens():
    return dict(re.findall(r'--(\w+):(#[0-9a-fA-F]{6})', CSS))


class Static(unittest.TestCase):
    def test_generated_files_match_build(self):
        # 커밋된 파일이 지금 데이터로 다시 만든 결과와 같은지(손으로 고친 흔적·낡은 값 방지)
        files = sitelib.render_all(D)
        for name, text in files.items():
            self.assertEqual((ROOT / name).read_text(encoding='utf-8'), text, name + ' 이(가) 최신 빌드와 다름: python3 _tools/build.py')

    def test_forbidden_words_zero(self):
        for p in PAGES + [ROOT / 'llms.txt', ROOT / 'llms-full.txt', ROOT / 'sitemap.xml', ROOT / 'robots.txt']:
            t = p.read_text(encoding='utf-8')
            for ph in D.home['allowedPhrases']:
                t = t.replace(ph, '')
            for w in D.home['forbidden']:
                self.assertNotIn(w, t, f'{p.name}: 금지어 {w}')

    def test_home_basics(self):
        t = (ROOT / 'index.html').read_text(encoding='utf-8')
        self.assertNotIn('http-equiv="refresh"', t)
        self.assertIn('<link rel="canonical" href="https://daejeon-uhsang.github.io/">', t)
        self.assertIn('name="naver-site-verification" content="33ec54a5c5c223de47436a7a98ee5feaed0bd40a"', t)
        self.assertIn('<meta name="google-site-verification" content="4gPEdGPH3S7AzFkNcOk5FT0_lksKuqqevqmVoS9Vxe0">', t)
        self.assertEqual((ROOT / 'naver80e37b478464afb70dd19d4c5897006c.html').read_text(), 'naver-site-verification: naver80e37b478464afb70dd19d4c5897006c.html')
        for h in D.store['hours']:
            self.assertIn(h['label'], t)  # 스크립트 없이도 보이는 영업시간 글자
        self.assertIn('정기 휴무 없음', t)
        self.assertIn('목·금에 준비해 드리며, 하루 전까지 예약해 주세요', t)
        if D.news:  # 소식이 있으면 '최근 소식' 칸, 0건이면 칸 숨김
            self.assertIn('id="recent-news"', t)
        else:
            self.assertNotIn('id="recent-news"', t)
        self.assertNotIn('연중무휴', t)

    def test_search_terms_and_manjib_rule(self):
        t = (ROOT / 'index.html').read_text(encoding='utf-8')
        title = re.search(r'<title>(.*?)</title>', t).group(1)
        desc = re.search(r'name="description" content="(.*?)"', t).group(1)
        h1 = re.search(r'<h1>(.*?)</h1>', t, re.S).group(1)
        first_p = re.search(r'<p class="intro">(.*?)</p>', t, re.S).group(1)
        for where, txt in (('title', title), ('h1', h1)):
            self.assertIn('신대방역', txt, where)
            self.assertIn('술집', txt, where)
        for term in ('신대방역 술집', '2차', '송년회'):
            self.assertIn(term, desc)
        for term in ('신대방역 술집', '신대방역 2번 출구에서 걸어서 9분', '관악구', '송년회', '2차'):
            self.assertIn(term, first_p)
        # 본문 첫 문단이 h1 다음 첫 <p>
        self.assertLess(t.index('<h1>'), t.index('class="intro"'))
        # 본문 첫 문단(h1 뒤 첫 <p>)이 소개 문단
        # 읽기 순서=화면 순서: h1 → 영업 상태 → 예약·전화·길찾기 → 소개 문단
        order = [t.index(x) for x in ('<h1>', 'id="badge"', 'btn primary', 'class="intro"')]
        self.assertEqual(order, sorted(order))
        # '맛집'은 허용 문구 1종 밖에서 0건, 문구 자체도 대문 1회
        for p in PAGES:
            tx = p.read_text(encoding='utf-8')
            for ph in D.home['allowedPhrases']:
                tx = tx.replace(ph, '')
            self.assertNotIn('맛집', tx, p.name)
        self.assertEqual(D.home['allowedPhrases'], [])

    def test_facts_corrected(self):
        for p in PAGES + [ROOT / 'llms.txt']:
            t = p.read_text(encoding='utf-8')
            self.assertNotIn('구로디지털단지역에서 도보 15분', t, p.name)
            self.assertNotIn('구로디지털단지역에서도 걸어서 15분', t, p.name)
            self.assertNotIn('구로디지털단지역에서 걸어서 15분', t, p.name)
        t = (ROOT / 'index.html').read_text(encoding='utf-8')
        self.assertIn('순대볶음 주문 10건 중 약 3건에 파스타 면사리가 함께 나갔습니다(2025-12-14~2026-12-13, 889건 중 248건).', t)
        self.assertIn('해물전·부추전(통새우오징어부추전) 주문 2건 중 1건 가까이 전통주를 함께 드셨습니다(같은 기간 243건 중 117건).', t)
        self.assertIn('미나리 조개 어묵탕 주문 2건 중 1건 가까이 전통주를 함께 드셨습니다(같은 기간 162건 중 77건).', t)
        self.assertIn('전통주는 메뉴판에서 고르세요(샘플러 3종 18,000원부터).', t)
        self.assertNotIn('전통주 한 잔', t)
        self.assertNotIn('세 건 중 한 건꼴', t)
        for w in ('때문에', '덕분에', '늘었', '높였'):
            self.assertNotIn(w, t)  # 인과 표현 금지
        self.assertIn('Google Analytics', t)
        self.assertNotIn('Google Fonts', t)  # 자체 호스팅 후 고지 문구에서 제거(사실과 일치)
        self.assertIn('지나친 음주는 건강을 해칩니다', t)

    def test_d23_names_and_mungtigi(self):
        for p in PAGES + [ROOT / 'llms.txt', ROOT / 'llms-full.txt']:
            tx = p.read_text(encoding='utf-8')
            self.assertNotIn('한우 1++ 육회와 육사시미', tx, p.name)
            self.assertNotIn('한우 1++ 육사시미', tx.replace('한우 암소 1++ 육사시미', ''), p.name)
        self.assertIn('한우 암소 1++ 육사시미', (ROOT / 'qa/yukhoe-yuksasimi-cut.html').read_text(encoding='utf-8'))
        self.assertIn('목·금에 준비해 드리며, 하루 전까지 예약해 주세요', (ROOT / 'qa/mungtigi-reservation.html').read_text(encoding='utf-8'))
        self.assertIn('목·금에 준비해 드리며, 하루 전까지 예약해 주세요', (ROOT / 'index.html').read_text(encoding='utf-8'))
        self.assertIn('목·금 제공, 하루 전까지 예약', (ROOT / 'llms.txt').read_text(encoding='utf-8'))
        for slug in ('year-end-party-4', 'date', 'after-work-dinner', 'last-order'):  # d20261214-33 새 4문항
            self.assertTrue((ROOT / f'qa/{slug}.html').exists(), slug)
        self.assertIn('마지막 주문은 월요일부터 토요일 새벽 1시, 일요일 밤 11시입니다.', (ROOT / 'qa/last-order.html').read_text(encoding='utf-8'))
        for p in [ROOT / 'index.html', ROOT / 'llms.txt', ROOT / 'llms-full.txt', *ROOT.glob('qa/*.html'), *ROOT.glob('news/*.html'), *ROOT.glob('guide/*.html')]:
            if p.exists():
                tx = p.read_text(encoding='utf-8')
                self.assertNotIn('토요일 ' + '제외', tx, p.name)
                self.assertNotIn('60' + '여', tx, p.name)

    def test_every_page_shell(self):
        for p in PAGES:
            t = p.read_text(encoding='utf-8')
            self.assertIn('주류는 19세 미만 판매하지 않습니다', t, p.name)
            self.assertIn('공공누리 제1유형', t, p.name)
            self.assertIn('class="bottombar"', t, p.name)
            self.assertIn(D.store['bookingUrl'], t, p.name)
            self.assertIn('tel:' + D.store['telephone'], t, p.name)
            self.assertIn('rel="canonical"', t, p.name)

    def test_booking_buttons_a(self):
        """12/14 d20261214-35: 대문 상품별 예약 버튼, 파트너센터 주소 0건, 예약금·취소 답은 '네이버 예약 화면 안내' 기준."""
        home = (ROOT / 'index.html').read_text(encoding='utf-8')
        self.assertIn('href="https://m.booking.naver.com/booking/6/bizes/1058283/items/6066436"', home)
        self.assertIn('href="https://m.booking.naver.com/booking/6/bizes/1058283/items/8239817"', home)
        self.assertIn('목·금 제공', home)
        self.assertIn('13명 이상은 전화 0507-1382-0414', home)
        mq = (ROOT / 'qa/mungtigi-reservation.html').read_text(encoding='utf-8')
        self.assertIn('items/8239817" data-ev="reserve_click" data-book="mungtigi"', mq)
        for p in PAGES:
            t = p.read_text(encoding='utf-8')
            self.assertNotIn('partner.booking.naver.com', t, p.name)
            for u in re.findall(r'https://[a-z.]*booking\.naver\.com/[^"\s<]*', t):  # 손님용 업체·두 상품 주소만
                self.assertRegex(u, r'^https://m\.booking\.naver\.com/booking/6/bizes/1058283(/items/(6066436|8239817))?$', p.name)
        dep = (ROOT / 'qa/booking-deposit.html').read_text(encoding='utf-8')
        self.assertIn('네이버 예약 화면에 나오는 안내를 따릅니다', dep)
        can = (ROOT / 'qa/booking-cancel.html').read_text(encoding='utf-8')
        self.assertIn('네이버 예약 화면(예약·결제 단계와 예약 내역)에 나오는 안내를 따릅니다', can)
        for t in (dep, can):
            self.assertFalse(re.search(r'\d+\s*%|\d+일 전|\d+시간 전', re.sub(r'<script.*?</script>|<style.*?</style>', '', t, flags=re.S)), '지어낸 환불 비율·기한 문구')

    def test_jsonld_parses(self):
        kinds = {}
        for p in PAGES:
            t = p.read_text(encoding='utf-8')
            for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', t, re.S):
                j = json.loads(m)
                kinds.setdefault(str(j['@type']), []).append(p.name)
        self.assertIn("['Restaurant', 'BarOrPub']", kinds)
        self.assertEqual(len(kinds['FAQPage']), 1 + 22)
        home = json.loads(re.findall(r'ld\+json">(.*?)</script>', (ROOT / 'index.html').read_text(), re.S)[0])
        # 12/14 d20261214-35 예약 A안: 상품별 ReserveAction 2개(일반·뭉티기), 손님용 m.booking 주소만
        pa = home['potentialAction']
        self.assertEqual([a['@type'] for a in pa], ['ReserveAction', 'ReserveAction'])
        self.assertEqual([a['target']['urlTemplate'] for a in pa],
                         ['https://m.booking.naver.com/booking/6/bizes/1058283/items/6066436',
                          'https://m.booking.naver.com/booking/6/bizes/1058283/items/8239817'])
        self.assertEqual([a['name'] for a in pa], ['대전어상 예약', '한우뭉티기 예약 (목, 금)'])
        self.assertEqual(home['telephone'], D.store['telephone'])
        self.assertEqual(len(home['openingHoursSpecification']), 2)
        q = json.loads(re.findall(r'ld\+json">(.*?)</script>', (ROOT / 'qa/index.html').read_text(), re.S)[0])
        self.assertEqual(len(q['mainEntity']), 22)
        vis = re.sub(r'<script.*?</script>', '', (ROOT / 'qa/index.html').read_text(), flags=re.S)
        self.assertFalse(re.search(r'\{[^{}]+\}', vis), '가격 치환 안 된 {…}')

    def test_links_unbroken(self):
        guide_slugs = {g['slug'] for g in D.menu_guides}
        files = {str(p.relative_to(ROOT)) for p in ROOT.rglob('*') if p.is_file()}
        bad = []
        for p in PAGES:
            t = p.read_text(encoding='utf-8')
            ids = set(re.findall(r'\sid="([^"]+)"', t))
            for u in re.findall(r'(?:href|src)="([^"]+)"', t):
                if u.startswith(('http://', 'https://', 'tel:', 'mailto:')):
                    continue
                if u.startswith('#'):
                    if u[1:] not in ids: bad.append((p.name, u))
                    continue
                path = u.split('#')[0].split('?')[0]
                if path.startswith('/menu/'):  # 메뉴 저장소 소속: 허용 목록만
                    ok = path == '/menu/' or (path.startswith('/menu/guide/') and path[12:-5] in guide_slugs and path.endswith('.html'))
                    if not ok: bad.append((p.name, u))
                    continue
                rel = path.lstrip('/')
                if rel == '' or rel.endswith('/'):
                    rel += 'index.html'
                if rel not in files: bad.append((p.name, u))
        self.assertEqual(bad, [], f'깨진 링크 {bad}')

    def test_sitemap_index(self):
        t = (ROOT / 'sitemap.xml').read_text()
        self.assertIn('<sitemapindex', t)
        self.assertIn('/sitemap-root.xml', t)
        self.assertIn('/menu/sitemap.xml', t)
        root = (ROOT / 'sitemap-root.xml').read_text()
        self.assertEqual(root.count('<url>'), 3 + 22 + (1 + len(D.news) if D.news else 0))  # 대문+Q&A 목록+안내글 목록+22 (+소식 목록·소식, 0건이면 /news/ 제외)

    def test_css_rules(self):
        tk = tokens()
        # 글자색에 금색 금지
        self.assertFalse(re.search(r'[^-]color:\s*var\(--gold\)', CSS), '글자색에 금색 사용')
        self.assertFalse(re.search(r'[^-]color:\s*' + tk['gold'], CSS, re.I))
        # 글씨 16px 이상(제목은 더 큼)
        sizes = [int(x) for x in re.findall(r'font-size:\s*(\d+)px', CSS)] + [int(x) for x in re.findall(r'font:[^;]*?(\d+)px', CSS)]
        self.assertTrue(sizes and min(sizes) >= 16, f'16px 미만 글씨 {sorted(set(sizes))}')
        # 대비 4.5:1
        pairs = [('ink', 'paper'), ('ink', 'paper2'), ('crimson', 'paper'), ('crimson', 'paper2'), ('white', 'crimson'),
                 ('paper', 'ink'), ('white', 'ink'), ('muted', 'paper'), ('muted', 'paper2'), ('white', 'crimson')]
        for a, b in pairs:
            self.assertGreaterEqual(ratio(tk[a], tk[b]), 4.5, f'{a} on {b} = {ratio(tk[a], tk[b]):.2f}')
        # 머리 띠: 반투명 한지(.82) 위 먹 글자
        self.assertIn('color-scheme:only light', CSS)

    def test_no_secrets(self):
        for p in ROOT.rglob('*'):
            if p.is_file() and '.git' not in p.parts and '_tests' not in p.parts and p.suffix in ('.html', '.js', '.py', '.json', '.css', '.txt', '.xml'):
                t = p.read_text(encoding='utf-8', errors='ignore')
                self.assertFalse(re.search(r'ghp_|github_pat_|AIza[0-9A-Za-z_-]{20}|sk-[A-Za-z0-9]{20}', t), p)

    def test_no_external_font_calls(self):
        # 글꼴 자체 호스팅(12/14 d20261214-24): 어떤 페이지·CSS도 fonts.googleapis/gstatic을 부르지 않는다
        for p in PAGES + [ROOT / 'assets' / 'site.css', ROOT / 'assets' / 'fonts' / 'fonts.css']:
            t = p.read_text(encoding='utf-8')
            self.assertNotIn('fonts.googleapis', t, p.name)
            self.assertNotIn('fonts.gstatic', t, p.name)
            self.assertIn('/assets/fonts/fonts.css', t) if p in PAGES else None
        fc = (ROOT / 'assets' / 'fonts' / 'fonts.css').read_text(encoding='utf-8')
        files = re.findall(r'url\(([^)]+)\)', fc)
        self.assertGreater(len(files), 300)
        for f in files:
            self.assertTrue((ROOT / 'assets' / 'fonts' / f).is_file(), f)
        self.assertTrue((ROOT / 'assets' / 'fonts' / 'OFL.txt').is_file())

    def test_footer_privacy_notice(self):
        for p in PAGES:
            t = p.read_text(encoding='utf-8')
            self.assertIn('href="/privacy.html"', t, p.name)
            self.assertIn('Google(미국 등 해외 서버)', t, p.name)
            self.assertIn('tools.google.com/dlpage/gaoptout', t, p.name)
            self.assertIn('0507-1382-0414', t, p.name)

    def test_privacy_page(self):
        t = (ROOT / 'privacy.html').read_text(encoding='utf-8')
        for w in ('처리하는 항목', '이용 목적', '국외 이전', 'Google LLC(미국)', 'Microsoft Clarity', 'Meta 픽셀', '30일 보관', 'optout.aboutads.info', '거부 방법', '보관 기간', '문의처', '0507-1382-0414', 'gaoptout'):
            self.assertIn(w, t)
        js = (ROOT / 'assets' / 'site.js').read_text(encoding='utf-8')
        self.assertEqual(js.count('allow_google_signals:false'), 2)
        self.assertEqual(js.count('allow_ad_personalization_signals:false'), 2)

    def test_aeo_geo_1214(self):
        rb = (ROOT / 'robots.txt').read_text(encoding='utf-8')
        for b in ('GPTBot', 'OAI-SearchBot', 'ChatGPT-User', 'ClaudeBot', 'Claude-SearchBot', 'Claude-User', 'Google-Extended',
                  'Googlebot', 'Bingbot', 'PerplexityBot', 'Applebot-Extended'):
            self.assertRegex(rb, rf'User-agent: {b}\nAllow: /\n')
        self.assertNotIn('Disallow', rb)
        self.assertIn('Sitemap: https://daejeon-uhsang.github.io/sitemap.xml', rb)
        lf = (ROOT / 'llms-full.txt').read_text(encoding='utf-8')
        self.assertIn('기준일: ' + D.today, lf)
        self.assertIn('한우 암소 1++ 육사시미 — 35,000원', lf)
        self.assertIn('순대볶음 주문 10건 중 약 3건에 파스타 면사리가 함께 나갔습니다(2025-12-14~2026-12-13, 889건 중 248건).', lf)
        self.assertEqual(lf.count('\n### ') - sum(1 for s in D.menu['sections'] for _ in [0]) - len(D.home['pairCards']) - min(5, len(D.news)), len(D.faq))
        for it in D.items.values():
            self.assertIn(it['name'].lstrip('↳ ').strip(), lf)
        for w in ('어복쟁반', '맛집', '폐업'):
            self.assertNotIn(w, lf)
        self.assertIn('llms-full.txt', (ROOT / 'llms.txt').read_text(encoding='utf-8'))
        for p in PAGES:
            t = p.read_text(encoding='utf-8')
            m = re.search(r'<meta property="og:updated_time" content="(\d{4}-\d{2}-\d{2})">', t)
            self.assertTrue(m, p.name)
            rel = str(p.relative_to(ROOT))
            news = next((n for n in D.news if rel == f'news/{n["date"]}-{n["slug"]}.html'), None)
            guide = next((g for g in D.guides if rel == f'guide/{g["slug"]}.html'), None)
            expect = news['modified'] if news else guide['modified'] if guide else D.today
            self.assertEqual(m.group(1), expect, p.name)  # 페이지별 기대 날짜와 대조
            self.assertIn('"dateModified"', t, p.name)
        home = json.loads(re.findall(r'ld\+json">(.*?)</script>', (ROOT / 'index.html').read_text(), re.S)[0])
        self.assertEqual(home['dateModified'], D.today)
        for k in ('servesCuisine', 'priceRange', 'acceptsReservations', 'hasMenu', 'geo'):
            self.assertTrue(home.get(k) not in (None, '', []), k)
        self.assertEqual(home['hasMenu'], 'https://daejeon-uhsang.github.io/menu/')
        self.assertTrue((ROOT / '937f62f024457f97df7d72237b17e368.txt').read_text().strip() == '937f62f024457f97df7d72237b17e368')

    def test_menu_untouched(self):
        self.assertFalse((ROOT / 'menu').exists())


class RealNews(unittest.TestCase):
    """실제 게시된 소식(12/14 송년 1호 등) 공통 확인."""
    def test_each_news_page(self):
        for n in D.news:
            p = ROOT / 'news' / f'{n["date"]}-{n["slug"]}.html'
            t = p.read_text(encoding='utf-8')
            j = [json.loads(x) for x in re.findall(r'ld\+json">(.*?)</script>', t, re.S)]
            na = [x for x in j if x.get('@type') == 'NewsArticle']
            self.assertEqual(len(na), 1, p.name)
            self.assertEqual(na[0]['headline'], n['title'])
            self.assertEqual(na[0]['datePublished'], n['date'])
            self.assertTrue(na[0].get('image'))
            self.assertIn(f'<link rel="canonical" href="https://daejeon-uhsang.github.io/news/{n["date"]}-{n["slug"]}.html">', t)
            self.assertIn(D.store['bookingUrl'], t)  # 예약 링크
            for r in n.get('related', []):
                self.assertIn(f'href="{r["href"]}"', t)
            if any(w in n['body_filled'] for w in ('전통주', '약주', '청주', '소주')):
                self.assertIn('19세 미만', t)  # 주류 문구
            self.assertIn(n['decision'], (ROOT / '_data/news' / f'{n["date"]}-{n["slug"]}.json').read_text(encoding='utf-8'))
            self.assertNotIn('{', re.sub(r'<script.*?</script>|<style.*?</style>', '', t, flags=re.S))  # 치환 안 된 {메뉴명} 없음

    def test_year_end_party_matches_approved_text(self):
        n = next((x for x in D.news if x['slug'] == 'year-end-party'), None)
        if n is None:
            self.skipTest('송년 소식 없음')
        t = (ROOT / 'news/2026-12-14-year-end-party.html').read_text(encoding='utf-8')
        self.assertIn('/menu/guide/year-end-party.html', t)
        self.assertIn('백순대 내장볶음 소 25,000원, 중 35,000원<br>', t)  # 줄바꿈 유지
        self.assertIn('instagram.com/p/Dg6hCsmmHfT/', t)

    def test_related_validation(self):
        for bad in ([{'href': 'https://evil.example/', 'label': '나쁜 링크'}], [{'href': '/menu/guide/../x.html', 'label': '경로'}],
                    [{'href': '/menu/', 'label': ''}], [{'href': '/qa/'}] * 5):
            with self.assertRaises(SystemExit):
                sitelib.check_related(bad, 'x')
        sitelib.check_related([{'href': '/menu/guide/year-end-party.html', 'label': '송년회 안내'}], 'x')


class NewsBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = pathlib.Path(tempfile.mkdtemp())
        cls.site = cls.tmp / 'site'
        shutil.copytree(ROOT, cls.site, ignore=shutil.ignore_patterns('.git', '__pycache__'))
        from PIL import Image
        cls.photo = cls.tmp / 'p.jpg'
        Image.new('RGB', (2000, 1200), (120, 20, 20)).save(cls.photo)
        cls.good = {'slug': 'mungtigi', 'date': '2026-12-12', 'category': '뭉티기 입고', 'title': '뭉티기 입고 안내 12/17 목 예약',
                    'body': '12월 17일 목요일 뭉티기가 들어옵니다.\n\n한우뭉티기 중 {한우뭉티기}원, 목·금 제공, 하루 전까지 예약입니다.',
                    'photos': [str(cls.photo)], 'instagram_url': 'https://www.instagram.com/p/TEST/', 'menu_ids': ['f110'], 'decision': 'TEST-0001'}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_nb(self, data, *flags):
        f = self.tmp / 'in.json'
        f.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        return subprocess.run([sys.executable, str(self.site / '_tools' / 'news_build.py'), str(f), '--today', '2026-12-14', *flags],
                              capture_output=True, text=True, env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})

    def test_1_rejects_forbidden_and_rolls_back(self):
        def snap():
            return {str(p.relative_to(self.site)): p.read_bytes() for p in self.site.rglob('*')
                    if p.is_file() and not any(x in p.parts for x in ('__pycache__', '_tests', '_tools'))}
        before = snap()
        bad = dict(self.good, slug='bad', body='이번 주 할인 행사')
        r = self.run_nb(bad)
        self.assertEqual(snap(), before, '실패 뒤 사이트 파일이 실행 전과 다름')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('금지어', r.stderr + r.stdout)
        self.assertFalse((self.site / '_data/news/2026-12-12-bad.json').exists())
        self.assertEqual(list((self.site / 'news').glob('*-bad.html')), [])
        self.assertEqual(list((self.site / 'news/img').glob('*bad-*')) if (self.site / 'news/img').exists() else [], [])

    def test_2_rejects_missing_decision_and_bad_menu(self):
        g = dict(self.good); g.pop('decision')
        self.assertNotEqual(self.run_nb(g).returncode, 0)
        self.assertNotEqual(self.run_nb(dict(self.good, menu_ids=['zzz'])).returncode, 0)
        self.assertNotEqual(self.run_nb(dict(self.good, title='짧음')).returncode, 0)

    def test_3_dry_run_writes_nothing(self):
        r = self.run_nb(self.good, '--dry-run')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.site / '_data/news/2026-12-12-mungtigi.json').exists())

    GUIDE = {'kind': 'guide', 'slug': 'sindaebang-sulzip-guide', 'date': '2026-12-15', 'title': '신대방역 술집, 새벽까지 여는 한식주점 찾는 법',
             'keyword': '신대방역 술집', 'body': '## 몇 시까지 여나\n\n월~토 새벽 2시까지입니다.\n\n## 대표 안주\n\n백순대 내장볶음 {백순대 내장볶음}원입니다.',
             'photos': [], 'menu_ids': ['f101'], 'decision': 'TEST-0002'}

    def test_5_guide_build_and_remove(self):
        r = self.run_nb(self.GUIDE)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        pg = (self.site / 'guide/sindaebang-sulzip-guide.html').read_text(encoding='utf-8')
        self.assertIn('<h2>몇 시까지 여나</h2>', pg)
        self.assertIn('소 25,000 / 중 35,000', pg)
        self.assertEqual(json.loads(re.findall(r'ld\+json">(.*?)</script>', pg, re.S)[0])['@type'], 'Article')
        self.assertIn('sindaebang-sulzip-guide.html', (self.site / 'sitemap-root.xml').read_text())
        self.assertIn('sindaebang-sulzip-guide.html', (self.site / 'guide/index.html').read_text())
        self.assertIn('sindaebang-sulzip-guide.html', (self.site / 'index.html').read_text())
        self.assertIn('sindaebang-sulzip-guide.html', (self.site / 'llms.txt').read_text())
        # 같은 슬러그로 다시 만들다 실패해도 기존 글은 보존
        bad = dict(self.GUIDE, body='이번 주 할인')
        self.assertNotEqual(self.run_nb(bad).returncode, 0)
        self.assertIn('몇 시까지 여나', (self.site / 'guide/sindaebang-sulzip-guide.html').read_text(encoding='utf-8'))
        # 메뉴 안내글과 같은 슬러그 금지, 맛집 단어 금지
        self.assertNotEqual(self.run_nb(dict(self.GUIDE, slug='sindaebang-2cha')).returncode, 0)
        self.assertNotEqual(self.run_nb(dict(self.GUIDE, body='여기는 맛집입니다')).returncode, 0)
        r = subprocess.run([sys.executable, str(self.site / '_tools' / 'news_build.py'), '--remove', 'guide:sindaebang-sulzip-guide', '--today', '2026-12-14'], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.site / 'guide/sindaebang-sulzip-guide.html').exists())

    def test_6_security_and_rollback(self):
        home = self.site / '_data/home.json'
        before = home.read_text(encoding='utf-8')
        for bad in ('news:../home', 'guide:../home', 'news:..', 'guide:a/../../home', 'guide:'):
            r = subprocess.run([sys.executable, str(self.site / '_tools/news_build.py'), '--remove', bad], capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0, bad)
        self.assertEqual(home.read_text(encoding='utf-8'), before)
        # slug 경로 이탈: 사진을 쓰기 전에 거절
        r = self.run_nb(dict(self.good, slug='../../../outside'))
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse((self.tmp / 'outside-1.webp').exists())
        # decision null·빈 값·modified HTML·예약어 slug
        for k, v in (('decision', None), ('decision', ''), ('modified', '2026-12-12<img src=x>'), ('slug', 'index')):
            self.assertNotEqual(self.run_nb(dict(self.GUIDE, **{k: v})).returncode, 0, (k, v))
        # 실패(두 번째 사진 없음) 시 첫 사진도 남기지 않음
        r = self.run_nb(dict(self.good, slug='twophoto', photos=[str(self.photo), str(self.tmp / 'nope.jpg')]))
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(list((self.site / 'news/img').glob('*twophoto*')) if (self.site / 'news/img').exists() else [], [])
        # 기존 글 재생성이 금지어로 실패해도 기존 사진·글 보존
        self.assertEqual(self.run_nb(self.good).returncode, 0)
        img = self.site / 'news/img/2026-12-12-mungtigi-1.webp'
        data = img.read_bytes()
        self.assertNotEqual(self.run_nb(dict(self.good, body='취하도록 드세요')).returncode, 0)
        self.assertEqual(img.read_bytes(), data)
        self.assertTrue((self.site / 'news/2026-12-12-mungtigi.html').exists())
        # 공백·폭 없는 문자 끼워 넣은 금지어
        self.assertNotEqual(self.run_nb(dict(self.good, body='몸에\u200b 좋은 안주')).returncode, 0)
        # 없는 사진 경로
        self.assertNotEqual(self.run_nb(dict(self.good, photos=['/news/img/missing.webp'])).returncode, 0)
        # dry-run 삭제는 아무것도 지우지 않음
        r = subprocess.run([sys.executable, str(self.site / '_tools/news_build.py'), '--remove', 'news:2026-12-12-mungtigi', '--dry-run'], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertTrue((self.site / '_data/news/2026-12-12-mungtigi.json').exists())
        subprocess.run([sys.executable, str(self.site / '_tools/news_build.py'), '--remove', 'news:2026-12-12-mungtigi', '--today', '2026-12-14'], check=True, capture_output=True)

    def test_4_build_and_remove(self):
        r = self.run_nb(self.good)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn('푸시는 하지 않았습니다', r.stdout)
        page = (self.site / 'news/2026-12-12-mungtigi.html').read_text(encoding='utf-8')
        j = [json.loads(x) for x in re.findall(r'ld\+json">(.*?)</script>', page, re.S)]
        self.assertEqual(j[0]['@type'], 'NewsArticle')
        self.assertEqual(j[0]['datePublished'], '2026-12-12')
        self.assertIn('45,000', page)  # 가격은 menu.json 값으로 치환
        self.assertNotIn('{한우뭉티기}', page)
        self.assertTrue((self.site / 'news/img/2026-12-12-mungtigi-1.webp').exists())
        home = (self.site / 'index.html').read_text(encoding='utf-8')
        self.assertIn('id="recent-news"', home)
        self.assertIn('2026-12-12-mungtigi.html', (self.site / 'news/index.html').read_text())
        self.assertIn('2026-12-12-mungtigi.html', (self.site / 'sitemap-root.xml').read_text())
        self.assertIn('2026-12-12 뭉티기' if False else '뭉티기 입고 안내', (self.site / 'llms.txt').read_text())
        self.assertNotIn('noindex', (self.site / 'news/index.html').read_text())
        self.assertIn('<loc>https://daejeon-uhsang.github.io/news/</loc>', (self.site / 'sitemap-root.xml').read_text())
        self.assertIn('<loc>https://daejeon-uhsang.github.io/news/2026-12-12-mungtigi.html</loc>', (self.site / 'sitemap-root.xml').read_text())
        r = subprocess.run([sys.executable, str(self.site / '_tools' / 'news_build.py'), '--remove', 'news:2026-12-12-mungtigi', '--today', '2026-12-14'], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.site / 'news/2026-12-12-mungtigi.html').exists())
        self.assertNotIn('2026-12-12-mungtigi', (self.site / 'index.html').read_text())


try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


@unittest.skipIf(sync_playwright is None, 'playwright 없음')
class Browser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        class H(http.server.SimpleHTTPRequestHandler):
            def __init__(s, *a, **k): super().__init__(*a, directory=str(ROOT), **k)
            def log_message(s, *a): pass
        cls.srv = socketserver.TCPServer(('127.0.0.1', 0), H)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.pw = sync_playwright().start()
        cls.br = cls.pw.chromium.launch()
        cls.base = f'http://127.0.0.1:{cls.port}'

    @classmethod
    def tearDownClass(cls):
        cls.br.close(); cls.pw.stop(); cls.srv.shutdown()

    def page(self, w, h=800, js=True):
        ctx = self.br.new_context(viewport={'width': w, 'height': h}, java_script_enabled=js, locale='ko-KR')
        ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(self.base) else r.abort())  # 외부(폰트·GA) 차단
        return ctx.new_page()

    PATHS = ['/', '/qa/', '/news/', '/qa/parking.html', '/privacy.html']

    def test_no_horizontal_scroll_and_targets(self):
        for w in (390, 800, 1280):
            pg = self.page(w)
            for path in self.PATHS:
                pg.goto(self.base + path)
                sw = pg.evaluate('document.documentElement.scrollWidth')
                self.assertLessEqual(sw, w, f'{path}@{w} 가로 스크롤 {sw}')
                small = pg.evaluate('''()=>[...document.querySelectorAll('a,button,summary')].filter(e=>{const r=e.getBoundingClientRect();const cs=getComputedStyle(e);return r.width>0&&cs.display!=='none'&&(r.height<48-0.5)&&!e.closest('.skip')&&!e.closest('p.prose')}).map(e=>e.textContent.trim().slice(0,20)+':'+Math.round(e.getBoundingClientRect().height))''')
                self.assertEqual(small, [], f'{path}@{w} 48px 미만 터치 영역 {small}')
                fs = pg.evaluate('''()=>{let m=99;document.querySelectorAll('body *').forEach(e=>{if(e.children.length===0&&e.textContent.trim()&&getComputedStyle(e).display!=='none'){m=Math.min(m,parseFloat(getComputedStyle(e).fontSize))}});return m}''')
                self.assertGreaterEqual(fs, 16, f'{path}@{w} 글씨 {fs}px')
            pg.context.close()

    def test_fonts_self_hosted_and_loaded(self):
        ctx = self.br.new_context(viewport={'width': 390, 'height': 800}, locale='ko-KR')
        ext, fonts = [], []
        def route(r):
            u = r.request.url
            if not u.startswith(self.base): ext.append(u); r.abort()
            else:
                if u.endswith('.woff2'): fonts.append(u)
                r.continue_()
        ctx.route('**/*', route)
        pg = ctx.new_page()
        resp = pg.goto(self.base + '/privacy.html')
        self.assertEqual(resp.status, 200)
        pg.evaluate('document.fonts.ready')
        pg.wait_for_timeout(500)
        self.assertTrue(pg.evaluate("document.fonts.check('16px \"Noto Sans KR\"','가')"))
        self.assertTrue(pg.evaluate("document.fonts.check('800 28px \"Nanum Myeongjo\"','가')"))
        self.assertTrue(fonts, '글꼴 파일이 내려받아지지 않음')
        bad = [u for u in ext if 'fonts.g' in u]
        self.assertEqual(bad, [])
        ctx.close()

    def test_hours_visible_without_script(self):
        pg = self.page(390, js=False)
        pg.goto(self.base + '/')
        txt = pg.inner_text('body')
        self.assertIn('월~토 17:00~02:00', txt)
        self.assertIn('일 17:00~24:00', txt)
        self.assertIn('정기 휴무 없음', txt)
        self.assertIn('하루 전', txt)
        # 첫 화면(스크롤 없이)에 예약 버튼이 보이는지: 390x800
        top = pg.evaluate("document.querySelector('.btn.primary').getBoundingClientRect().bottom")
        self.assertLess(top, 800, '첫 화면에 예약 버튼이 안 보임')
        pg.context.close()

    def test_status_badge_logic(self):
        pg = self.page(390)
        pg.goto(self.base + '/')
        hours = pg.evaluate("JSON.parse(document.getElementById('hours-data').textContent)")
        cases = [('2026-12-14T16:59:00+09:00', False, '17:00'), ('2026-12-14T17:00:00+09:00', True, '02:00'),
                 ('2026-12-15T01:30:00+09:00', True, '02:00'), ('2026-12-15T02:00:00+09:00', False, '17:00'),
                 ('2026-12-13T23:59:00+09:00', True, '00:00'), ('2026-12-14T00:30:00+09:00', False, '17:00'),
                 ('2026-12-13T01:00:00+09:00', True, '02:00'),  # 토요일 영업이 일요일 새벽까지
                 ('2026-12-13T12:00:00+09:00', False, '17:00')]
        for iso, opn, t in cases:
            r = pg.evaluate('([h,i])=>window.uhStatus(h,new Date(i))', [hours, iso])
            self.assertEqual(r['open'], opn, iso)
            self.assertEqual(r.get('closes') or r.get('opens'), t, iso)
        b = pg.inner_text('#badge')
        self.assertTrue(b.startswith('●'), b)
        pg.context.close()

    def test_first_screen_small_phone(self):
        # 갤럭시 작은 화면 390x667: 영업 상태·예약·전화·길찾기가 스크롤 없이 보임
        pg = self.page(390, 667)
        pg.goto(self.base + '/')
        r = pg.evaluate('''()=>{const bar=document.querySelector('.bottombar').getBoundingClientRect().top;
          const q=s=>{const e=document.querySelector(s).getBoundingClientRect();return e.bottom};
          return {badge:q('#badge'),res:q('.btn.primary'),call:q('.btn-row .btn:nth-child(1)'),map:q('.btn-row .btn:nth-child(2)'),bar:bar}}''')
        for k in ('badge', 'res', 'call', 'map'):
            self.assertLessEqual(r[k], r['bar'], f'{k} 이(가) 첫 화면(667px)에서 하단 바에 가려짐/아래 {r}')
        self.assertTrue(pg.inner_text('#badge').startswith('●'))
        pg.context.close()

    def test_first_screen_360x640(self):
        pg = self.page(360, 640)
        pg.goto(self.base + '/')
        r = pg.evaluate('''()=>{const g=s=>document.querySelector(s).getBoundingClientRect();
          const call=document.querySelector('.b-call');const rg=document.createRange();rg.selectNodeContents(call);const t=rg.getBoundingClientRect();const c=call.getBoundingClientRect();
          return {badge:g('#badge').bottom,res:g('.btn.primary').bottom,row:g('.btn-row').bottom,bar:g('.bottombar').top,
                  padR:c.right-t.right,padL:t.left-c.left,resTop:g('.btn.primary').top,sw:document.documentElement.scrollWidth}}''')
        self.assertLessEqual(r['row'], r['bar'], f'360x640 첫 화면에서 버튼이 하단 바에 가림 {r}')
        self.assertLessEqual(r['res'], r['bar'])
        pg.evaluate('document.fonts.ready')
        for sel in ('.btn.primary', '.btn-row .btn:nth-child(1)', '.btn-row .btn:nth-child(2)', '#badge'):
            b = pg.evaluate(f'''()=>{{const r=document.querySelector('{sel}').getBoundingClientRect();return [r.left,r.right,r.top,r.bottom,r.width,r.height]}}''')
            self.assertTrue(b[0] >= 0 and b[1] <= 360 and b[4] > 100 and b[3] <= r['bar'], f'{sel} 첫 화면에서 잘림/가림 {b}')
        self.assertGreaterEqual(r['padR'], 8, f'전화번호가 오른쪽 가장자리에 붙음 {r}')
        self.assertGreaterEqual(r['padL'], 8)
        self.assertLessEqual(r['sw'], 360)
        pg.context.close()

    def test_forced_dark_stays_light(self):
        ctx = self.br.new_context(viewport={'width': 390, 'height': 800}, color_scheme='dark')
        pg = ctx.new_page()
        pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(self.base) else r.abort())
        pg.goto(self.base + '/')
        self.assertEqual(pg.evaluate("getComputedStyle(document.body).backgroundColor"), 'rgb(248, 240, 222)')
        self.assertEqual(pg.evaluate("getComputedStyle(document.querySelector('h1')).color"), 'rgb(24, 14, 0)')
        ctx.close()

    def test_bottombar_does_not_cover_content(self):
        for path in self.PATHS + ['/guide/']:
            for w in (390, 1280):
                pg = self.page(w, 700)
                pg.goto(self.base + path, wait_until='networkidle')
                pg.evaluate('document.fonts.ready.then(()=>1)')  # 글꼴 적용 뒤 높이로 판정(가끔 실패하던 원인)
                pg.evaluate('window.scrollTo(0, document.documentElement.scrollHeight)')
                pg.wait_for_timeout(100)
                r = pg.evaluate('''()=>{const bar=document.querySelector('.bottombar').getBoundingClientRect().top;
                  const last=[...document.querySelectorAll('footer *')].filter(e=>e.children.length===0&&e.textContent.trim()).pop().getBoundingClientRect().bottom;
                  return [last,bar,document.documentElement.scrollHeight]}''')
                self.assertLessEqual(r[0], r[1], f'{path}@{w} 마지막 글이 하단 바에 가려짐 {r}')
                pg.context.close()

    def test_scroll_lengths_reported(self):
        out = {}
        for path in self.PATHS + ['/guide/']:
            pg = self.page(390, 800)
            pg.goto(self.base + path)
            out[path] = pg.evaluate('document.documentElement.scrollHeight')
            pg.context.close()
        print('\n스크롤 길이(390px, px):', out)
        self.assertLess(out['/'], 4000)

    def test_screens_and_a11y(self):
        pg = self.page(390)
        pg.goto(self.base + '/qa/')
        d = pg.locator('details.qa').first
        d.locator('summary').click()
        self.assertTrue(pg.evaluate("document.querySelector('details.qa').open"))
        self.assertEqual(pg.locator('details.qa').count(), 22)
        pg.goto(self.base + '/')
        self.assertEqual(pg.evaluate("document.querySelectorAll('h1').length"), 1)
        self.assertEqual(pg.locator('.bottombar').is_visible(), True)
        pg.context.close()


if __name__ == '__main__':
    unittest.main(verbosity=2)
