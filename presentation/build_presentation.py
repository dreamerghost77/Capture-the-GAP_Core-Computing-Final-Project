"""Build the editable Korean six-minute deck. Requires python-pptx and Pillow."""
from pathlib import Path
import json

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt
from pptx.oxml.xmlchemy import OxmlElement

ROOT=Path(__file__).parent
ASSETS=ROOT/'assets'
OUT=ROOT/'output'
FONT='Noto Sans CJK KR'
BG='F5F6F0'; INK='173D34'; MUTED='65786D'; GREEN='137D69'; LIGHT='E1EEE5'; GOLD='D5A04C'; WHITE='FFFFFF'; RED='AD574B'; LINE='CFDCD1'; DARK='123D34'
prs=Presentation();prs.slide_width=Inches(13.333333);prs.slide_height=Inches(7.5)
prs.core_properties.title='공강을 잡아라! — 시간표·목적·이동을 연결한 캠퍼스 추천'
prs.core_properties.subject='6분 프로젝트 발표 / 자료구조와 알고리즘 설계'
prs.core_properties.author='Capture-the-GAP 프로젝트'
NOTES=[]
TIMES=[20,35,35,40,45,40,60,55,30]


def color(s):return RGBColor.from_string(s)
def box(sl,x,y,w,h,fill=WHITE,line=None,radius=True):
    shape=sl.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid();shape.fill.fore_color.rgb=color(fill)
    if line:shape.line.color.rgb=color(line);shape.line.width=Pt(.8)
    else:shape.line.fill.background()
    if radius:
        try:shape.adjustments[0]=.12
        except Exception:pass
    return shape

def text(sl,x,y,w,h,txt,size=22,fill=INK,bold=False,align=None):
    sh=sl.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h));tf=sh.text_frame
    tf.word_wrap=True;tf.margin_left=0;tf.margin_right=0;tf.margin_top=0;tf.margin_bottom=0
    for i,line in enumerate(txt.split('\n')):
        p=tf.paragraphs[0] if i==0 else tf.add_paragraph();p.text=line;p.font.name=FONT;p.font.size=Pt(size);p.font.bold=bold;p.font.color.rgb=color(fill)
        p.space_after=Pt(4)
        if align is not None:p.alignment=align
        # Set East Asian typeface as well as Latin to keep Korean text editable.
        for r in p.runs:
            r.font.name=FONT
            rpr=r._r.get_or_add_rPr();ea=OxmlElement('a:ea');ea.set('typeface',FONT);rpr.append(ea)
    return sh

def line(sl,x1,y1,x2,y2,fill=GREEN,width=2,dash=False):
    sh=sl.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    sh.line.color.rgb=color(fill);sh.line.width=Pt(width)
    if dash:
        from pptx.enum.dml import MSO_LINE_DASH_STYLE
        sh.line.dash_style=MSO_LINE_DASH_STYLE.DASH
    return sh

def circle(sl,x,y,d,label,fill=LIGHT,ink=INK,size=20):
    sh=sl.shapes.add_shape(MSO_SHAPE.OVAL,Inches(x),Inches(y),Inches(d),Inches(d));sh.fill.solid();sh.fill.fore_color.rgb=color(fill);sh.line.fill.background()
    text(sl,x,y+d*.23,d,d*.6,label,size,ink,True,PP_ALIGN.CENTER)
    return sh

def image_fit(sl,path,x,y,w,h):
    im=Image.open(path);iw,ih=im.size;scale=min(w/iw,h/ih);nw,nh=iw*scale,ih*scale
    sl.shapes.add_picture(str(path),Inches(x+(w-nw)/2),Inches(y+(h-nh)/2),width=Inches(nw),height=Inches(nh))

def heading(sl,label,title,subtitle=None,dark=False):
    text(sl,.65,.42,11.8,.35,label,11,GOLD if dark else GREEN,True)
    text(sl,.65,.98,12,.8,title,30,WHITE if dark else INK,True)
    if subtitle:text(sl,.68,1.87,11.9,.6,subtitle,16,'BBD1C3' if dark else MUTED)

