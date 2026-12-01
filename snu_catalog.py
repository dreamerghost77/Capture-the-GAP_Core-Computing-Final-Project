"""서울대 XLS 기반 강좌 검색·시간표 계산. 표준 라이브러리만 사용.
현재 기본 자료는 첨부 XLS의 정규화 목록이다. 공개 교양수학 수집 코드는 이전 버전 검증용으로 보존한다.
"""
from __future__ import annotations
import argparse
from functools import lru_cache
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import tempfile
import time
from urllib import error, request, robotparser
from urllib.parse import urlencode, urlsplit

ROOT=Path(__file__).resolve().parent
CATALOG=ROOT/'courses_2026_2.json'
USER_AGENT='GapPlannerCourseReader/1.0 (public university course catalog; educational project)'
DAYS='월화수목금토일'
MIN_GAP_MINUTES=20  # Only intervals strictly longer than this are free periods.
SOURCES=[
 {'id':'math1','url':'https://taoffice.math.snu.ac.kr/board/index.php?mid=ta2_L01','code':'F31.104','name':'수학 1'},
 {'id':'math2','url':'https://taoffice.math.snu.ac.kr/board/index.php?mid=ta2_L03','code':'F31.105','name':'수학 2'},
 {'id':'calculus2','url':'https://taoffice.math.snu.ac.kr/board/index.php?mid=ta2_L11','code':'F31.110','name':'미적분학 2'},
 {'id':'lifemath2','url':'https://web.math.snu.ac.kr/board/index.php?mid=ta2_308','code':'F31.112','name':'생명과학을 위한 수학 2'}]
TIME_RE=re.compile(r'([월화수목금토일])\s*\(\s*(\d{1,2}:\d{2})\s*[~～∼−–-]\s*(\d{1,2}:\d{2})\s*\)')


def minutes(value):
    if not re.fullmatch(r'\d{1,2}:\d{2}',str(value)):
        raise ValueError('시각 형식을 확인하세요.')
    h,m=map(int,value.split(':'))
    if not (0<=h<=23 and 0<=m<=59 or h==24 and m==0):
        raise ValueError('시각의 범위를 확인하세요.')
    return h*60+m


def normalized_time(value):
    n=minutes(value)
    return f'{n//60:02d}:{n%60:02d}'


def room_label(room):
    # 숫자 건물동과 나머지 호실을 분리한다. 500-L301 같은 문자 호실도 보존한다.
    match=re.fullmatch(r'(\d+(?:-\d+)?)-([A-Za-z]?\d+[A-Za-z]?)',room.strip())
    return f'{match[1]}동 {match[2]}호' if match else room.strip()


def source_course(source, row, observed_at):
    meetings=[]
    for day,start,end in TIME_RE.findall(row['time_text']):
        if minutes(end)<=minutes(start):
            raise ValueError('종료 시각이 시작 시각보다 늦어야 합니다.')
        meetings.append({'weekday':DAYS.index(day),'start':normalized_time(start),'end':normalized_time(end),
                         'room':row['room'],'node_label':room_label(row['room'])})
    # 해석하지 못한 시간 문자열을 버리고 정상 처리했다고 표시하지 않는다.
    remaining=TIME_RE.sub('',row['time_text']).strip(' /,;')
    if not meetings or remaining:
        raise ValueError(f"해석하지 못한 수업 시간: {row['time_text']}")
    section=row['section'].strip()
    if not re.fullmatch(r'\d{3}',section):
        raise ValueError('분반 번호는 세 자리 숫자여야 합니다.')
    params={'openSchyy':'2026','openShtmFg':'U000200002','openDetaShtmFg':'U000300001',
            'sbjtCd':source['code'],'ltNo':section,'sbjtSubhCd':'000'}
    return {'id':f"2026-2-{source['code']}-{section}",'year':2026,'semester':2,
            'code':source['code'],'section':section,'title':source['name'],'professor':row['professor'],
            'meetings':meetings,'source_url':source['url'],'source_id':source['id'],
            'observed_at':observed_at,'verification_url':'https://sugang.snu.ac.kr/sugang/cc/cc103.action?'+urlencode(params)}


