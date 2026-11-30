# 관악캠퍼스 공강 후보 추출 기록

검토 354건 중 후보 156건, 제외·보류 198건.

공개 스냅샷의 건물 284개 및 공식시설 사실 45개, 학생 공간 문서 기록 25개 검토; 학교 전체 시설 전수조사 아님

후보 목록은 추천 순위가 아닙니다. 운영 시간·권한으로 후보를 제외하지 않았습니다. 건물 단위 후보는 실제 세부 휴게실이나 빈 강의실을 확정하지 않습니다. 좌표 없는 실내 시설은 건물 평균점을 복사하지 않았습니다. 인터넷카페는 음료 카페로 분류하지 않습니다. 과방은 자료 시점을 표시하며 과거 문서의 기재 위치를 현재 위치 확인으로 간주하지 않습니다. 학생자치공간의 학과별 배정이 미확인인 경우 특정 학과 과방으로 분류하지 않습니다.

모든 검토 기록을 JSON/CSV에 남겼으며, 제외된 항목에도 이유와 출처가 있습니다.

| 종류 | 후보 수 |
|---|---:|
| 문화·전시 공간 | 11 |
| 과방 | 1 |
| 도서관 | 3 |
| 야외 공간 | 3 |
| 식당 | 5 |
| 체육 공간 | 4 |
| 학생·교류 공간 | 28 |
| 학습 건물 | 89 |
| 학습·작업 공간 | 12 |

재생성: `python campus_candidates.py` (저장된 최소 시설 사실과 고정 원본 사용).
원본 저장소 재대조: `python campus_candidates.py --source-root /path/to/snu-ieum`.

실제 세부 공간에는 신양학술정보관 정보화 열람실·PC실습실·자유열람실·그룹스터디실, 엔지니어하우스 강의실, 글로벌공학교육센터의 세미나실·스튜디오 등이 포함됩니다. 건물과 세부 공간은 계층적으로 겹치므로 후보 수는 서로 독립적인 시설 총수가 아닙니다.

© OpenStreetMap contributors · ODbL-1.0 (건물 지리정보). 서울대학교 공식 시설 최소 사실과 SNU Ieum 공개 스냅샷 출처는 항목별로 보존했습니다.

## 포함 후보 전체 목록

아래 156건이 현재 후보입니다. 이름을 누르면 해당 시설 사실의 출처를 확인할 수 있습니다. 건물번호가 원본에서 확인되지 않은 경우 빈 번호를 추정해 채우지 않았습니다. 세부 공간의 모건물 번호는 부모 건물과의 연결이며 실내 좌표를 의미하지 않습니다.

후보만 담은 CSV: [gwanak_candidates_selected.csv](gwanak_candidates_selected.csv). 제외·보류 사유를 포함한 전체 감사 CSV: [gwanak_candidates.csv](gwanak_candidates.csv).

### 도서관 (3건)

