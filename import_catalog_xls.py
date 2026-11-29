"""첨부 강좌검색 XLS를 앱의 검색 목록으로 정규화한다. 실행 시에만 xlrd가 필요하다.
앱은 생성된 JSON을 사용하므로 실행 시 별도 Excel 패키지가 필요하지 않다.
"""
from __future__ import annotations
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlencode
from snu_catalog import TIME_RE, DAYS, minutes, normalized_time

ROOM_COLUMN='강의실(동-호)(#연건, *평창)'
REQUIRED=['교과목번호','강좌번호','교과목명','수업교시','수업형태',ROOM_COLUMN,'주담당교수','개설상태']


def parse_room(raw):
    raw=str(raw or '').strip()
    campus='연건' if raw.startswith('#') else '평창' if raw.startswith('*') else '기본 표기'
    clean=re.sub(r'\([^)]*\)','',raw).strip().lstrip('#*').strip()
    # 방 이름에 문자가 들어가거나 하이픈이 여러 개여도 원문 식별자를 남긴다.
    match=re.fullmatch(r'(\d+(?:-\d+)?)-((?:[A-Za-z]-?)?\d+[A-Za-z]?)',clean)
    label=f'{match[1]}동 {match[2]}호' if match else clean
    if label and campus!='기본 표기':label=campus+' '+label
    return {'room':(('#' if campus=='연건' else '*' if campus=='평창' else '')+clean) if clean else '',
            'node_label':label,'raw_room':raw,'campus':campus if clean else '미지정',
            'location_known':bool(clean)}


def parse_meetings(time_text,rooms_text,formats_text):
    time_text=str(time_text or '').strip();rooms_text=str(rooms_text or '');formats_text=str(formats_text or '')
    if not time_text:
        return [],[],[]
    parts=time_text.split('/');rooms=rooms_text.split('/') if rooms_text else ['']*len(parts)
    formats=formats_text.split('/') if formats_text else ['']*len(parts)
    if len(rooms)!=len(parts) or len(formats)!=len(parts):
        raise ValueError('수업 시간·강의실·수업형태의 구간 개수가 일치하지 않습니다.')
    alternatives=sorted({f.strip() for f in formats if re.fullmatch(r'실습반\d+',f.strip())},key=lambda s:int(re.search(r'\d+',s).group()))
    choices=alternatives if len(alternatives)>1 else []
    meetings=[]
    for index,(part,room,kind) in enumerate(zip(parts,rooms,formats)):
        match=TIME_RE.fullmatch(part.strip())
        if not match:raise ValueError(f'해석하지 못한 수업 시간: {part}')
        day,start,end=match.groups()
        if minutes(start)>=minutes(end):raise ValueError('수업 종료 시각을 확인하세요.')
        meetings.append({'weekday':DAYS.index(day),'start':normalized_time(start),'end':normalized_time(end),
                         **parse_room(room),'format':kind.strip(),'slot_index':index,
                         'choice_group':'실습반' if kind.strip() in choices else None,
                         'choice_option':kind.strip() if kind.strip() in choices else None})
    issues=[]
    if any(not m['location_known'] for m in meetings):issues.append('강의실 미지정 구간 있음')
    if choices:issues.append('실습반 선택 필요')
    return meetings,choices,issues