def new_slide(index,label,title,subtitle=None,dark=False,source=''):
    sl=prs.slides.add_slide(prs.slide_layouts[6]);sl.background.fill.solid();sl.background.fill.fore_color.rgb=color(DARK if dark else BG)
    if title:heading(sl,label,title,subtitle,dark)
    text(sl,.65,7.05,8,.2,'CAPTURE THE GAP  /  자료구조 · 알고리즘 프로젝트',9,'A8C3B3' if dark else MUTED)
    text(sl,11.95,7.02,.65,.3,f'{index:02d}',12,'A8C3B3' if dark else MUTED,align=PP_ALIGN.RIGHT)
    if index<=9:box(sl,.65,7.36,12.02*index/9,.035,GOLD if dark else GREEN,radius=False)
    if source:text(sl,.68,6.71,11.9,.25,source,9,'A8C3B3' if dark else MUTED)
    return sl

def note(sl,seconds,script):
    start=sum(n['seconds'] for n in NOTES);end=start+seconds
    stamp=lambda n:f'{n//60:02d}:{n%60:02d}'
    body=f'{stamp(start)}–{stamp(end)} | 목표 {seconds}초\n\n{script}'
    sl.notes_slide.notes_text_frame.text=body
    NOTES.append({'slide':len(NOTES)+1,'seconds':seconds,'time':f'{stamp(start)}–{stamp(end)}','script':script})


# 1 — the project and its central question
s=new_slide(1,'','',dark=True,source='구현 기준 c2c5160 · 시연 입력은 공개 강좌와 시연용 선호도 설정을 사용')
text(s,.7,.55,7,.4,'서울대학교 관악캠퍼스 · 개인화 공강 계획',14,'BDD7C6')
text(s,.68,1.48,7.1,1.1,'공강을 잡아라!',44,WHITE,True)
text(s,.72,2.92,6.4,1.4,'시간표와 목적을 연결하는\n캠퍼스 동선 추천',29,WHITE,True)
text(s,.75,5.15,6.3,.8,'“다음 수업 전, 어디서 무엇을 할 수 있을까?”',19,'BDD7C6')
box(s,8.05,1.0,4.6,5.3,LIGHT)
image_fit(s,ASSETS/'route_map.png',8.2,1.25,4.3,3.9)
text(s,8.4,5.46,3.9,.45,'DIJKSTRA + DYNAMIC PROGRAMMING',10,GREEN,True)
note(s,20,'안녕하세요. 저희 프로젝트는 서울대학교 관악캠퍼스에서 시간표와 이동 동선, 공강의 목적을 함께 고려해 장소를 추천하는 ‘공강을 잡아라’입니다. 이번 발표에서는 기능을 나열하기보다, 학생의 일상적인 고민을 어떤 자료구조와 알고리즘 문제로 바꾸었는지 설명하겠습니다.')

# 2 — problem definition
s=new_slide(2,'01  문제 정의','공강 100분이, 활동 100분은 아니다','같은 빈 시간도 출발 강의실·다음 수업·사용 목적에 따라 가치가 달라집니다.')
for x,num,title,body in [(.7,'01','동선','어디에서 출발하고\n어디로 돌아가야 하는가?'),(4.83,'02','목적','식사·공부·휴식을\n얼마나 할 것인가?'),(8.96,'03','개인차','집중도와 이동 중\n무엇이 더 중요한가?')]:
    box(s,x,2.62,3.67,2.27,WHITE,LINE);text(s,x+.23,2.85,1,.4,num,17,GREEN,True);text(s,x+.23,3.4,3.2,.5,title,23,INK,True);text(s,x+.23,4.0,3.22,.8,body,17,MUTED)