def build_catalog(extract):
    if extract.get('year')!=2026 or extract.get('semester')!=2:
        raise ValueError('이 수집기는 2026년 2학기 자료 전용입니다.')
    courses=[];sources=[]
    for source in extract['sources']:
        current=[source_course(source,row,source['observed_at']) for row in source['rows']]
        courses.extend(current)
        sources.append({key:source[key] for key in ('id','url','code','name','observed_at')})
    if len({c['id'] for c in courses})!=len(courses):
        raise ValueError('중복 강좌가 있습니다.')
    if not courses:
        raise ValueError('강좌를 한 개도 확인하지 못했습니다.')
    return {'year':2026,'semester':2,'coverage':'서울대학교 교양수학 4개 교과목의 일부 공식 강좌 목록',
            'collection_method':extract['retrieval_method'],'live_sugang_verified':False,
            'notice':'수강신청 시스템 전체 강좌 목록이 아닙니다. 원문과 수강신청 사이트에서 변경 여부를 확인하세요.',
            'sources':sources,'courses':courses}


@lru_cache(maxsize=4)
def _load_cached(path,mtime,size):
    catalog=json.loads(Path(path).read_text(encoding='utf-8'))
    catalog['_by_id']={c['id']:c for c in catalog['courses']}
    catalog['_search']={c['id']:_search_text(c) for c in catalog['courses']}
    return catalog


def load_catalog(path=CATALOG):
    """읽기 전용 목록을 파일 변경 시에만 다시 읽는다."""
    path=Path(path).resolve();stat=path.stat()
    return _load_cached(str(path),stat.st_mtime_ns,stat.st_size)


def _search_text(course):
    parts=[str(course.get(k,'') or '') for k in ('title','subtitle','code','section','professor','college','department','degree','category','language','raw_room','raw_time')]
    parts.extend(m.get('node_label','')+' '+m.get('room','') for m in course['meetings'])
    parts.append(course['code']+course['section'])
    return re.sub(r'\s+','', ' '.join(parts).casefold())


