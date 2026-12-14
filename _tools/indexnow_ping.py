#!/usr/bin/env python3
"""IndexNow 제출(Bing 엔드포인트): python3 _tools/indexnow_ping.py [--dry] [--only URL ...]
--only: 주어진 주소만 제출(새 소식 1건 등, 사이트 주소만 허용).
배포가 끝난 뒤 1회만 실행한다. 대문·Q&A·안내글·소식·메뉴판 주소를 sitemap-root.xml·메뉴 저장소 sitemap에서 모아 보낸다.
키 파일(<키>.txt, 공개값)은 루트에 있어야 한다. 실패하면 한 번만 다시 시도한다. HTTP 코드를 출력한다."""
import json, pathlib, re, sys, time, urllib.request, urllib.error

ROOT = pathlib.Path(__file__).resolve().parent.parent
HOST = 'daejeon-uhsang.github.io'
BASE = 'https://' + HOST
ENDPOINT = 'https://www.bing.com/indexnow'


def key():
    ks = [p for p in ROOT.glob('*.txt') if re.fullmatch(r'[0-9a-f]{32}', p.stem)]
    if len(ks) != 1:
        sys.exit('IndexNow 키 파일(32자 .txt)이 루트에 정확히 1개 있어야 합니다')
    k = ks[0].stem
    if ks[0].read_text().strip() != k:
        sys.exit('키 파일 내용이 파일명과 다릅니다')
    return k


def urls():
    out = [BASE + '/', BASE + '/llms.txt', BASE + '/llms-full.txt', BASE + '/menu/', BASE + '/menu/faq.html']
    t = (ROOT / 'sitemap-root.xml').read_text(encoding='utf-8')
    out += re.findall(r'<loc>(.*?)</loc>', t)
    ms = ROOT.parent.parent / 'Downloads' / '3' / 'sitemap.xml'
    if ms.exists():
        out += re.findall(r'<loc>(.*?)</loc>', ms.read_text(encoding='utf-8'))
    seen, res = set(), []
    for u in out:
        if u.startswith(BASE + '/') and u not in seen:
            seen.add(u); res.append(u)
    return res


def post(payload):
    req = urllib.request.Request(ENDPOINT, data=json.dumps(payload).encode(), method='POST',
                                 headers={'Content-Type': 'application/json; charset=utf-8'})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as ex:
        return ex.code
    except Exception as ex:
        print('요청 오류:', type(ex).__name__)
        return 0


def main():
    k = key()
    lst = urls()
    if '--only' in sys.argv:
        lst = [u for u in sys.argv[sys.argv.index('--only') + 1:] if not u.startswith('--')]
        bad = [u for u in lst if not u.startswith(BASE + '/')]
        if not lst or bad:
            sys.exit(f'--only 는 {BASE}/ 주소만 (오류: {bad or "없음"})')
    payload = {'host': HOST, 'key': k, 'keyLocation': f'{BASE}/{k}.txt', 'urlList': lst}
    print(f'제출 {len(payload["urlList"])}개')
    if '--dry' in sys.argv:
        print('\n'.join(payload['urlList'])); return
    code = post(payload)
    if code not in (200, 202):
        print('HTTP', code, '→ 한 번만 다시 시도')
        time.sleep(5)
        code = post(payload)
    print('HTTP', code, '(200·202=접수)' if code in (200, 202) else '(실패)')
    sys.exit(0 if code in (200, 202) else 1)


if __name__ == '__main__':
    main()
