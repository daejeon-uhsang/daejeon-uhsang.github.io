#!/usr/bin/env python3
"""루트 사이트 전체 생성: python3 _tools/build.py [--today YYYY-MM-DD]
store.json·faq.json·menu.json·_data 를 읽어 index.html, qa/, news/, sitemap, llms.txt, robots.txt 를 만든다.
푸시·배포는 하지 않는다."""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import sitelib

if __name__ == '__main__':
    today = sys.argv[sys.argv.index('--today') + 1] if '--today' in sys.argv else None
    d = sitelib.Data(today)
    out = sitelib.write_all(d)
    print(f'생성 {len(out)}개 (소식 {len(d.news)}건, Q&A {len(d.faq)}문항)')
