# daejeon-uhsang.github.io (루트 사이트)

대문(/), 소식(/news/), 안내글(/guide/), Q&A(/qa/). 메뉴판(/menu/)은 별도 저장소(daejeon-uhsang/menu)라 여기서 건드리지 않는다.

- 값의 원본: 메뉴 저장소의 seo/store.json·faq.json·guides.json·menu.json (읽기만, 위치 DAEJEON_MENU_SRC, 기본 ~/Downloads/3). 없으면 빌드 실패.
- 다시 만들기: `python3 _tools/build.py`
- 소식·안내글 1건 추가(승인본 JSON): `python3 _tools/news_build.py <승인본.json> [--dry-run]`, 삭제 `--remove news:<날짜-슬러그>|guide:<슬러그>`. 생성만 하고 git push는 하지 않는다.
- 시험: `python3 -m unittest discover -s _tests -v`
- `_tools/ _data/ _tests/` 는 밑줄로 시작해 GitHub Pages(Jekyll)가 게시하지 않는다(추정: 기존처럼 Jekyll 기본 설정일 때).
- 네이버 소유확인 파일·메타는 유지한다(naver80e3….html, index.html 메타).