box(s,.72,5.38,11.86,.9,LIGHT)
text(s,.98,5.62,11.3,.5,'목표  다음 수업에 도착할 수 있는 범위에서, 목적에 가장 잘 맞는 장소를 고른다.',20,INK,True)
note(s,35,'관악캠퍼스에서는 공강이 한 시간 반 있어도 멀리 이동하면 실제로 쓸 수 있는 시간은 줄어듭니다. 도서관이 공부하기 좋아도 다음 수업과 반대 방향이면 적절한 선택이 아닐 수 있습니다. 또 같은 공강이라도 어떤 학생은 식사와 공부를 나누고 싶고, 다른 학생은 한곳에서 쉬고 싶습니다. 그래서 문제를 단순한 주변 장소 검색보다 구체적으로 정의했습니다. 다음 수업에 늦지 않는다는 조건을 먼저 만족시키고, 그 안에서 개인의 목적과 선호에 가장 잘 맞는 동선을 고르는 것입니다.')

# 3 — public source data vs models
s=new_slide(3,'02  데이터와 자료구조','서로 다른 자료를 하나의 그래프로 연결했다','자료를 많이 모으는 것만큼, 실제 사실과 추정값을 구분하는 것이 중요했습니다.',source='[1] 첨부 2026-2 강좌 XLS / [2] 고정 공개 지도 스냅샷 · © OpenStreetMap contributors, ODbL 1.0')
for x,n,title,desc in [(.72,'8,654','강좌 기록','요일·시간·강의실'),(4.9,'284','건물 기록','동 번호·대표 좌표'),(9.08,'997','지도 도형','보행로·도로·녹지')]:
    box(s,x,2.58,3.54,1.75,WHITE,LINE);text(s,x+.22,2.77,3.1,.7,n,35,GREEN,True);text(s,x+.23,3.54,3.05,.45,title+'  /  '+desc,12,MUTED)
for x,ttl,desc in [(.95,'원본 보존','JSON·CSV·출처·해시'),(5.0,'ID 사전으로 연결','해시맵 / 건물·호실·후보 구분'),(9.0,'그래프 생성','정점 + 인접 리스트')]:
    text(s,x,4.8,3.35,.45,ttl,22,INK,True);text(s,x,5.42,3.4,.45,desc,16,MUTED)
text(s,4.35,4.98,.5,.4,'→',23,GREEN);text(s,8.33,4.98,.5,.4,'→',23,GREEN)
text(s,.96,6.15,11.5,.4,'기본 화면의 건물 후보 113개  ·  전체 분류 후보 156개  ·  학내 시설 전수 수집은 미완료',14,MUTED)
note(s,35,'입력 자료는 첨부된 2026년 2학기 강좌 8,654개와 저장된 건물 284개, 지도 도형 997개입니다. 강좌 자료는 요일과 시각, 강의실로 정규화하고, 지도 자료는 건물과 경로로 나누었습니다. 이때 건물 이름 대신 고유 ID를 키로 하는 사전과 동 번호를 사용해 연결의 모호함을 줄였습니다. 원본과 출처, 해시도 보존했습니다. 특히 호실을 안다고 정확한 실내 좌표까지 안다고 가정하지 않았습니다. 현재 기본 화면의 후보는 건물 단위 113개이며, 모든 학내 시설과 과방을 수집한 상태는 아닙니다.')

# 4 — schedules become constraints
s=new_slide(4,'03  제약조건 설계','시간표를 “추천 가능한 시간”으로 바꾼다',source='[1, 3] 실제 3개 강좌 시연 화면 · 개인 일정도 같은 시간 구간으로 처리')
box(s,.7,2.1,5.4,4.37,WHITE,LINE);image_fit(s,ASSETS/'timetable.png',.82,2.2,5.16,4.14)
for y,num,ttl,body in [(2.25,'1','요일별 구간 정렬','강의 + 점심·저녁·개인 일정'),(3.52,'2','충돌과 미지정 정보 확인','겹침·위치 미정은 사용자 확인'),(4.79,'3','20분 초과 공강만 추출','사용자가 정한 목적·분 배분 적용')]:
    circle(s,6.65,y,.45,num,size=15);text(s,7.32,y-.03,5.1,.48,ttl,23,INK,True);text(s,7.32,y+.58,5.0,.5,body,17,MUTED)
