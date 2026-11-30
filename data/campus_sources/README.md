# 관악캠퍼스 지리정보 원본과 오프라인 재사용

2026-11-29에 공개 GitHub 저장소에 보존된 **실제 지리 스냅샷**을 수집했다.
서울대·OSM 서버 직접 조회는 현재 클라우드의 도메인 정책으로 차단되어 있어,
이미 공개된 별도의 데이터 출처에서 고정 버전을 내려받았다.

## 수집 파일

| 파일 | 내용 |
| --- | --- |
| `snu_ieum_20261031.json` | 고정 커밋에서 내려받은 원본 바이트 그대로 |
| `acquisition.json` | 다운로드 URL·시각·커밋·SHA-256·바이트 수 |
| `gwanak_snapshot.json` | 앱용 장소 및 참고 지도 도형, 출처 정보 |
| `snu_ieum_shared.json`, `snu_ieum_gece-spaces.json` | 같은 고정 커밋에서 추가 수집한 공식 시설 안내 사실 기록 |
| `candidate_acquisition.json` | 추가 원본의 다운로드 URL·시각·커밋·SHA-256·바이트 수 |
| `gwanak_candidates.json`, `gwanak_candidates.csv` | 건물 284개와 세부 공간 70개 전체의 후보 포함/제외 근거 |
| `gwanak_candidates_selected.csv`, `gwanak_candidates.md` | 포함 후보 156개만 모은 CSV 및 종류별 전체 목록 |

원본: [sesepark/snu-ieum campus-draft.json](https://github.com/sesepark/snu-ieum/blob/e5574b4d5a9dc9b99f7ce216b65fbfcc0b319340/data/campus/campus-draft.json)

상류 설명: [원본 README](https://github.com/sesepark/snu-ieum/blob/e5574b4d5a9dc9b99f7ce216b65fbfcc0b319340/data/campus/README.md)

SHA-256: `3d8d3865c418006f0670743d24212e9c49c7856528240236712be57aa5850948`

상류 최초 취득 시각은 `2026-10-26T16:28:15.666Z`(한국 시간 2026-10-27),
공간 스냅샷 생성 시각은 `2026-10-31T09:24:37.471087Z`이다.
우리 프로젝트의 실제 다운로드 시각은 `acquisition.json`에 별도로 기록했다.
상류의 `lastVerifiedAt` 표시는 이 프로젝트가 현장 검증했다는 뜻이 아니다.

## 포함 범위와 해석

- 건물 284개: 윤곽이 있는 건물 259개, 점 위치만 있는 건물 25개.
- 공식 지도 점 좌표 137개, 윤곽에서 계산한 대표점 147개. 대표점은 출입구나 호실 위치가 아니다.
- 지도 도형 997개: 보행로 681개, 도로 276개, 녹지 40개.
- 관정도서관·중앙도서관·법학도서관이 포함된다. 상류에서 건물번호와 연결되지 않은 도서관의 번호를 추정하지 않는다.
- 상류 공개 상태는 `prototype`, 공식 전수 여부는 `false`이다. 위치·윤곽의 연결 중 일부는 후보 매칭이며 이를 독립 검증 완료로 올리지 않는다.
- 도형에서 출입·보행 방향·공유 노드 ID가 빠져 있으므로 원본은 참고 지도 데이터로 저장한다. 자동 추천은 별도 메모리 그래프에서 모델 가정과 제한된 건물 접근선을 명시하여 사용한다. 이를 확인된 도보 간선으로 데이터베이스에 기록하지 않는다. [모델 설명](../../CAMPUS.md#계산-방식)을 참고한다.
- 운영시간·혼잡도·시설 점수·권한은 미입력으로 유지하며, 이러한 미입력을 후보 제외 기준으로 사용하지 않는다. 컴퓨터공학부 과방의 과거 문서 위치는 추가했으며, 대부분 학과의 과방·음료 카페·동아리별 동아리방의 구체 위치는 미확보다.

건물과 추가 세부 공간 총 354개 기록을 모두 검토해 후보 156개를 추출했다. 건물 대표점에 연결된 후보 113개와 실내 좌표 미확인 후보 43개를 모두 보존한다. 교육 건물은 건물 단위의 잠재 학습 후보이며 내부 빈 강의실·좌석을 확인했다는 뜻이 아니다. 건물과 내부 공간의 중첩이 있어 후보 수를 독립 시설 수로 해석하지 않는다. 제외·보류 198개에도 시설 용도에 따른 사유를 남겼으며, 운영시간과 이용 권한 때문에 제외한 항목은 없다.

## 추가 학생 공간 출처

- `student_rooms.json`: 컴퓨터공학부 과방 1개와 사회과학대학 학생자치공간 24호실의 위치 사실·인용·원본 해시.
- `student_room_sources/`: Bacchus 공개 운영문서·2018년 공지, 학생 가이드, 2025년 사회대 공간조정세칙 PDF/JSON의 고정본.
- `department_room_coverage.json`, `.csv`: 기존 XLS의 학사 강좌 개설단위 99개에 대한 조사대장. 학교 전체 학과의 공식 명단이나 관악캠퍼스 전용 명단은 아니다.
- [과방 조사 결과](department_rooms.md): 과거 위치와 현재 위치 검증, 학생자치공간과 개별 학과 배정을 구분한다.

학생 가이드 HowToSNUCSE는 CC BY-SA 4.0이며 저자·원본 커밋을 보존한다. 다른 공개 학생 운영문서·규정의 별도 라이선스를 추정하지 않는다. 캠퍼스 지리정보의 ODbL과 별개의 출처로 취급한다.

## 출처와 라이선스

OSM 부분: **© OpenStreetMap contributors**, **ODbL 1.0**.
[저작권·출처](https://www.openstreetmap.org/copyright)와
[라이선스](https://opendatacommons.org/licenses/odbl/1-0/)를 참고한다.
파생 지리 데이터 재사용 시 원본의 출처·라이선스 정보를 유지한다.

서울대 공식 지도 부분: 서울대학교 캠퍼스맵의 건물명·번호·좌표 최소 사실이다.
상류는 해당 부분을 `metadata-only`, 원자료 재배포 허가 미확인으로 표시한다.
이 저장소가 서울대 지도 원문·사진·타일에 대한 별도 권리를 부여하지 않는다.
개별 source 기록은 원본과 변환 metadata에 보존한다.

## 재사용

`python app.py`로 빈 캠퍼스 DB를 열면 저장된 변환본을 자동 등록한다.
다시 다운로드할 필요가 없다. 이미 사용 중인 DB에는 다음 명령으로 누락된
기록만 추가할 수 있으며 같은 ID의 개인 수정은 보존한다.

```bash
python import_campus_snapshot.py --input data/campus_sources/snu_ieum_20261031.json \
  --output data/campus_sources/gwanak_snapshot.json --db data/campus_local.sqlite3
```

원본 태그가 있는 보행 그래프를 추가하려면 `overpass-api.de` 접근 허용 후
`python import_campus_osm.py --download --db data/campus_local.sqlite3`를 사용한다.
OpenStreetMap 원본도 최초 다운로드 후 보존하여 오프라인 재변환할 수 있다.
단위 테스트의 합성 좌표는 이 원본 폴더에 넣지 않는다.

후보 목록은 지리·시설·학생 공간 보존 원본의 SHA-256을 검사한 뒤 오프라인으로 재생성한다.

```bash
python campus_candidates.py
```

앱을 다시 시작하면 분류와 후보 목록이 반영된다. 기존 장소의 사용자 이름·좌표·점수는 유지한다.
