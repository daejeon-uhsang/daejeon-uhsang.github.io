#!/usr/bin/env python3
"""승인본 소식·안내글 JSON 1건 → html·목록·대문·sitemap·llms.txt 갱신 (뼈대).

사용:
  python3 _tools/news_build.py <승인본.json> [--dry-run] [--today YYYY-MM-DD]
  python3 _tools/news_build.py --remove news:<날짜-슬러그>     (안내글은 guide:<슬러그>)

JSON 의 "kind": "news"(기본) 또는 "guide".
 news : slug, date, category(주류 입고·신메뉴·뭉티기 입고·시즌 안내), title(5~40자), body, photos[], instagram_url, menu_ids[], decision
 guide: slug, date, title(5~60자), keyword(노릴 검색어), description(선택 30~160자), body, photos[], menu_ids[], decision, modified(선택)
 가격 표기: {메뉴명}=병·잔·소/중 구분 포함 전체 가격 문자열(예 '중 45,000'), 숫자만 필요하면 문장을 맞춰 쓴다.
 공통: photos 는 실사진 로컬 경로(최대 5장, 1080px WebP로 변환), decision 은 사장님 승인 결정 번호(필수),
       본문의 {메뉴명}은 menu.json 가격으로 치환, '## 제목' 줄은 소제목, 빈 줄은 문단 나눔. 금지어가 있으면 실패.
안전장치: 생성만 한다. git push·배포는 하지 않는다(게시 담당이 승인 뒤 직접). 실패하면 이번에 만든 파일을 되돌린다.
"""
import json, pathlib, re, shutil, sys, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import sitelib
from sitelib import ROOT, die


TOUCHED = ['_data/news', '_data/guides', 'news', 'guide', 'qa', 'index.html', 'sitemap.xml', 'sitemap-root.xml', 'llms.txt', 'robots.txt', 'llms-full.txt', 'privacy.html']


def snapshot(tmp):
    for t in TOUCHED:
        src = ROOT / t
        if src.is_dir():
            shutil.copytree(src, tmp / t)
        elif src.is_file():
            (tmp / t).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, tmp / t)


def restore(tmp):
    for t in TOUCHED:
        dst = ROOT / t
        if dst.is_dir():
            shutil.rmtree(dst)
        elif dst.is_file():
            dst.unlink()
        if (tmp / t).exists():
            if (tmp / t).is_dir():
                shutil.copytree(tmp / t, dst)
            else:
                shutil.copy2(tmp / t, dst)


def photo_name(kind, n, i):
    return f'{n["date"]}-{n["slug"]}-{i}.webp' if kind == 'news' else f'{n["slug"]}-{i}.webp'


def convert_photos(n, kind):
    """실사진 → 1080px 이하 WebP, /<kind>/img/ 아래. 이미 사이트 경로면 그대로. (slug·날짜 검증을 마친 뒤에만 호출)"""
    out = []
    pre = f'/{kind}/img/'
    for i, ph in enumerate(n['photos'], 1):
        if not isinstance(ph, str):
            die('photos 는 문자열 경로')
        if ph.startswith(pre):
            out.append(ph); continue
        src = pathlib.Path(ph).expanduser()
        if not src.is_file():
            die(f'사진 파일 없음: {ph}')
        try:
            from PIL import Image
        except ImportError:
            die('Pillow가 필요합니다 (pip install Pillow)')
        imgdir = (ROOT / kind / 'img').resolve()
        dst = (imgdir / photo_name(kind, n, i)).resolve()
        if imgdir not in dst.parents:
            die('사진 저장 경로 오류')
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            im = Image.open(src).convert('RGB')
        except Exception as ex:
            die(f'사진을 읽을 수 없음: {ph} ({ex})')
        if im.width > 1080:
            im = im.resize((1080, round(im.height * 1080 / im.width)))
        im.save(dst, 'WEBP', quality=80)
        out.append(pre + dst.name)
    return out