note(s,40,'다음은 시간표를 제약조건으로 바꾸는 과정입니다. 강의뿐 아니라 점심이나 약속처럼 사용자가 직접 추가한 일정도 같은 시간 구간으로 다룹니다. 요일별로 시작 시각을 정렬하고, 일정의 겹침이나 미지정 정보를 먼저 확인합니다. 정상적인 앞뒤 일정 사이에서 20분을 초과한 빈 시간만 공강으로 추출합니다. 강의실 위치가 미정이면 임의의 건물에 연결하지 않습니다. 사용자는 이 공강을 식사 40분, 공부 60분처럼 두 개에서 여덟 개의 목적으로 나눌 수 있습니다. 입력한 분의 합계를 공강 전체와 맞추고 나서 추천을 시작합니다.')

# 5 — weighted graph and shortest paths
s=new_slide(5,'04  알고리즘 ①  DIJKSTRA','이동은 직선거리가 아니라, 연결된 경로로 계산한다','정점 = 경로상의 점·건물 연결점    |    간선 가중치 = 추정 이동시간',source='[2, 3] 오른쪽은 저장된 실제 건물·도로 형상 · 왼쪽은 알고리즘 설명용 합성 그래프')
# Example weighted graph: direct edge 8, via 2+3=5.
line(s,1.45,3.38,4.55,3.38,'B4C5B8',2);text(s,2.65,2.92,1.0,.35,'8분',18,MUTED)
line(s,1.45,3.38,3.0,5.22,GREEN,4);line(s,3.0,5.22,4.55,3.38,GREEN,4)
text(s,1.38,4.32,.8,.4,'2분',18,GREEN,True);text(s,4.05,4.35,.8,.4,'3분',18,GREEN,True)
circle(s,1.0,2.93,.9,'A',GREEN,WHITE,23);circle(s,4.1,2.93,.9,'B',GREEN,WHITE,23);circle(s,2.55,4.77,.9,'C',GREEN,WHITE,23)
text(s,1.18,5.92,4.3,.4,'A → C → B = 5분',23,GREEN,True)
box(s,6.05,2.58,6.55,3.4,LIGHT);image_fit(s,ASSETS/'route_map.png',6.12,2.64,6.4,3.25)
text(s,6.15,6.12,6.3,.4,'비음수 가중치 · 최소 힙 · 필요한 출발점의 결과 재사용',14,MUTED)
note(s,45,'지도는 인접 리스트 형태의 가중 그래프로 바꾸었습니다. 간선의 가중치는 거리 자체가 아니라 추정 이동시간입니다. 그림의 합성 예시에서 A와 B가 직접 연결되어 있어도 8분이 걸린다면, C를 거치는 5분 경로가 더 빠릅니다. 간선마다 시간이 다르기 때문에 단순히 거친 간선 수를 세는 탐색만으로는 부족합니다. 모든 이동시간은 음수가 아니므로 최소 힙을 이용한 다익스트라를 선택했습니다. 필요한 출발점에서 구한 결과는 재사용해 장소 조합 비교에 활용합니다. 실제 계산은 저장된 도로와 보행로를 사용하지만, 자료에 연결 정보가 부족한 부분은 별도 접근 추정으로 구분합니다. 화면에는 실제 건물 윤곽과 경로 형상을 유지합니다.')

# 6 — scores and constraints
s=new_slide(6,'05  추천 기준','시간 조건을 먼저 만족하고, 개인의 기준으로 비교한다','“건물 평가”는 장소의 점수, “중요도”는 그 점수를 얼마나 반영할지입니다.')
box(s,.73,2.65,5.5,3.68,DARK)
text(s,1.0,2.98,4.95,.55,'이동 + 활동 + 준비 ≤ 공강',25,WHITE,True)
text(s,1.0,3.87,4.9,.7,'각 구간에서 최소 활동시간 확보\n마지막 구간에서 다음 강의실 복귀',19,'C8DFCF')
line(s,1.0,4.92,5.9,4.92,'567F6B',1)
text(s,1.0,5.27,4.95,.7,'시간이 부족한 후보는 점수와 관계없이 제외',20,WHITE,True)
text(s,6.82,2.71,5.5,.5,'기준별 점수 × 정규화한 중요도',23,INK,True)
labels=[('집중도',1/8),('쾌적함',0),('시설',5/8),('선호도',0),('이동시간',2/8)]
for i,(label,value) in enumerate(labels):
    y=3.5+i*.47;text(s,6.84,y,1.1,.32,label,14,MUTED);box(s,8.1,y+.04,3.65,.18,LIGHT,radius=False)
    if value:box(s,8.1,y+.04,3.65*value,.18,GREEN,radius=False)
    text(s,11.87,y-.02,.7,.35,f'{value*100:g}%',12,GREEN,align=PP_ALIGN.RIGHT)