| 시설 이름 | 건물·호실 | 범위 | 후보 이용 목적·자료 시점 |
|---|---|---|---|
| [관정도서관](https://www.openstreetmap.org/way/329398175) | 미확인 | 건물 | 집중 공부 · 노트북 작업 · 휴식 |
| [법학도서관 (국산도서관, 서암관)](https://www.openstreetmap.org/way/238935744) | 미확인 | 건물 | 집중 공부 · 노트북 작업 · 휴식 |
| [중앙도서관](https://www.openstreetmap.org/way/148286730) | 미확인 | 건물 | 집중 공부 · 노트북 작업 · 휴식 |

### 학습 건물 (89건)

| 시설 이름 | 건물·호실 | 범위 | 후보 이용 목적·자료 시점 |
|---|---|---|---|
| [LG경영관(경영연구관및산학협동관)](https://map.snu.ac.kr/web/main.action) | 59 | 건물 | 집중 공부 · 노트북 작업 |
| [SK경영관](https://map.snu.ac.kr/web/main.action) | 58 | 건물 | 집중 공부 · 노트북 작업 |
| [공학관1](https://map.snu.ac.kr/web/main.action) | 30 | 건물 | 집중 공부 · 노트북 작업 |
| [공학관2](https://map.snu.ac.kr/web/main.action) | 31 | 건물 | 집중 공부 · 노트북 작업 |
| [공학관3](https://map.snu.ac.kr/web/main.action) | 32 | 건물 | 집중 공부 · 노트북 작업 |
| [공학관4](https://map.snu.ac.kr/web/main.action) | 33 | 건물 | 집중 공부 · 노트북 작업 |
| [공학관5](https://map.snu.ac.kr/web/main.action) | 34 | 건물 | 집중 공부 · 노트북 작업 |
| [공학관6](https://map.snu.ac.kr/web/main.action) | 35 | 건물 | 집중 공부 · 노트북 작업 |
| [공학관7](https://map.snu.ac.kr/web/main.action) | 36 | 건물 | 집중 공부 · 노트북 작업 |
| [공학관8](https://map.snu.ac.kr/web/main.action) | 37 | 건물 | 집중 공부 · 노트북 작업 |
| [과학교육관](https://map.snu.ac.kr/web/main.action) | 13 | 건물 | 집중 공부 · 노트북 작업 |
| [관악 223동[우석경제관]](https://map.snu.ac.kr/web/main.action) | 223 | 건물 | 집중 공부 · 노트북 작업 |
| [관악 300동[유회진 학술정보관]](https://map.snu.ac.kr/web/main.action) | 300 | 건물 | 집중 공부 · 노트북 작업 |
| [관악 43-2동[데이터사이언스대학원 및 공과대학 강의동 2]](https://map.snu.ac.kr/web/main.action) | 43-2 | 건물 | 집중 공부 · 노트북 작업 |
| [관악 56-1동[김철수물리관]](https://map.snu.ac.kr/web/main.action) | 56-1 | 건물 | 집중 공부 · 노트북 작업 |
| [교수학습개발센터 및 기초교육원](https://www.openstreetmap.org/way/193893591) | 미확인 | 건물 | 집중 공부 · 노트북 작업 |
| [교육관연결동(10동-11동)](https://map.snu.ac.kr/web/main.action) | 252 | 건물 | 집중 공부 · 노트북 작업 |
| [국제대학원](https://map.snu.ac.kr/web/main.action) | 140 | 건물 | 집중 공부 · 노트북 작업 |
| [국제대학원2](https://map.snu.ac.kr/web/main.action) | 140-1 | 건물 | 집중 공부 · 노트북 작업 |
| [글로벌공학교육센터](https://map.snu.ac.kr/web/main.action) | 38 | 건물 | 집중 공부 · 노트북 작업 |
| [농업생명과학대학](https://map.snu.ac.kr/web/main.action) | 200 | 건물 | 집중 공부 · 노트북 작업 |
| [농업생명과학대학환경관](https://map.snu.ac.kr/web/main.action) | 201 | 건물 | 집중 공부 · 노트북 작업 |
| [데이터사이언스대학원 및 공과대학 강의동 1](https://map.snu.ac.kr/web/main.action) | 43 | 건물 | 집중 공부 · 노트북 작업 |
| [두산인문관](https://map.snu.ac.kr/web/main.action) | 8 | 건물 | 집중 공부 · 노트북 작업 |
| [롯데국제교육관](https://map.snu.ac.kr/web/main.action) | 152-1 | 건물 | 집중 공부 · 노트북 작업 |
| [미대교양실습동](https://map.snu.ac.kr/web/main.action) | 52-1 | 건물 | 집중 공부 · 노트북 작업 |
| [미술대학](https://www.openstreetmap.org/way/439693760) | 미확인 | 건물 | 집중 공부 · 노트북 작업 |
| [반도체공동연구소 교육관](https://www.openstreetmap.org/way/439704946) | 미확인 | 건물 | 집중 공부 · 노트북 작업 |
| [법학강의동](https://map.snu.ac.kr/web/main.action) | 15-1 | 건물 | 집중 공부 · 노트북 작업 |
| [법학관1](https://map.snu.ac.kr/web/main.action) | 15 | 건물 | 집중 공부 · 노트북 작업 |
| [법학관2](https://map.snu.ac.kr/web/main.action) | 17 | 건물 | 집중 공부 · 노트북 작업 |
| [보건대학원](https://map.snu.ac.kr/web/main.action) | 221 | 건물 | 집중 공부 · 노트북 작업 |
| [사범관1](https://map.snu.ac.kr/web/main.action) | 9 | 건물 | 집중 공부 · 노트북 작업 |
| [사범관2](https://map.snu.ac.kr/web/main.action) | 10 | 건물 | 집중 공부 · 노트북 작업 |
| [사범관3](https://map.snu.ac.kr/web/main.action) | 11 | 건물 | 집중 공부 · 노트북 작업 |
| [사범교육협력센터](https://map.snu.ac.kr/web/main.action) | 12 | 건물 | 집중 공부 · 노트북 작업 |
| [사범대교육정보관](https://map.snu.ac.kr/web/main.action) | 10-1 | 건물 | 집중 공부 · 노트북 작업 |
| [사회과학관](https://map.snu.ac.kr/web/main.action) | 16 | 건물 | 집중 공부 · 노트북 작업 |
| [생활과학대학](https://map.snu.ac.kr/web/main.action) | 222 | 건물 | 집중 공부 · 노트북 작업 |
| [수의과대학](https://map.snu.ac.kr/web/main.action) | 85 | 건물 | 집중 공부 · 노트북 작업 |
| [신양인문학술정보관](https://map.snu.ac.kr/web/main.action) | 4 | 건물 | 집중 공부 · 노트북 작업 |
| [신양학술정보관](https://map.snu.ac.kr/web/main.action) | 44-1 | 건물 | 집중 공부 · 노트북 작업 |
| [신양학술정보관Ⅲ](https://map.snu.ac.kr/web/main.action) | 16-1 | 건물 | 집중 공부 · 노트북 작업 |
| [약학관1](https://map.snu.ac.kr/web/main.action) | 21 | 건물 | 집중 공부 · 노트북 작업 |
| [약학관2](https://map.snu.ac.kr/web/main.action) | 29 | 건물 | 집중 공부 · 노트북 작업 |
| [약학관3](https://map.snu.ac.kr/web/main.action) | 20 | 건물 | 집중 공부 · 노트북 작업 |
| [약학관4](https://map.snu.ac.kr/web/main.action) | 141 | 건물 | 집중 공부 · 노트북 작업 |
| [약학관5](https://map.snu.ac.kr/web/main.action) | 142 | 건물 | 집중 공부 · 노트북 작업 |
| [언어교육원](https://www.openstreetmap.org/way/430291669) | 미확인 | 건물 | 집중 공부 · 노트북 작업 |
| [언어교육원 CJ어학관](https://www.openstreetmap.org/way/430291668) | 미확인 | 건물 | 집중 공부 · 노트북 작업 |
| [엔지니어하우스](https://map.snu.ac.kr/web/main.action) | 310 | 건물 | 집중 공부 · 노트북 작업 |
| [예술관](https://www.openstreetmap.org/way/386890380) | 미확인 | 건물 | 집중 공부 · 노트북 작업 |
| [예술관(미대)1](https://map.snu.ac.kr/web/main.action) | 50 | 건물 | 집중 공부 · 노트북 작업 |
| [예술관(미대)2](https://map.snu.ac.kr/web/main.action) | 51 | 건물 | 집중 공부 · 노트북 작업 |
| [예술관(미대)3](https://map.snu.ac.kr/web/main.action) | 52 | 건물 | 집중 공부 · 노트북 작업 |
| [예술관(음대)1](https://map.snu.ac.kr/web/main.action) | 53 | 건물 | 집중 공부 · 노트북 작업 |
| [예술관(음대)2](https://map.snu.ac.kr/web/main.action) | 54 | 건물 | 집중 공부 · 노트북 작업 |
| [예술관(음대)3](https://map.snu.ac.kr/web/main.action) | 55 | 건물 | 집중 공부 · 노트북 작업 |
| [이공계멀티미디어강의동](https://map.snu.ac.kr/web/main.action) | 43-1 | 건물 | 집중 공부 · 노트북 작업 |
| [인문관1](https://map.snu.ac.kr/web/main.action) | 1 | 건물 | 집중 공부 · 노트북 작업 |
| [인문관2](https://map.snu.ac.kr/web/main.action) | 2 | 건물 | 집중 공부 · 노트북 작업 |
| [인문관3](https://map.snu.ac.kr/web/main.action) | 3 | 건물 | 집중 공부 · 노트북 작업 |
| [인문관4](https://map.snu.ac.kr/web/main.action) | 5 | 건물 | 집중 공부 · 노트북 작업 |
| [인문관5](https://map.snu.ac.kr/web/main.action) | 6 | 건물 | 집중 공부 · 노트북 작업 |
| [인문관6](https://map.snu.ac.kr/web/main.action) | 7 | 건물 | 집중 공부 · 노트북 작업 |
| [인문관7](https://map.snu.ac.kr/web/main.action) | 14 | 건물 | 집중 공부 · 노트북 작업 |
| [인문사회계멀티미디어강의동](https://map.snu.ac.kr/web/main.action) | 83 | 건물 | 집중 공부 · 노트북 작업 |
| [자연과학관1](https://map.snu.ac.kr/web/main.action) | 18 | 건물 | 집중 공부 · 노트북 작업 |
| [자연과학관10](https://map.snu.ac.kr/web/main.action) | 56 | 건물 | 집중 공부 · 노트북 작업 |
| [자연과학관2](https://map.snu.ac.kr/web/main.action) | 19 | 건물 | 집중 공부 · 노트북 작업 |
| [자연과학관4](https://map.snu.ac.kr/web/main.action) | 22 | 건물 | 집중 공부 · 노트북 작업 |
| [자연과학관5](https://map.snu.ac.kr/web/main.action) | 23 | 건물 | 집중 공부 · 노트북 작업 |
| [자연과학관6](https://map.snu.ac.kr/web/main.action) | 24 | 건물 | 집중 공부 · 노트북 작업 |
| [자연과학관7](https://map.snu.ac.kr/web/main.action) | 25 | 건물 | 집중 공부 · 노트북 작업 |
| [자연과학관8](https://map.snu.ac.kr/web/main.action) | 26 | 건물 | 집중 공부 · 노트북 작업 |
| [자연과학관9](https://map.snu.ac.kr/web/main.action) | 27 | 건물 | 집중 공부 · 노트북 작업 |
| [자연과학대학](https://www.openstreetmap.org/way/179742153) | 미확인 | 건물 | 집중 공부 · 노트북 작업 |
| [자연과학대학](https://www.openstreetmap.org/way/297047750) | 미확인 | 건물 | 집중 공부 · 노트북 작업 |
| [자연과학대학](https://www.openstreetmap.org/way/329398248) | 미확인 | 건물 | 집중 공부 · 노트북 작업 |
| [자연과학대학 (502)](https://www.openstreetmap.org/way/179742150) | 미확인 | 건물 | 집중 공부 · 노트북 작업 |
| [자연대강의및실험연구동](https://map.snu.ac.kr/web/main.action) | 25-1 | 건물 | 집중 공부 · 노트북 작업 |
| [제1공학관](https://map.snu.ac.kr/web/main.action) | 301 | 건물 | 집중 공부 · 노트북 작업 |
| [제2공학관](https://map.snu.ac.kr/web/main.action) | 302 | 건물 | 집중 공부 · 노트북 작업 |
| [종합교육연구동](https://map.snu.ac.kr/web/main.action) | 220 | 건물 | 집중 공부 · 노트북 작업 |
| [치의학대학원 첨단교육연구복합단지](https://map.snu.ac.kr/web/main.action) | 86 | 건물 | 집중 공부 · 노트북 작업 |
| [해동학술문화관](https://map.snu.ac.kr/web/main.action) | 32-1 | 건물 | 집중 공부 · 노트북 작업 |
| [행정대학원](https://map.snu.ac.kr/web/main.action) | 57-1 | 건물 | 집중 공부 · 노트북 작업 |
| [행정대학원](https://map.snu.ac.kr/web/main.action) | 57 | 건물 | 집중 공부 · 노트북 작업 |
| [환경대학원](https://map.snu.ac.kr/web/main.action) | 82 | 건물 | 집중 공부 · 노트북 작업 |

### 학습·작업 공간 (12건)

| 시설 이름 | 건물·호실 | 범위 | 후보 이용 목적·자료 시점 |
|---|---|---|---|
| [글로벌공학교육센터 다목적세미나실](https://eng.snu.ac.kr/about/support-facilities/GECE) | 38 (모건물) | 세부 공간 | 집중 공부 · 노트북 작업 |
| [글로벌공학교육센터 대중소 세미나실군](https://eng.snu.ac.kr/about/support-facilities/GECE) | 38 (모건물) | 세부 공간 | 집중 공부 · 노트북 작업 |
| [글로벌공학교육센터 스마트강의실](https://eng.snu.ac.kr/about/support-facilities/GECE) | 38 (모건물) | 세부 공간 | 집중 공부 · 노트북 작업 |
| [글로벌공학교육센터 화상강의실군](https://eng.snu.ac.kr/about/support-facilities/GECE) | 38 (모건물) | 세부 공간 | 집중 공부 · 노트북 작업 |
| [신양학술정보관 PC 실습실 1](https://eng.snu.ac.kr/about/support-facilities/sinyang-library) | 44-1 (모건물) | 세부 공간 | 집중 공부 · 노트북 작업 |
| [신양학술정보관 PC 실습실 2](https://eng.snu.ac.kr/about/support-facilities/sinyang-library) | 44-1 (모건물) | 세부 공간 | 집중 공부 · 노트북 작업 |
| [신양학술정보관 그룹 스터디실](https://eng.snu.ac.kr/about/support-facilities/sinyang-library) | 44-1 (모건물) | 세부 공간 | 집중 공부 · 노트북 작업 |
| [신양학술정보관 대형출력실](https://eng.snu.ac.kr/about/support-facilities/sinyang-library) | 44-1 (모건물) | 세부 공간 | 집중 공부 · 노트북 작업 (출력 작업) |
| [신양학술정보관 세미나실](https://eng.snu.ac.kr/about/support-facilities/sinyang-library) | 44-1 (모건물) | 세부 공간 | 집중 공부 · 노트북 작업 |
| [신양학술정보관 자유열람실](https://eng.snu.ac.kr/about/support-facilities/sinyang-library) | 44-1 (모건물) | 세부 공간 | 집중 공부 · 노트북 작업 |
| [신양학술정보관 정보화 열람실](https://eng.snu.ac.kr/about/support-facilities/sinyang-library) | 44-1 (모건물) | 세부 공간 | 집중 공부 · 노트북 작업 |
| [엔지니어하우스 산학강의실](https://eng.snu.ac.kr/about/support-facilities/engineering-house) | 310 (모건물) | 세부 공간 | 집중 공부 · 노트북 작업 |

### 학생·교류 공간 (28건)

| 시설 이름 | 건물·호실 | 범위 | 후보 이용 목적·자료 시점 |
|---|---|---|---|
| [동원생활관](https://map.snu.ac.kr/web/main.action) | 113 | 건물 | 집중 공부 · 노트북 작업 · 휴식 (교류) |
| [두레학생문예관](https://www.openstreetmap.org/way/231168242) | 미확인 | 건물 | 집중 공부 · 노트북 작업 · 휴식 (교류) |
| [사회과학대학 학생자치공간 (16-1동 311-1호)](https://github.com/univstudentgovernance/SNUTESTING/blob/cbb15cb7415e2dcef03c304c66001e8a1448182b/assets/original-documents/%EC%84%9C%EC%9A%B8%EB%8C%80%ED%95%99%EA%B5%90%20%EC%82%AC%ED%9A%8C%EA%B3%BC%ED%95%99%EB%8C%80%ED%95%99%20%EA%B3%B5%EA%B0%84%EC%A1%B0%EC%A0%95%EC%84%B8%EC%B9%99%20%282025.%2005.%2001.%20%EC%A0%9C%EC%A0%95%29.pdf) | 16-1동 311-1호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2025-05-01 · 현재 위치/배정 미검증 |
| [사회과학대학 학생자치공간 (16-1동 311-2호)](https://github.com/univstudentgovernance/SNUTESTING/blob/cbb15cb7415e2dcef03c304c66001e8a1448182b/assets/original-documents/%EC%84%9C%EC%9A%B8%EB%8C%80%ED%95%99%EA%B5%90%20%EC%82%AC%ED%9A%8C%EA%B3%BC%ED%95%99%EB%8C%80%ED%95%99%20%EA%B3%B5%EA%B0%84%EC%A1%B0%EC%A0%95%EC%84%B8%EC%B9%99%20%282025.%2005.%2001.%20%EC%A0%9C%EC%A0%95%29.pdf) | 16-1동 311-2호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2025-05-01 · 현재 위치/배정 미검증 |
| [사회과학대학 학생자치공간 (16-1동 311-3호)](https://github.com/univstudentgovernance/SNUTESTING/blob/cbb15cb7415e2dcef03c304c66001e8a1448182b/assets/original-documents/%EC%84%9C%EC%9A%B8%EB%8C%80%ED%95%99%EA%B5%90%20%EC%82%AC%ED%9A%8C%EA%B3%BC%ED%95%99%EB%8C%80%ED%95%99%20%EA%B3%B5%EA%B0%84%EC%A1%B0%EC%A0%95%EC%84%B8%EC%B9%99%20%282025.%2005.%2001.%20%EC%A0%9C%EC%A0%95%29.pdf) | 16-1동 311-3호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2025-05-01 · 현재 위치/배정 미검증 |
| [사회과학대학 학생자치공간 (16-1동 311-4호)](https://github.com/univstudentgovernance/SNUTESTING/blob/cbb15cb7415e2dcef03c304c66001e8a1448182b/assets/original-documents/%EC%84%9C%EC%9A%B8%EB%8C%80%ED%95%99%EA%B5%90%20%EC%82%AC%ED%9A%8C%EA%B3%BC%ED%95%99%EB%8C%80%ED%95%99%20%EA%B3%B5%EA%B0%84%EC%A1%B0%EC%A0%95%EC%84%B8%EC%B9%99%20%282025.%2005.%2001.%20%EC%A0%9C%EC%A0%95%29.pdf) | 16-1동 311-4호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2025-05-01 · 현재 위치/배정 미검증 |
| [사회과학대학 학생자치공간 (16-1동 312-1호)](https://github.com/univstudentgovernance/SNUTESTING/blob/cbb15cb7415e2dcef03c304c66001e8a1448182b/assets/original-documents/%EC%84%9C%EC%9A%B8%EB%8C%80%ED%95%99%EA%B5%90%20%EC%82%AC%ED%9A%8C%EA%B3%BC%ED%95%99%EB%8C%80%ED%95%99%20%EA%B3%B5%EA%B0%84%EC%A1%B0%EC%A0%95%EC%84%B8%EC%B9%99%20%282025.%2005.%2001.%20%EC%A0%9C%EC%A0%95%29.pdf) | 16-1동 312-1호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2025-05-01 · 현재 위치/배정 미검증 |
| [사회과학대학 학생자치공간 (16-1동 312-2호)](https://github.com/univstudentgovernance/SNUTESTING/blob/cbb15cb7415e2dcef03c304c66001e8a1448182b/assets/original-documents/%EC%84%9C%EC%9A%B8%EB%8C%80%ED%95%99%EA%B5%90%20%EC%82%AC%ED%9A%8C%EA%B3%BC%ED%95%99%EB%8C%80%ED%95%99%20%EA%B3%B5%EA%B0%84%EC%A1%B0%EC%A0%95%EC%84%B8%EC%B9%99%20%282025.%2005.%2001.%20%EC%A0%9C%EC%A0%95%29.pdf) | 16-1동 312-2호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2025-05-01 · 현재 위치/배정 미검증 |
| [사회과학대학 학생자치공간 (16-1동 312-3호)](https://github.com/univstudentgovernance/SNUTESTING/blob/cbb15cb7415e2dcef03c304c66001e8a1448182b/assets/original-documents/%EC%84%9C%EC%9A%B8%EB%8C%80%ED%95%99%EA%B5%90%20%EC%82%AC%ED%9A%8C%EA%B3%BC%ED%95%99%EB%8C%80%ED%95%99%20%EA%B3%B5%EA%B0%84%EC%A1%B0%EC%A0%95%EC%84%B8%EC%B9%99%20%282025.%2005.%2001.%20%EC%A0%9C%EC%A0%95%29.pdf) | 16-1동 312-3호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2025-05-01 · 현재 위치/배정 미검증 |
| [사회과학대학 학생자치공간 (16-1동 313-1호)](https://github.com/univstudentgovernance/SNUTESTING/blob/cbb15cb7415e2dcef03c304c66001e8a1448182b/assets/original-documents/%EC%84%9C%EC%9A%B8%EB%8C%80%ED%95%99%EA%B5%90%20%EC%82%AC%ED%9A%8C%EA%B3%BC%ED%95%99%EB%8C%80%ED%95%99%20%EA%B3%B5%EA%B0%84%EC%A1%B0%EC%A0%95%EC%84%B8%EC%B9%99%20%282025.%2005.%2001.%20%EC%A0%9C%EC%A0%95%29.pdf) | 16-1동 313-1호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2025-05-01 · 현재 위치/배정 미검증 |
| [사회과학대학 학생자치공간 (16-1동 313-2호)](https://github.com/univstudentgovernance/SNUTESTING/blob/cbb15cb7415e2dcef03c304c66001e8a1448182b/assets/original-documents/%EC%84%9C%EC%9A%B8%EB%8C%80%ED%95%99%EA%B5%90%20%EC%82%AC%ED%9A%8C%EA%B3%BC%ED%95%99%EB%8C%80%ED%95%99%20%EA%B3%B5%EA%B0%84%EC%A1%B0%EC%A0%95%EC%84%B8%EC%B9%99%20%282025.%2005.%2001.%20%EC%A0%9C%EC%A0%95%29.pdf) | 16-1동 313-2호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2025-05-01 · 현재 위치/배정 미검증 |
| [사회과학대학 학생자치공간 (16-1동 313-3호)](https://github.com/univstudentgovernance/SNUTESTING/blob/cbb15cb7415e2dcef03c304c66001e8a1448182b/assets/original-documents/%EC%84%9C%EC%9A%B8%EB%8C%80%ED%95%99%EA%B5%90%20%EC%82%AC%ED%9A%8C%EA%B3%BC%ED%95%99%EB%8C%80%ED%95%99%20%EA%B3%B5%EA%B0%84%EC%A1%B0%EC%A0%95%EC%84%B8%EC%B9%99%20%282025.%2005.%2001.%20%EC%A0%9C%EC%A0%95%29.pdf) | 16-1동 313-3호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2025-05-01 · 현재 위치/배정 미검증 |
| [사회과학대학 학생자치공간 (16-1동 314-1호)](https://github.com/univstudentgovernance/SNUTESTING/blob/cbb15cb7415e2dcef03c304c66001e8a1448182b/assets/original-documents/%EC%84%9C%EC%9A%B8%EB%8C%80%ED%95%99%EA%B5%90%20%EC%82%AC%ED%9A%8C%EA%B3%BC%ED%95%99%EB%8C%80%ED%95%99%20%EA%B3%B5%EA%B0%84%EC%A1%B0%EC%A0%95%EC%84%B8%EC%B9%99%20%282025.%2005.%2001.%20%EC%A0%9C%EC%A0%95%29.pdf) | 16-1동 314-1호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2025-05-01 · 현재 위치/배정 미검증 |
| [사회과학대학 학생자치공간 (16-1동 314-2호)](https://github.com/univstudentgovernance/SNUTESTING/blob/cbb15cb7415e2dcef03c304c66001e8a1448182b/assets/original-documents/%EC%84%9C%EC%9A%B8%EB%8C%80%ED%95%99%EA%B5%90%20%EC%82%AC%ED%9A%8C%EA%B3%BC%ED%95%99%EB%8C%80%ED%95%99%20%EA%B3%B5%EA%B0%84%EC%A1%B0%EC%A0%95%EC%84%B8%EC%B9%99%20%282025.%2005.%2001.%20%EC%A0%9C%EC%A0%95%29.pdf) | 16-1동 314-2호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2025-05-01 · 현재 위치/배정 미검증 |
| [사회과학대학 학생자치공간 (16-1동 314-3호)](https://github.com/univstudentgovernance/SNUTESTING/blob/cbb15cb7415e2dcef03c304c66001e8a1448182b/assets/original-documents/%EC%84%9C%EC%9A%B8%EB%8C%80%ED%95%99%EA%B5%90%20%EC%82%AC%ED%9A%8C%EA%B3%BC%ED%95%99%EB%8C%80%ED%95%99%20%EA%B3%B5%EA%B0%84%EC%A1%B0%EC%A0%95%EC%84%B8%EC%B9%99%20%282025.%2005.%2001.%20%EC%A0%9C%EC%A0%95%29.pdf) | 16-1동 314-3호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2025-05-01 · 현재 위치/배정 미검증 |
| [사회과학대학 학생자치공간 (16동 104-1호)](https://github.com/univstudentgovernance/SNUTESTING/blob/cbb15cb7415e2dcef03c304c66001e8a1448182b/assets/original-documents/%EC%84%9C%EC%9A%B8%EB%8C%80%ED%95%99%EA%B5%90%20%EC%82%AC%ED%9A%8C%EA%B3%BC%ED%95%99%EB%8C%80%ED%95%99%20%EA%B3%B5%EA%B0%84%EC%A1%B0%EC%A0%95%EC%84%B8%EC%B9%99%20%282025.%2005.%2001.%20%EC%A0%9C%EC%A0%95%29.pdf) | 16동 104-1호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2025-05-01 · 현재 위치/배정 미검증 |
| [사회과학대학 학생자치공간 (16동 104-2호)](https://github.com/univstudentgovernance/SNUTESTING/blob/cbb15cb7415e2dcef03c304c66001e8a1448182b/assets/original-documents/%EC%84%9C%EC%9A%B8%EB%8C%80%ED%95%99%EA%B5%90%20%EC%82%AC%ED%9A%8C%EA%B3%BC%ED%95%99%EB%8C%80%ED%95%99%20%EA%B3%B5%EA%B0%84%EC%A1%B0%EC%A0%95%EC%84%B8%EC%B9%99%20%282025.%2005.%2001.%20%EC%A0%9C%EC%A0%95%29.pdf) | 16동 104-2호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2025-05-01 · 현재 위치/배정 미검증 |
| [사회과학대학 학생자치공간 (16동 104-3호)](https://github.com/univstudentgovernance/SNUTESTING/blob/cbb15cb7415e2dcef03c304c66001e8a1448182b/assets/original-documents/%EC%84%9C%EC%9A%B8%EB%8C%80%ED%95%99%EA%B5%90%20%EC%82%AC%ED%9A%8C%EA%B3%BC%ED%95%99%EB%8C%80%ED%95%99%20%EA%B3%B5%EA%B0%84%EC%A1%B0%EC%A0%95%EC%84%B8%EC%B9%99%20%282025.%2005.%2001.%20%EC%A0%9C%EC%A0%95%29.pdf) | 16동 104-3호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2025-05-01 · 현재 위치/배정 미검증 |
| [사회과학대학 학생자치공간 (16동 105-1호)](https://github.com/univstudentgovernance/SNUTESTING/blob/cbb15cb7415e2dcef03c304c66001e8a1448182b/assets/original-documents/%EC%84%9C%EC%9A%B8%EB%8C%80%ED%95%99%EA%B5%90%20%EC%82%AC%ED%9A%8C%EA%B3%BC%ED%95%99%EB%8C%80%ED%95%99%20%EA%B3%B5%EA%B0%84%EC%A1%B0%EC%A0%95%EC%84%B8%EC%B9%99%20%282025.%2005.%2001.%20%EC%A0%9C%EC%A0%95%29.pdf) | 16동 105-1호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2025-05-01 · 현재 위치/배정 미검증 |
| [사회과학대학 학생자치공간 (16동 105-2호)](https://github.com/univstudentgovernance/SNUTESTING/blob/cbb15cb7415e2dcef03c304c66001e8a1448182b/assets/original-documents/%EC%84%9C%EC%9A%B8%EB%8C%80%ED%95%99%EA%B5%90%20%EC%82%AC%ED%9A%8C%EA%B3%BC%ED%95%99%EB%8C%80%ED%95%99%20%EA%B3%B5%EA%B0%84%EC%A1%B0%EC%A0%95%EC%84%B8%EC%B9%99%20%282025.%2005.%2001.%20%EC%A0%9C%EC%A0%95%29.pdf) | 16동 105-2호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2025-05-01 · 현재 위치/배정 미검증 |
| [사회과학대학 학생자치공간 (16동 105-3호)](https://github.com/univstudentgovernance/SNUTESTING/blob/cbb15cb7415e2dcef03c304c66001e8a1448182b/assets/original-documents/%EC%84%9C%EC%9A%B8%EB%8C%80%ED%95%99%EA%B5%90%20%EC%82%AC%ED%9A%8C%EA%B3%BC%ED%95%99%EB%8C%80%ED%95%99%20%EA%B3%B5%EA%B0%84%EC%A1%B0%EC%A0%95%EC%84%B8%EC%B9%99%20%282025.%2005.%2001.%20%EC%A0%9C%EC%A0%95%29.pdf) | 16동 105-3호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2025-05-01 · 현재 위치/배정 미검증 |
| [사회과학대학 학생자치공간 (16동 111-1호)](https://github.com/univstudentgovernance/SNUTESTING/blob/cbb15cb7415e2dcef03c304c66001e8a1448182b/assets/original-documents/%EC%84%9C%EC%9A%B8%EB%8C%80%ED%95%99%EA%B5%90%20%EC%82%AC%ED%9A%8C%EA%B3%BC%ED%95%99%EB%8C%80%ED%95%99%20%EA%B3%B5%EA%B0%84%EC%A1%B0%EC%A0%95%EC%84%B8%EC%B9%99%20%282025.%2005.%2001.%20%EC%A0%9C%EC%A0%95%29.pdf) | 16동 111-1호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2025-05-01 · 현재 위치/배정 미검증 |
| [사회과학대학 학생자치공간 (16동 111-2호)](https://github.com/univstudentgovernance/SNUTESTING/blob/cbb15cb7415e2dcef03c304c66001e8a1448182b/assets/original-documents/%EC%84%9C%EC%9A%B8%EB%8C%80%ED%95%99%EA%B5%90%20%EC%82%AC%ED%9A%8C%EA%B3%BC%ED%95%99%EB%8C%80%ED%95%99%20%EA%B3%B5%EA%B0%84%EC%A1%B0%EC%A0%95%EC%84%B8%EC%B9%99%20%282025.%2005.%2001.%20%EC%A0%9C%EC%A0%95%29.pdf) | 16동 111-2호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2025-05-01 · 현재 위치/배정 미검증 |
| [사회과학대학 학생자치공간 (16동 111-3호)](https://github.com/univstudentgovernance/SNUTESTING/blob/cbb15cb7415e2dcef03c304c66001e8a1448182b/assets/original-documents/%EC%84%9C%EC%9A%B8%EB%8C%80%ED%95%99%EA%B5%90%20%EC%82%AC%ED%9A%8C%EA%B3%BC%ED%95%99%EB%8C%80%ED%95%99%20%EA%B3%B5%EA%B0%84%EC%A1%B0%EC%A0%95%EC%84%B8%EC%B9%99%20%282025.%2005.%2001.%20%EC%A0%9C%EC%A0%95%29.pdf) | 16동 111-3호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2025-05-01 · 현재 위치/배정 미검증 |
| [사회과학대학 학생자치공간 (16동 111-4호)](https://github.com/univstudentgovernance/SNUTESTING/blob/cbb15cb7415e2dcef03c304c66001e8a1448182b/assets/original-documents/%EC%84%9C%EC%9A%B8%EB%8C%80%ED%95%99%EA%B5%90%20%EC%82%AC%ED%9A%8C%EA%B3%BC%ED%95%99%EB%8C%80%ED%95%99%20%EA%B3%B5%EA%B0%84%EC%A1%B0%EC%A0%95%EC%84%B8%EC%B9%99%20%282025.%2005.%2001.%20%EC%A0%9C%EC%A0%95%29.pdf) | 16동 111-4호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2025-05-01 · 현재 위치/배정 미검증 |
| [사회과학대학 학생자치공간 (16동 212호)](https://github.com/univstudentgovernance/SNUTESTING/blob/cbb15cb7415e2dcef03c304c66001e8a1448182b/assets/original-documents/%EC%84%9C%EC%9A%B8%EB%8C%80%ED%95%99%EA%B5%90%20%EC%82%AC%ED%9A%8C%EA%B3%BC%ED%95%99%EB%8C%80%ED%95%99%20%EA%B3%B5%EA%B0%84%EC%A1%B0%EC%A0%95%EC%84%B8%EC%B9%99%20%282025.%2005.%2001.%20%EC%A0%9C%EC%A0%95%29.pdf) | 16동 212호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2025-05-01 · 현재 위치/배정 미검증 |
| [우정원 글로벌사회공헌센터](https://map.snu.ac.kr/web/main.action) | 153 | 건물 | 집중 공부 · 노트북 작업 · 휴식 (교류) |
| [학생회관](https://www.openstreetmap.org/way/167607356) | 미확인 | 건물 | 집중 공부 · 노트북 작업 · 휴식 (교류) |

### 과방 (1건)

| 시설 이름 | 건물·호실 | 범위 | 후보 이용 목적·자료 시점 |
|---|---|---|---|
| [컴퓨터공학부 과방](https://github.com/bacchus-snu/bacchus-snu.github.io/blob/a52ccdf1c5747e39eae3645bc6ecb5f3df913a46/services/index.html) | 301동 314호 | 세부 공간 | 집중 공부 · 노트북 작업 · 휴식 (교류) · 자료 2018-03-23 · 현재 위치/배정 미검증 |

### 식당 (5건)

| 시설 이름 | 건물·호실 | 범위 | 후보 이용 목적·자료 시점 |
|---|---|---|---|
| [공대간이식당](https://map.snu.ac.kr/web/main.action) | 30-2 | 건물 | 휴식 (식사) |
| [사범대학 간이식당](https://map.snu.ac.kr/web/main.action) | 111 | 건물 | 휴식 (식사) |
| [자하연식당](https://www.openstreetmap.org/way/167665986) | 미확인 | 건물 | 휴식 (식사) |
| [제3학생식당](https://map.snu.ac.kr/web/main.action) | 75-1 | 건물 | 휴식 (식사) |
| [제4식당](https://www.openstreetmap.org/way/167983986) | 미확인 | 건물 | 휴식 (식사) |

### 문화·전시 공간 (11건)

| 시설 이름 | 건물·호실 | 범위 | 후보 이용 목적·자료 시점 |
|---|---|---|---|
| [국제회의동](https://map.snu.ac.kr/web/main.action) | 140-2 | 건물 | 휴식 (문화·전시) |
| [글로벌공학교육센터 NAVER × SNU STUDIO](https://eng.snu.ac.kr/about/support-facilities/GECE) | 38 (모건물) | 세부 공간 | 노트북 작업 · 휴식 (미디어 제작) |
| [글로벌공학교육센터 VR·AR 스튜디오 1](https://eng.snu.ac.kr/about/support-facilities/GECE) | 38 (모건물) | 세부 공간 | 노트북 작업 · 휴식 (미디어 제작) |
| [글로벌공학교육센터 VR·AR 스튜디오 2](https://eng.snu.ac.kr/about/support-facilities/GECE) | 38 (모건물) | 세부 공간 | 노트북 작업 · 휴식 (미디어 제작) |
| [글로벌공학교육센터 개방형 미디어 창작소](https://eng.snu.ac.kr/about/support-facilities/GECE) | 38 (모건물) | 세부 공간 | 노트북 작업 · 휴식 (미디어 제작) |
| [글로벌공학교육센터 대강당](https://eng.snu.ac.kr/about/support-facilities/GECE) | 38 (모건물) | 세부 공간 | 노트북 작업 · 휴식 (문화·전시 · 행사) |
| [문화관](https://map.snu.ac.kr/web/main.action) | 73 | 건물 | 휴식 (문화·전시) |
| [서울대학교 미술관](https://www.openstreetmap.org/way/252233408) | 미확인 | 건물 | 휴식 (문화·전시) |
| [서울대학교 박물관](https://www.openstreetmap.org/way/439693757) | 미확인 | 건물 | 휴식 (문화·전시) |
| [엔지니어하우스 대강당](https://eng.snu.ac.kr/about/support-facilities/engineering-house) | 310 (모건물) | 세부 공간 | 노트북 작업 · 휴식 (문화·전시 · 행사) |
| [호암컨벤션센터](https://www.openstreetmap.org/way/439707882) | 미확인 | 건물 | 휴식 (문화·전시) |

### 체육 공간 (4건)

| 시설 이름 | 건물·호실 | 범위 | 후보 이용 목적·자료 시점 |
|---|---|---|---|
| [종합운동장본부석](https://map.snu.ac.kr/web/main.action) | 149 | 건물 | 휴식 (신체활동) |
| [종합체육관](https://www.openstreetmap.org/way/386891006) | 미확인 | 건물 | 휴식 (신체활동) |
| [체육문화교육연구동(71-1동)](https://www.openstreetmap.org/way/456356713) | 미확인 | 건물 | 휴식 (신체활동) |
| [포스코스포츠센터](https://www.openstreetmap.org/way/439687811) | 미확인 | 건물 | 휴식 (신체활동) |

### 야외 공간 (3건)

| 시설 이름 | 건물·호실 | 범위 | 후보 이용 목적·자료 시점 |
|---|---|---|---|
| [버들골 풍산마당](https://www.openstreetmap.org/way/193893586) | 미확인 | 건물 | 휴식 |
| [야외조각실습장1](https://map.snu.ac.kr/web/main.action) | 207 | 건물 | 휴식 (야외 조각 활동) |
| [야외조각실습장2](https://map.snu.ac.kr/web/main.action) | 52-2 | 건물 | 휴식 (야외 조각 활동) |