def data_path(kind, n):
    base = ROOT / '_data' / ('news' if kind == 'news' else 'guides')
    return base / (f'{n["date"]}-{n["slug"]}.json' if kind == 'news' else f'{n["slug"]}.json')


KEY_RE = {'news': r'\d{4}-\d{2}-\d{2}-[a-z0-9][a-z0-9-]*', 'guide': r'[a-z0-9][a-z0-9-]*'}


def guarded(fn, today):
    """스냅샷 → 실행 → 어떤 예외든 전부 되돌림."""
    tmp = pathlib.Path(tempfile.mkdtemp())
    try:
        snapshot(tmp)
        try:
            return fn()
        except BaseException:
            restore(tmp)
            raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv):
    today = argv[argv.index('--today') + 1] if '--today' in argv else None
    dry = '--dry-run' in argv
    if argv[:1] == ['--remove']:
        if len(argv) < 2:
            die('--remove news:<날짜-슬러그> 또는 guide:<슬러그>')
        kind, _, key = argv[1].partition(':')
        if kind not in KEY_RE or not re.fullmatch(KEY_RE[kind], key):
            die('--remove news:<날짜-슬러그> 또는 guide:<슬러그> (형식 오류)')
        folder = (ROOT / '_data' / ('news' if kind == 'news' else 'guides')).resolve()
        p = (folder / f'{key}.json').resolve()
        if p.parent != folder or not p.is_file():
            die(f'{argv[1]} 이(가) 없습니다')
        if dry:
            print('시험 통과(dry-run): 삭제하지 않았습니다.')
            return

        def do():
            p.unlink()
            sitelib.write_all(sitelib.Data(today))
        guarded(do, today)
        print(f'{argv[1]} 삭제, 목록·sitemap 재생성. 푸시는 하지 않았습니다.')
        return
    srcs = [a for i, a in enumerate(argv) if not a.startswith('--') and (i == 0 or argv[i - 1] != '--today')]
    if len(srcs) != 1:
        die('사용: news_build.py <승인본.json> [--dry-run]')
    try:
        n = json.loads(pathlib.Path(srcs[0]).expanduser().read_text(encoding='utf-8'))
    except (OSError, ValueError) as ex:
        die(f'승인본을 읽을 수 없음: {ex}')
    if not isinstance(n, dict):
        die('승인본은 JSON 객체')
    kind = n.pop('kind', 'news')
    if kind not in ('news', 'guide'):
        die('kind 는 news 또는 guide')
    check = sitelib.validate_news if kind == 'news' else sitelib.validate_guide
    d0 = sitelib.Data(today)
    # 1단계: 기본 검증(사진 쓰기 전). 사진은 형식만 보고 파일 존재는 변환 뒤에 확인
    probe = dict(n)
    probe['photos'] = [f'/{kind}/img/x.webp' for _ in (n.get('photos') or [])] if isinstance(n.get('photos'), list) else n.get('photos')
    item = check(d0, probe, '승인본', check_files=False)
    if dry:
        lst = d0.news if kind == 'news' else d0.guides
        lst.append(item)
        lst.sort(key=lambda x: (x.get('modified', x['date']), x['slug']), reverse=True)
        sitelib.render_all(d0)
        print('시험 통과(dry-run): 파일을 쓰지 않았습니다.')
        return

    def do():
        n['photos'] = convert_photos(n, kind)
        check(d0, n, '승인본')
        target = data_path(kind, n)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(n, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        return sitelib.write_all(sitelib.Data(today))
    files = guarded(do, today)
    url = f'/news/{n["date"]}-{n["slug"]}.html' if kind == 'news' else f'/guide/{n["slug"]}.html'
    print(f'{kind} 생성 완료: {url} (전체 파일 {len(files)}개 갱신).')
    print('푸시는 하지 않았습니다. 사장님 승인 뒤 게시 담당이 git add/commit/push 하세요.')


if __name__ == '__main__':
    main(sys.argv[1:])
