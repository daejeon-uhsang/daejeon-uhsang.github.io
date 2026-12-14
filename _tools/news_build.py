#!/usr/bin/env python3
"""승인본 소식·안내글 JSON 1건 → html·목록·대문·sitemap·llms.txt 갱신 (뼈대).

사용:
  python3 _tools/news_build.py <승인본.json> [--dry-run] [--today YYYY-MM-DD]
  python3 _tools/news_build.py --remove news:<날짜-슬러그>     (안내글은 guide:<슬러그>)

JSON 의 "kind": "news"(기본) 또는 "guide".
 news : slug, date, category(주류 입고·신메뉴·뭉티기 입고·시즌 안내), title(5~40자), body, photos[], instagram_url, menu_ids[], decision
 guide: slug, date, title(5~60자), keyword(노릴 검색어), description(선택 30~160자), body, photos[], menu_ids[], decision, modified(선택)
 공통: photos 는 실사진 로컬 경로(최대 5장, 1080px WebP로 변환), decision 은 사장님 승인 결정 번호(필수),
       본문의 {메뉴명}은 menu.json 가격으로 치환, '## 제목' 줄은 소제목, 빈 줄은 문단 나눔. 금지어가 있으면 실패.
안전장치: 생성만 한다. git push·배포는 하지 않는다(게시 담당이 승인 뒤 직접). 실패하면 이번에 만든 파일을 되돌린다.
"""
import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import sitelib
from sitelib import ROOT, die


def convert_photos(n, kind):
    """실사진 → 1080px 이하 WebP, /<kind>/img/<slug>-N.webp. 이미 사이트 경로면 그대로."""
    made, out = [], []
    pre = f'/{kind}/img/'
    for i, ph in enumerate(n['photos'], 1):
        if str(ph).startswith(pre):
            out.append(ph); continue
        src = pathlib.Path(ph).expanduser()
        if not src.is_file():
            die(f'사진 파일 없음: {ph}')
        try:
            from PIL import Image
        except ImportError:
            die('Pillow가 필요합니다 (pip install Pillow)')
        dst = ROOT / kind / 'img' / f'{n["slug"]}-{i}.webp'
        dst.parent.mkdir(parents=True, exist_ok=True)
        im = Image.open(src).convert('RGB')
        if im.width > 1080:
            im = im.resize((1080, round(im.height * 1080 / im.width)))
        im.save(dst, 'WEBP', quality=80)
        made.append(dst)
        out.append(pre + dst.name)
    return out, made


def data_path(kind, n):
    return ROOT / '_data' / ('news' if kind == 'news' else 'guides') / (f'{n["date"]}-{n["slug"]}.json' if kind == 'news' else f'{n["slug"]}.json')


def main(argv):
    today = argv[argv.index('--today') + 1] if '--today' in argv else None
    if argv[:1] == ['--remove']:
        kind, _, key = argv[1].partition(':')
        if kind not in ('news', 'guide') or not key:
            die('--remove news:<날짜-슬러그> 또는 guide:<슬러그>')
        p = ROOT / '_data' / ('news' if kind == 'news' else 'guides') / f'{key}.json'
        if not p.is_file():
            die(f'{argv[1]} 이(가) 없습니다')
        p.unlink()
        d = sitelib.Data(today)
        sitelib.write_all(d)
        print(f'{argv[1]} 삭제, 목록·sitemap 재생성. 푸시는 하지 않았습니다.')
        return
    srcs = [a for a in argv if not a.startswith('--') and a != today]
    if len(srcs) != 1:
        die('사용: news_build.py <승인본.json> [--dry-run]')
    n = json.loads(pathlib.Path(srcs[0]).expanduser().read_text(encoding='utf-8'))
    kind = n.pop('kind', 'news')
    if kind not in ('news', 'guide'):
        die('kind 는 news 또는 guide')
    check = sitelib.validate_news if kind == 'news' else sitelib.validate_guide
    d0 = sitelib.Data(today)
    if not isinstance(n.get('photos'), list) or len(n['photos']) > 5:
        die('photos 는 최대 5장 목록')
    dry = '--dry-run' in argv
    made, target, prior = [], None, None
    try:
        if dry:
            n['photos'] = [p if str(p).startswith(f'/{kind}/img/') else f'/{kind}/img/{n.get("slug", "x")}-{i}.webp' for i, p in enumerate(n['photos'], 1)]
            item = check(d0, n, '승인본')
            lst = d0.news if kind == 'news' else d0.guides
            lst.append(item)
            lst.sort(key=lambda x: (x.get('modified', x['date']), x['slug']), reverse=True)
            sitelib.render_all(d0)
            print('시험 통과(dry-run): 파일을 쓰지 않았습니다.')
            return
        n['photos'], made = convert_photos(n, kind)
        check(d0, n, '승인본')
        target = data_path(kind, n)
        target.parent.mkdir(parents=True, exist_ok=True)
        prior = target.read_text(encoding='utf-8') if target.exists() else None
        target.write_text(json.dumps(n, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        d = sitelib.Data(today)
        files = sitelib.write_all(d)
    except SystemExit:
        for m in made:
            m.unlink(missing_ok=True)
        if target and not dry:
            if prior is None:
                target.unlink(missing_ok=True)
            else:
                target.write_text(prior, encoding='utf-8')
        raise
    url = f'/news/{n["date"]}-{n["slug"]}.html' if kind == 'news' else f'/guide/{n["slug"]}.html'
    print(f'{kind} 생성 완료: {url} (전체 파일 {len(files)}개 갱신).')
    print('푸시는 하지 않았습니다. 사장님 승인 뒤 게시 담당이 git add/commit/push 하세요.')


if __name__ == '__main__':
    main(sys.argv[1:])