def build_xls_catalog(records,metadata):
    courses=[];ids=set();meetings_total=0;empty_time=0;unknown_room=0;lab_courses=0
    for row_number,row in records:
        code=str(row.get('교과목번호','')).strip();section=str(row.get('강좌번호','')).strip()
        if re.fullmatch(r'\d+(?:\.0)?',section):section=str(int(float(section))).zfill(3)
        if not code or not section or not str(row.get('교과목명','')).strip():
            raise ValueError(f'원본 {row_number}행에 필수 식별자가 없습니다.')
        identifier=f'2026-2-{code}-{section}'
        if identifier in ids:raise ValueError(f'중복 강좌: {identifier}')
        ids.add(identifier)
        try:meetings,choices,issues=parse_meetings(row['수업교시'],row[ROOM_COLUMN],row['수업형태'])
        except ValueError as e:raise ValueError(f'원본 {row_number}행 ({code}-{section}): {e}') from e
        if not meetings:issues.append('수업 시간 미지정');empty_time+=1
        if any(not m['location_known'] for m in meetings):unknown_room+=1
        if choices:lab_courses+=1
        meetings_total+=len(meetings)
        params={'openSchyy':'2026','openShtmFg':'U000200002','openDetaShtmFg':'U000300001','sbjtCd':code,'ltNo':section,'sbjtSubhCd':'000'}
        text=lambda field:str(row.get(field,'')).strip()
        courses.append({'id':identifier,'year':2026,'semester':2,'code':code,'section':section,
            'title':text('교과목명'),'subtitle':text('부제명'),'professor':text('주담당교수'),
            'college':text('개설대학'),'department':text('개설학과'),'degree':text('이수과정'),
            'category':text('교과구분'),'year_level':text('학년'),'credits':text('학점'),
            'language':text('강의언어'),'status':text('개설상태'),'meetings':meetings,
            'session_options':choices,'issues':issues,'raw_time':text('수업교시'),'raw_room':text(ROOM_COLUMN),
            'instruction_types':text('수업형태'),'source_id':'uploaded_xls','source_file':metadata['file_name'],
            'source_row':row_number,'source_sheet':metadata['sheet'],'source_url':'https://sugang.snu.ac.kr/',
            'verification_url':'https://sugang.snu.ac.kr/sugang/cc/cc103.action?'+urlencode(params)})
    if not courses:raise ValueError('강좌 행이 없습니다.')
    stats={'courses':len(courses),'raw_meeting_slots':meetings_total,'without_time':empty_time,
           'with_missing_room':unknown_room,'with_session_options':lab_courses,
           'statuses':dict(Counter(c['status'] for c in courses))}
    return {'schema_version':2,'year':2026,'semester':2,'coverage':'사용자가 제공한 2026년 2학기 강좌검색 XLS의 모든 강좌 행',
            'collection_method':'uploaded_xls','live_sugang_verified':False,'source_file':metadata,'statistics':stats,
            'notice':'첨부 XLS의 저장 시점 기준 자료입니다. 수업 시간 미지정·실습반 선택·강의실 미지정을 확인하세요.',
            'sources':[{'id':'uploaded_xls','name':metadata['file_name'],'url':'https://sugang.snu.ac.kr/',
                        'imported_at':metadata['imported_at'],'sha256':metadata['sha256']}],
            'filters':{'colleges':sorted({c['college'] for c in courses if c['college']}),
                       'degrees':sorted({c['degree'] for c in courses if c['degree']}),
                       'statuses':sorted({c['status'] for c in courses if c['status']})},'courses':courses}


def convert_xls(path,display_name=None):
    try:import xlrd
    except ImportError as e:raise RuntimeError('XLS 재변환에만 xlrd가 필요합니다: python -m pip install xlrd. 앱 실행에는 필요하지 않습니다.') from e
    path=Path(path);book=xlrd.open_workbook(str(path));sheet=book.sheet_by_index(0)
    header_index=next((i for i in range(min(20,sheet.nrows)) if all(h in sheet.row_values(i) for h in REQUIRED)),None)
    if header_index is None:raise ValueError('강좌검색 XLS의 열 제목을 찾을 수 없습니다.')
    preamble=' '.join(str(sheet.cell_value(i,j)) for i in range(header_index) for j in range(sheet.ncols))
    if not re.search(r'년도\s*:\s*2026학년도',preamble) or not re.search(r'학기\s*:\s*2학기',preamble):
        raise ValueError('파일 머리말에서 2026학년도 2학기를 확인하지 못했습니다.')
    header=sheet.row_values(header_index)
    rows=[(i+1,dict(zip(header,sheet.row_values(i)))) for i in range(header_index+1,sheet.nrows) if any(str(x).strip() for x in sheet.row_values(i))]
    metadata={'file_name':display_name or path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
              'sheet':sheet.name,'header_row':header_index+1,'data_rows':len(rows),'snapshot_date':None,
              'imported_at':datetime.now(timezone.utc).isoformat(timespec='seconds'),'preamble':preamble.strip()}
    return build_xls_catalog(rows,metadata)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file',type=Path)
    parser.add_argument('--output',type=Path,default=Path(__file__).with_name('courses_2026_2.json'))
    parser.add_argument('--display-name')
    args=parser.parse_args()
    try:
        catalog=convert_xls(args.file,args.display_name)
        args.output.write_text(json.dumps(catalog,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
        print(json.dumps(catalog['statistics'],ensure_ascii=False));print(args.output)
    except (ValueError,OSError,RuntimeError) as e:parser.exit(2,f'변환 오류: {e}\n')