text(s,6.84,6.06,5.73,.43,'시연 가중치 예시 · 빈 평가는 목적별 시설 기본값',13,MUTED)
note(s,40,'다익스트라는 이동시간을 알려주지만, 학생에게 가장 좋은 장소까지 결정하지는 않습니다. 그래서 먼저 이동과 활동, 수업 전 준비를 모두 충족하는 후보만 남깁니다. 그 뒤 집중도, 쾌적함, 시설, 선호도, 이동시간의 다섯 기준을 사용합니다. 건물 평가는 해당 장소가 얼마나 좋은지를 나타내고, 중요도는 그 기준을 얼마나 중시하는지를 나타냅니다. 중요도를 합이 1이 되도록 정규화해 점수를 계산합니다. 직접 입력한 평가는 우선 적용하고, 비어 있는 평가는 공강 목적별 시설 기본값으로 채웁니다. 이 기본값은 실측 소음이나 좌석 확률이 아니라 추천을 위한 정책값입니다.')

# 7 — exact layered dynamic programming
s=new_slide(7,'06  알고리즘 ②  DYNAMIC PROGRAMMING','여러 목적은, 전체 동선으로 최적화한다','첫 구간에서 가장 높은 점수를 고르면, 뒤 구간을 실행하지 못할 수 있습니다.',dark=True,source='[3] 설명용 합성 예시: 최소 활동 5분, 실내 여유 0분 · 실제 시설·이동시간과 무관')
text(s,2.18,2.52,3,.4,'공부 10분',20,WHITE,True,PP_ALIGN.CENTER);text(s,7.25,2.52,3,.4,'휴식 20분',20,WHITE,True,PP_ALIGN.CENTER)
line(s,4.3,3.72,8.8,3.72,'6F8F7F',1,dash=True);line(s,4.3,3.72,8.8,5.0,RED,2,dash=True);line(s,4.3,5.0,8.8,5.0,'67CEAA',4)
box(s,2.3,3.22,2.0,.95,'466554');text(s,2.48,3.43,1.65,.5,'X  100점',20,WHITE,True)
box(s,2.3,4.52,2.0,.95,GREEN);text(s,2.48,4.73,1.65,.5,'Y    80점',20,WHITE,True)
box(s,8.8,3.22,2.0,.95,'466554');text(s,8.98,3.43,1.65,.5,'X',20,WHITE,True)
box(s,8.8,4.52,2.0,.95,GREEN);text(s,8.98,4.73,1.65,.5,'Y  100점',20,WHITE,True)
text(s,5.0,3.08,3.2,.4,'X에 머물면 복귀 30분',13,'E0A398',align=PP_ALIGN.CENTER)
text(s,5.35,4.01,2.5,.4,'X → Y 이동 30분',13,'E0A398',align=PP_ALIGN.CENTER)
text(s,5.13,5.18,2.8,.4,'Y → Y 이동 0분',17,'84DEBC',True,PP_ALIGN.CENTER)
text(s,.8,5.96,11.8,.5,'각 구간·도착 장소별 최고 누적 가치를 저장  →  다음 구간으로 가능한 전이만 비교',19,WHITE,True)
text(s,.82,6.47,11.65,.25,'고정한 시간 배분과 선택 후보 안에서 최적 조합 · 핵심 전이 비교 O(KP²), K: 구간 수 / P: 후보 수',11,'BDD7C6')
note(s,60,'여러 목적을 넣으면서 가장 중요한 설계 문제가 생겼습니다. 각 구간을 독립적으로 추천하면 전체 동선이 불가능할 수 있다는 것입니다. 이 합성 예시에서는 공부 점수가 X가 100점, Y가 80점입니다. 첫 구간만 보면 X를 고릅니다. 하지만 X에서 Y로 가는 데 30분이 걸리고, X에서 바로 강의실로 복귀하는 데도 30분이 걸리면, 남은 20분 구간을 만족할 수 없습니다. 반면 Y에서 공부한 뒤 같은 Y에서 쉬면 구간 간 이동은 0분이므로 전체 일정이 가능합니다. 이를 해결하기 위해 각 구간과 도착 장소를 상태로 하는 동적 계획법을 사용했습니다. 이전 구간의 가능한 상태들에서 현재 장소로 이동했을 때의 가치까지 합쳐 최고값을 저장합니다. 시간 경계가 이미 고정되어 있어, 같은 장소에 도착한 두 경로는 누적 가치가 높은 것만 남길 수 있습니다. 따라서 모든 조합을 끝까지 나열하지 않고도, 사용자가 정한 시간 배분과 선택한 후보 안에서 최적의 전체 조합을 찾습니다.')

