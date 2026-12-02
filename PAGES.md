# GitHub Pages에서 실행

설치나 ZIP 다운로드 없이 브라우저에서 기본 앱을 실행할 수 있습니다.

예정 주소: <https://dreamerghost77.github.io/Capture-the-GAP_Core-Computing-Final-Project/>

## 처음 한 번 설정

1. 저장소의 **Settings → Pages**를 엽니다.
2. **Build and deployment → Source**에서 **GitHub Actions**를 선택합니다.
3. **Actions → GitHub Pages → Run workflow → Run workflow**를 누릅니다. 첫 배포가 실패한 기록이 있다면 해당 실행의 **Re-run jobs**를 눌러도 됩니다.
4. `deploy` 작업이 초록색으로 완료되면 위 주소로 접속합니다.

이후 `main`에 푸시하면 `.github/workflows/pages.yml`이 테스트·빌드·배포를 자동 실행합니다. 워크플로가 성공하기 전에는 사이트가 아직 열리지 않을 수 있습니다.

## 제공 기능

- 전체 8,654개 강좌 검색·선택과 주간 시간표
- 수업 시간 수정·실습반 선택과 점심·저녁·개인 일정 반복 등록·수정·삭제
- 강의·개인 일정의 겹침 확인, 20분 초과 공강만 표시
- 공통 건물 선택·평가·중요도 저장, 모든 공강에 재사용
- 세분화한 9가지 공강 목적, 이동·체류시간·도착시각을 고려한 추천
- 하나의 공강을 목적별 사용 시간(분)을 입력해 2~8개 구간으로 분할, 구간별 목적과 전체 동선 추천
- 실제 건물 윤곽·도로·보행로·녹지를 유지한 경로 지도, 캠퍼스 전체/동선 확대 전환
- 브라우저 자동 저장 및 JSON 내보내기·가져오기

서버의 Python 실행과 SQLite는 Pages에서 사용하지 않습니다. 공개 원본으로 빌드한 그래프에서 Web Worker가 다익스트라 경로와 추천을 계산합니다. 기존 Python 버전과 실제 강좌·시간표·목적별 추천 순위·시간·점수를 비교하는 검증을 포함합니다. 개인 시간표와 평가는 브라우저 밖으로 전송하지 않습니다.

네이버 API 연결·서버 관측자료 수정 등 고급 기능은 로컬 Python 앱에서 사용합니다. Pages 화면에는 실행할 수 없는 고급 편집 링크를 표시하지 않습니다. 초기 공개 자료를 읽는 데 잠시 걸릴 수 있으며 외부 CDN이나 별도 API 서버는 필요 없습니다.

로컬 앱에서 설정을 옮기려면 ‘설정 내보내기’로 저장한 JSON을 Pages의 ‘설정 가져오기’로 읽으세요. 서로 다른 사이트 주소의 브라우저 저장소는 자동으로 공유되지 않습니다.

## 빌드와 검증

```bash
python3 build_pages.py --output _site
python3 -m http.server 8766 --directory _site
```

생성된 `_site`만 배포합니다. 개인 SQLite·가상환경·비밀 설정은 포함하지 않으며, 출력 폴더에 관계없는 파일이 있으면 빌드를 거부합니다. 원본·라이선스 설명은 사이트의 `SOURCES.md`와 저장소의 `data/campus_sources/`에 보존됩니다. 지도·시설 기본값은 기존 앱과 같은 추정 모델이며 실측값을 뜻하지 않습니다.

`python3 -m unittest test_pages -q`는 Python/브라우저 엔진의 결과를 비교합니다. Playwright·Chromium이 있는 환경에서는 `python3 tests/browser_pages.py`로 GitHub 프로젝트 경로 아래의 정적 GET 요청만 사용해 전체 흐름을 검사합니다. `/settings` 대신 `?view=settings`를 사용해 Pages에서도 설정 페이지를 새로고침할 수 있습니다.