def search_courses(catalog,query='',limit=30,page=1,status='',college='',degree='',scheduled_only=False):
    if type(page) is not int or page<1 or type(limit) is not int or not 1<=limit<=100:
        raise ValueError('검색 페이지 또는 페이지 크기를 확인하세요.')
    words=[re.sub(r'\s+','',w) for w in query.casefold().split()]
    index=catalog.get('_search')
    rows=[]
    for course in catalog['courses']:
        if status and course.get('status','설강')!=status:continue
        if college and course.get('college','')!=college:continue
        if degree and course.get('degree','')!=degree:continue
        if scheduled_only and not course['meetings']:continue
        text=index[course['id']] if index else _search_text(course)
        if all(w in text for w in words):rows.append(course)
    query_code=re.sub(r'\s+','',query).casefold()
    if query_code:
        rows.sort(key=lambda c:(c['code'].casefold()!=query_code,c['title'].casefold().replace(' ','')!=query_code,c['title'],c['code'],c['section']))
    pages=max(1,(len(rows)+limit-1)//limit)
    page=min(page,pages)
    return {**{k:v for k,v in catalog.items() if k!='courses' and not k.startswith('_')},
            'total':len(catalog['courses']),'matched':len(rows),'page':page,'pages':pages,'limit':limit,
            'courses':rows[(page-1)*limit:page*limit]}


def _manual_meetings(override):
    from import_catalog_xls import parse_room
    mode=override.get('mode')
    if mode=='no_weekly':return []
    rows=override.get('meetings')
    if mode!='custom' or not isinstance(rows,list) or not 1<=len(rows)<=20:
        raise ValueError('직접 입력 시간은 1~20개 구간이어야 합니다.')
    result=[]
    for i,row in enumerate(rows):
        day=row.get('weekday')
        if type(day) is not int or not 0<=day<=6:raise ValueError('직접 입력 요일을 확인하세요.')
        start=normalized_time(row.get('start'));end=normalized_time(row.get('end'))
        if minutes(start)>=minutes(end):raise ValueError('직접 입력 종료 시각을 확인하세요.')
        room=row.get('room','')
        if not isinstance(room,str) or len(room)>100:raise ValueError('직접 입력 강의실을 확인하세요.')
        result.append({'weekday':day,'start':start,'end':end,**parse_room(room),'slot_index':i,'format':'직접 입력','manual':True})
    return result


def _merge_course_meetings(meetings):
    """같은 강좌에 겹쳐 기재된 이론·실습을 합치고 복수 강의실은 확인 대상으로 남긴다."""
    result=[]
    for m in sorted(meetings,key=lambda m:(m['weekday'],minutes(m['start']),minutes(m['end']))):
        current=dict(m)
        if result and result[-1]['weekday']==m['weekday'] and minutes(m['start'])<minutes(result[-1]['end']):
            previous=result[-1]
            rooms=set(previous.get('room_options',[previous.get('room','')]))|set(m.get('room_options',[m.get('room','')]))
            previous['end']=max(previous['end'],m['end'],key=minutes)
            previous['room_options']=sorted(rooms)
            if len(rooms)!=1 or '' in rooms:
                previous.update(room='',node_label='강의실 확인 필요',location_known=False)
        else:result.append(current)
    return result


def normalize_personal_events(events):
    """Recurring user events block time without inventing a location."""
    if events is None:return []
    if not isinstance(events,list) or len(events)>100:raise ValueError('개인 일정은 최대 100개까지 입력하세요.')
    result=[];seen=set()
    for event in events:
        if not isinstance(event,dict):raise ValueError('개인 일정 형식을 확인하세요.')
        ident=event.get('id');title=event.get('title');weekdays=event.get('weekdays')
        if not isinstance(ident,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',ident) or ident in seen:raise ValueError('개인 일정 ID는 중복 없는 식별자여야 합니다.')
        if not isinstance(title,str) or not title.strip() or len(title)>80:raise ValueError('일정 이름은 1~80자로 입력하세요.')
        if not isinstance(weekdays,list) or not weekdays or len(weekdays)>7 or any(type(d) is not int or not 0<=d<=6 for d in weekdays) or len(set(weekdays))!=len(weekdays):raise ValueError('일정의 반복 요일을 선택하세요.')
        start=normalized_time(event.get('start'));end=normalized_time(event.get('end'))
        if minutes(start)>=minutes(end):raise ValueError('일정 종료는 같은 날 시작보다 늦어야 합니다.')
        room=event.get('room','');place=event.get('place_id','')
        if not isinstance(room,str) or len(room)>160 or not isinstance(place,str) or len(place)>160 or place and not re.fullmatch(r'[A-Za-z0-9_.:/-]+',place):raise ValueError('일정 장소를 확인하세요.')
        kind=event.get('kind','personal')
        if kind not in ('lunch','dinner','personal'):raise ValueError('개인 일정 종류를 확인하세요.')
        result.append({'id':ident,'title':title.strip(),'weekdays':sorted(weekdays),'start':start,'end':end,'room':room,'place_id':place,'kind':kind})
        seen.add(ident)
    return result


def timetable(catalog,course_ids,session_choices=None,overrides=None,personal_events=None):
    if not isinstance(course_ids,list) or any(not isinstance(x,str) for x in course_ids):
        raise ValueError('course_ids에 강좌 ID 목록을 입력하세요.')
    if len(course_ids)>50 or len(course_ids)!=len(set(course_ids)):
        raise ValueError('서로 다른 강좌를 최대 50개 선택하세요.')
    session_choices=session_choices or {};overrides=overrides or {}
    if not isinstance(session_choices,dict) or not isinstance(overrides,dict):raise ValueError('실습반 선택과 직접 입력 구조를 확인하세요.')
    known=catalog.get('_by_id') or {c['id']:c for c in catalog['courses']}
    if any(cid not in known for cid in course_ids):raise ValueError('현재 목록에 없는 강좌입니다. 목록과 선택을 확인하세요.')
    events=normalize_personal_events(personal_events)
    by_day={i:[] for i in range(7)};pending=[];selected=[];warnings=[]
    for cid in course_ids:
        c=known[cid];override=overrides.get(cid);options=c.get('session_options',[]);choice=session_choices.get(cid)
        issues=[]
        if override is not None:
            if not isinstance(override,dict):raise ValueError('직접 입력 구조를 확인하세요.')
            effective=_manual_meetings(override);mode=override['mode']
        else:
            mode='source';effective=[dict(m) for m in c['meetings']]
            if options:
                if choice is not None and choice not in options:raise ValueError('이 강좌에 없는 실습반입니다.')
                if not choice:
                    issues.append('실습반 선택 필요')
                    pending.append({'course_id':cid,'title':c['title'],'section':c['section'],'kind':'session_choice','message':'실습반을 선택하세요.'})
                effective=[m for m in effective if not m.get('choice_group') or m.get('choice_option')==choice]
            if not c['meetings']:
                issues.append('수업 시간 미지정')
                pending.append({'course_id':cid,'title':c['title'],'section':c['section'],'kind':'missing_time','message':'수업 시간을 직접 입력하거나 정기 주간수업 없음으로 확인하세요.'})
        effective=_merge_course_meetings(effective)
        if c.get('status')=='폐강대상':warnings.append(c['title']+' '+c['section']+': 원본 개설상태가 폐강대상입니다.')
        selected.append({**c,'effective_meetings':effective,'schedule_mode':mode,'chosen_session':choice,'schedule_issues':issues})
        for index,m in enumerate(effective):
            by_day[m['weekday']].append({**m,'course_id':cid,'meeting_index':index,'title':c['title'],'subtitle':c.get('subtitle',''),
                                        'section':c['section'],'code':c['code'],'source_url':c['source_url']})
    from import_catalog_xls import parse_room
    for event in events:
        location=parse_room(event['room'])
        if event['place_id']:location.update(node_label=event['place_id'],location_known=True)
        for day in event['weekdays']:
            by_day[day].append({**location,'weekday':day,'start':event['start'],'end':event['end'],
                               'course_id':'personal:'+event['id'],'meeting_index':day,'title':event['title'],
                               'event_id':event['id'],'kind':'personal','event_kind':event['kind'],
                               'section':'','code':'','source_url':''})
    conflicts=[];gaps=[]
    for day,meetings in by_day.items():
        meetings.sort(key=lambda m:(minutes(m['start']),minutes(m['end']),m['course_id']))
        active=[];has_conflict=False
        for m in meetings:
            active=[p for p in active if minutes(p['end'])>minutes(m['start'])]
            for previous in active:
                if previous['course_id']==m['course_id']:continue
                conflicts.append({'weekday':day,'first':previous,'second':m});has_conflict=True
            active.append(m)
        if has_conflict or pending:continue
        for before,after in zip(meetings,meetings[1:]):
            gap=minutes(after['start'])-minutes(before['end'])
            if gap>MIN_GAP_MINUTES:
                applicable=all(m.get('location_known',bool(m.get('room'))) for m in (before,after))
                gaps.append({'id':f"{day}:{before['course_id']}:{before['meeting_index']}:{after['course_id']}:{after['meeting_index']}",
                             'weekday':day,'minutes':gap,'start_time':before['end'],'end_time':after['start'],
                             'previous':before,'next':after,'applicable':applicable,
                             'location_issue':'' if applicable else '앞뒤 수업·일정의 장소를 확인하세요.'})
    return {'year':2026,'semester':2,'meetings':{str(k):v for k,v in by_day.items()},
            'selected_courses':selected,'personal_events':events,'conflicts':conflicts,'gaps':gaps,'pending':pending,'warnings':warnings,
            'gap_threshold_minutes':MIN_GAP_MINUTES,
            'notice':'반복 주간 시간표입니다. 20분을 초과한 빈 시간만 공강으로 표시합니다. 미지정 시간·실습반을 확인해야 공강을 계산합니다. 휴강·시험·공휴일은 별도 확인하세요.'}


class Tables(HTMLParser):
    """공개 표의 텍스트와 문서 제목만 읽는다. 로그인·스크립트 실행을 하지 않는다."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows=[];self.headings=[];self.row=None;self.cell=None;self.heading=None;self.ignore=0
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style'):self.ignore+=1
        if tag=='tr':self.row=[]
        if tag in ('td','th') and self.row is not None:self.cell=[]
        if tag=='br' and self.cell is not None:self.cell.append(' ')
        if tag in ('h1','h2','h3'):self.heading=[]
    def handle_data(self,text):
        if self.ignore:return
        if self.cell is not None:self.cell.append(text)
        if self.heading is not None:self.heading.append(text)
    def handle_endtag(self,tag):
        if tag in ('script','style'):self.ignore=max(0,self.ignore-1)
        if tag in ('td','th') and self.cell is not None:
            if self.row is not None:self.row.append(' '.join(''.join(self.cell).split()))
            self.cell=None
        if tag=='tr' and self.row is not None:self.rows.append(self.row);self.row=None
        if tag in ('h1','h2','h3') and self.heading is not None:
            self.headings.append(' '.join(''.join(self.heading).split()));self.heading=None


def parse_official_html(html,source):
    parser=Tables();parser.feed(html)
    title_pattern=r'^2026\s*-\s*2\s*(?:학기)?\s*'+re.escape(source['name'])+r'\s*강의계획서'
    if not any(re.search(title_pattern,h) for h in parser.headings):
        raise ValueError('본문 제목에서 2026년 2학기와 교과목을 확인하지 못했습니다. 기존 자료를 유지합니다.')
    rows=[]
    for cells in parser.rows:
        if len(cells)>=7 and re.fullmatch(r'\d{3}',cells[0]) and TIME_RE.search(cells[-2]):
            rows.append({'section':cells[0],'professor':cells[1],'time_text':cells[-2],'room':cells[-1]})
    if not rows:raise ValueError('공식 표의 강좌 구조를 확인하지 못했습니다.')
    return rows


def read_public(url,max_bytes=3000000):
    host=urlsplit(url).hostname or ''
    if not host.endswith('.snu.ac.kr') or urlsplit(url).scheme!='https':
        raise ValueError('서울대학교 HTTPS 공개 출처만 사용합니다.')
    req=request.Request(url,headers={'User-Agent':USER_AGENT})
    with request.urlopen(req,timeout=12) as response:
        final=urlsplit(response.geturl())
        if final.scheme!='https' or not (final.hostname or '').endswith('.snu.ac.kr'):
            raise ValueError('출처가 다른 주소로 이동했습니다.')
        body=response.read(max_bytes+1)
        if len(body)>max_bytes:raise ValueError('문서 크기 제한을 초과했습니다.')
        return body.decode(response.headers.get_content_charset() or 'utf-8')


def refresh_catalog(path=CATALOG):
    if Path(path).exists():
        try:
            if json.loads(Path(path).read_text(encoding='utf-8')).get('collection_method')=='uploaded_xls':
                raise ValueError('XLS 기반 전체 목록은 교양수학 부분 목록으로 덮어쓰지 않습니다. 새 XLS를 변환하세요.')
        except json.JSONDecodeError:
            pass
    # 모든 출처를 새로 읽은 경우에만 교체한다. 실패/다른 학기/차단을 성공으로 숨기지 않는다.
    robots={};sources=[]
    observed=datetime.now(timezone.utc).isoformat(timespec='seconds')
    for source in SOURCES:
        host=urlsplit(source['url']).netloc
        if host not in robots:
            rp=robotparser.RobotFileParser()
            try:
                rp.parse(read_public('https://'+host+'/robots.txt',100000).splitlines())
            except error.HTTPError as e:
                if e.code!=404:raise ValueError(f'공개 출처 연결이 거부되었습니다(HTTP {e.code}). 기존 목록을 유지합니다.') from e
                rp.parse([])
            robots[host]=rp
        if not robots[host].can_fetch(USER_AGENT,source['url']):
            raise ValueError('출처의 robots.txt에서 이 조회를 허용하지 않습니다. 기존 목록을 유지합니다.')
        delay=max(1,robots[host].crawl_delay(USER_AGENT) or 0)
        if delay>15:raise ValueError('출처의 요청 간격이 길어 자동 수집을 중단합니다.')
        time.sleep(delay)
        body=read_public(source['url'])
        sources.append({**source,'observed_at':observed,'rows':parse_official_html(body,source)})
    catalog=build_catalog({'year':2026,'semester':2,'retrieval_method':'official_math_html_crawler','sources':sources})
    path=Path(path)
    temporary=None
    try:
        with tempfile.NamedTemporaryFile('w',dir=path.parent,encoding='utf-8',delete=False) as f:
            temporary=f.name;json.dump(catalog,f,ensure_ascii=False,indent=2)
        os.replace(temporary,path)
    finally:
        if temporary and os.path.exists(temporary):os.unlink(temporary)
    return catalog


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh',action='store_true',help='공식 교양수학 4개 공개 페이지에서 다시 수집')
    parser.add_argument('--from-extract',type=Path,help='공식 웹 원문에서 추출한 기록으로 목록 생성')
    parser.add_argument('--query',default='')
    args=parser.parse_args()
    try:
        if args.from_extract:
            if load_catalog().get('collection_method')=='uploaded_xls':
                raise ValueError('XLS 전체 목록을 이전 부분 목록으로 덮어쓰지 않습니다. XLS 변환 코드를 사용하세요.')
            catalog=build_catalog(json.loads(args.from_extract.read_text(encoding='utf-8')))
            CATALOG.write_text(json.dumps(catalog,ensure_ascii=False,indent=2),encoding='utf-8')
        elif args.refresh:catalog=refresh_catalog()
        else:catalog=load_catalog()
        result=search_courses(catalog,args.query)
        print(f"2026-2학기 강좌 목록: {result['total']}개 / 검색 결과 {result['matched']}개")
        for c in result['courses']:
            times=' / '.join(DAYS[m['weekday']]+' '+m['start']+'~'+m['end']+' '+m['room'] for m in c['meetings'])
            print(c['code'],c['section'],c['title'],c['professor'],times)
    except (ValueError,OSError,error.URLError) as e:
        parser.exit(2,f'수집 또는 입력 오류: {e}\n기존 목록을 실시간 조회 결과로 표시하지 않습니다.\n')