# 8 — verified execution case
s=new_slide(8,'07  실제 실행 결과','100분 공강 → 식사 40분 + 공부 60분','25동 101호 → 자하연식당 → 중앙도서관 → 24동 207호',source='[3] 실제 강좌·지도 + 시연용 설정의 추정 결과 / 후보 3곳, 최소 활동 10분, 수업 전 여유 5분')
box(s,.72,2.52,4.1,3.88,WHITE,LINE)
text(s,1.0,2.84,3.55,.4,'사용자가 입력한 시간',19,MUTED,True)
box(s,1.0,3.52,3.53,.83,LIGHT);text(s,1.22,3.73,3.1,.5,'식사      40분',27,GREEN,True)
box(s,1.0,4.58,3.53,.83,LIGHT);text(s,1.22,4.79,3.1,.5,'공부      60분',27,GREEN,True)
text(s,1.03,5.81,3.46,.35,'합계 100분 · 이동 포함',16,MUTED)
box(s,5.05,2.52,7.55,2.45,LIGHT);image_fit(s,ASSETS/'route_map.png',5.12,2.57,7.4,2.35)
for x,n,label in [(5.18,'19.4분','총 이동'),(7.77,'75.6분','실제 활동'),(10.35,'12:25','강의실 도착')]:
    text(s,x,5.25,2.2,.65,n,30,GREEN,True);text(s,x,5.99,2.2,.4,label,15,MUTED)
# Explicit accounting: displayed movement/activity are rounded independently but sum here is exact to 0.1.
text(s,.83,6.45,11.6,.25,'100분 = 이동 19.4분 + 활동 75.6분 + 준비 5분   |   목적별 입력 시간에 이동시간도 포함',12,MUTED)
note(s,55,'이제 실제 실행 결과입니다. 공개 강좌 세 개로 만든 시간표에서 월요일 10시 50분부터 12시 30분까지 100분 공강을 선택했습니다. 비교 후보는 자하연식당과 중앙도서관, 관정도서관 세 곳입니다. 식사에 40분, 공부에 60분을 배분하고 최소 활동시간은 각 구간 10분, 수업 전 여유는 5분으로 설정했습니다. 시연에서는 시설과 이동시간에 높은 중요도를 주었습니다. 결과는 자하연식당에서 식사한 뒤 중앙도서관에서 공부하는 동선입니다. 이동 약 19.4분, 실제 활동 약 75.6분, 준비 5분으로 합이 100분이 됩니다. 다음 강의실에는 12시 25분 도착하도록 계산됩니다. 식사 40분을 입력했다고 40분 내내 식사하는 것은 아닙니다. 그 구간으로 이동하는 시간도 포함되기 때문입니다. 화면에서 입력한 시간과 실제 체류시간을 구분해 보여주는 이유입니다. 이 결과는 실시간 길찾기나 학생의 실제 이동 기록이 아니라 저장 자료를 사용한 모델 추정입니다.')

# 9 — outcomes, limits and next work
s=new_slide(9,'08  성과와 한계','시간표·목적·이동을 연결해 실행 가능한 계획을 만든다','알고리즘의 최적성과, 입력 데이터의 정확성은 별도로 검증해야 합니다.',source='[3] 160개 자동 테스트 재실행 통과 · 로컬/Pages 브라우저 검증 · 현장 사용자 효과 검증은 미실시')
for x,title,body in [(.75,'구현 성과','개인 일정과 분 단위 다목적 계획\n실제 지도 형상을 유지한 경로\n브라우저 저장 · Pages 실행 지원'),(4.93,'현재 한계','보행 속도·접근·실내 이동은 추정\n전수 시설·과방 수집 미완료\n운영시간·권한·실시간 좌석 미반영'),(9.1,'다음 검증','실제 보행시간과 예측 오차 측정\n연결·출입 정보를 현장 보완\n사용자 평가로 추천 효과 확인')]:
    box(s,x,2.72,3.48,2.95,WHITE,LINE);text(s,x+.2,2.99,3.08,.5,title,23,GREEN,True);text(s,x+.2,3.84,3.13,1.5,body,16,MUTED)
box(s,.76,6.0,11.82,.49,LIGHT);text(s,.92,6.07,11.5,.35,'핵심: 다익스트라로 이동시간을 구하고, 동적 계획법으로 목적들의 전체 동선을 선택한다.',17,INK,True)
note(s,30,'성과는 시간표, 개인 일정, 여러 목적의 분 단위 배분을 실제 지도 기반 추천으로 연결한 것입니다. 자동 테스트 160개와 브라우저 검증을 통과했습니다. 다만 보행 속도와 실내 이동은 추정이며, 시설 전수 수집과 현장 사용자 검증은 남아 있습니다. 다음에는 실제 보행시간과 예측 오차를 측정하고 연결 정보를 보완하겠습니다. 핵심은 다익스트라로 이동시간을 구하고, 동적 계획법으로 목적들의 전체 동선을 선택한 것입니다. 감사합니다.')

# Source appendix, outside the timed six-minute presentation.
s=new_slide(10,'APPENDIX  출처·검증','발표의 수치와 실행 결과는 어디에서 왔는가?')
refs=[
 ('[1] 강좌 자료','첨부 26-2_강좌검색.xls → courses_2026_2.json\n8,654개 강좌 · 원본 상태와 미지정 정보 보존','COURSE_DATA.md'),
 ('[2] 지리 자료','sesepark/snu-ieum 고정 스냅샷 → gwanak_snapshot.json\n284개 건물 · 997개 도형 / © OpenStreetMap contributors · ODbL 1.0','CAMPUS.md / data/campus_sources/acquisition.json'),
 ('[3] 구현·시연·검증','구현 기준 c2c5160 / 실제 강좌 + 시연용 선호도\n시연 입력·결과: presentation/assets/demo_{settings,result}.json','campus_routing.py / campus_auto.py / campus_segments.py / test_*.py')]
for i,(title,desc,path) in enumerate(refs):
    y=2.15+i*1.36;text(s,.78,y,11.8,.4,title,20,GREEN,True);text(s,.8,y+.46,11.6,.68,desc,15,MUTED);text(s,.82,y+1.11,11.4,.22,path,10,MUTED)
text(s,.8,6.46,11.8,.3,'소스: github.com/dreamerghost77/Capture-the-GAP_Core-Computing-Final-Project  ·  발표자료 작성 2026-12-03',10,MUTED)
s.notes_slide.notes_text_frame.text='본편 9장, 목표 6분 종료 후 필요할 때 참고하는 출처 부록입니다. 실시간 네이버 지도 수집, 학내 시설 전수 수집, 학생 대상 효과 검증을 완료했다고 설명하지 않습니다. 자료의 세부 출처·원본 해시는 저장소의 출처 문서를 확인하세요.'

OUT.mkdir(exist_ok=True)
path=OUT/'Capture_the_GAP_6min.pptx';prs.save(path)
lines=['# 공강을 잡아라! — 6분 발표 대본','', '본편 9장, 총 6분(360초). 마지막 출처 부록은 발표 시간에서 제외합니다. 목표 시간은 연습용 배분이며 말하는 속도에 따라 조절하세요. 발표자 노트에도 같은 대본을 넣었습니다.','']
for n in NOTES:
    lines += [f"## {n['slide']}장 · {n['time']} ({n['seconds']}초)",'',n['script'],'']
lines += ['## 예상 질문과 답변','',
'**Q. 왜 다익스트라를 썼나요?**  이동 간선의 비용이 서로 다르고 음수가 없기 때문입니다. 필요한 출발점의 최단시간을 캐시하며, 최소 힙 구현의 1회 시간복잡도는 통상 O((V+E) log V)입니다.','',
'**Q. 왜 여러 목적에서는 동적 계획법이 필요한가요?**  각 구간의 장소를 독립적으로 고르면 이동 또는 최종 복귀가 불가능할 수 있습니다. 고정한 시간 배분에서 구간·장소별 최고 누적 가치를 저장합니다. 핵심 전이 비교는 O(KP²)이며, K는 구간 수, P는 선택 후보 수입니다. 실제 구현은 경로 복원과 최단시간 계산 비용도 있습니다.','',
'**Q. 무엇에 대해 최적인가요?**  사용자가 정한 목적 순서·시간 배분, 선택 후보, 저장된 그래프와 점수 모델 안에서 최적입니다. 시간 배분 자체나 모든 미수집 시설, 실제 캠퍼스 상황까지 최적화했다는 뜻은 아닙니다.','',
'**Q. 입력한 40분은 실제 활동 40분인가요?**  아닙니다. 입력은 이동을 포함한 구간 배분입니다. 마지막 구간에는 강의실 복귀와 수업 준비 여유도 포함합니다. 실행 결과의 실제 체류시간을 별도로 확인합니다.','',
'**Q. 지도와 좌석 정보는 실시간인가요?**  지도는 고정 공개 스냅샷이고 경로는 추정 모델입니다. 실시간 좌석·소음·운영시간·이용권한은 기본 추천에 반영하지 않습니다. 호실 위경도를 임의로 생성하지 않습니다.','',
'**Q. 실제 학생에게 도움이 된다는 결과가 있나요?**  현재 검증은 자동 테스트와 브라우저 동작 검증입니다. 사용자 연구에 따른 만족도 향상이나 시간 절감률은 아직 측정하지 않았습니다.','',
'**Q. 네이버 지도에서 직접 수집했나요?**  이번 구현의 기본 지리 데이터는 공개 저장소에 보존된 공식 지도 사실과 OpenStreetMap 스냅샷입니다. 네이버 실시간 길찾기 API를 수집·계산에 사용한 결과가 아닙니다.','',
'## 시연 메모','',
'앱에서 `presentation/assets/demo_settings.json`을 설정 가져오기로 읽고 월요일 첫 공강의 추천을 누르면 같은 입력으로 재현할 수 있습니다. 선택 건물은 3곳, 시설 5·이동시간 2·집중도 1(나머지 0), 최소 활동 10분, 준비 5분입니다. 이동 19.4037분, 실제 활동 75.5963분, 강의실 도착 12:25가 계산됩니다. 결과는 모델 추정이며 각 표시값은 반올림됩니다.','',
'## 출처','',
'- 저장소: https://github.com/dreamerghost77/Capture-the-GAP_Core-Computing-Final-Project',
'- 강좌: `COURSE_DATA.md`, 첨부 XLS / https://sugang.snu.ac.kr/',
'- 지도: `CAMPUS.md`, `data/campus_sources/acquisition.json`, https://github.com/sesepark/snu-ieum',
'- 지도 저작자 표시: © OpenStreetMap contributors, ODbL 1.0 / https://www.openstreetmap.org/copyright',
'- 구현 기준: `c2c5160`; 자료 작성: 2026-12-03; 시연 증거: `assets/demo_result.json`.','']
(OUT/'speaker_notes_ko.md').write_text('\n'.join(lines),encoding='utf-8')
(ROOT/'timing.json').write_text(json.dumps(NOTES,ensure_ascii=False,indent=2),encoding='utf-8')
print(path)
print('Main slides:',len(NOTES),'seconds:',sum(n['seconds'] for n in NOTES),'total slides:',len(prs.slides))
