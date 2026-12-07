/* Compact timetable → chosen buildings → personal weighted recommendations. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const TASKS = Object.fromEntries(Object.entries(window.GapPurposes).map(([key,value])=>[key,value.label]));
  const CRITERIA = {quiet:'집중도',uncrowded:'쾌적함',facility:'시설',preference:'선호도',travel:'이동시간'};
  const DAYS = ['월','화','수','목','금','토','일'];
  const KEY = 'gap-simple-v1';
  const defaults = () => ({timetable:{course_ids:[],session_choices:{},overrides:{},personal_events:[]},selected:[],ratings:{},weights:{quiet:3,uncrowded:2,facility:3,preference:2,travel:2},gaps:{},visits:[],useHistory:true});
  const finite = (v, min, max) => typeof v === 'number' && Number.isFinite(v) && v >= min && v <= max;
  const num = value => Number(value).toFixed(1).replace(/\.0$/, '');
  const time = minutes => {const n = Math.round(minutes);return `${String(Math.floor(n/60)).padStart(2,'0')}:${String(n%60).padStart(2,'0')}`;};
  function normalize(raw) {
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) throw Error('설정 파일의 형식을 확인하세요.');
    const out = defaults(), t = raw.timetable || {};
    if (!Array.isArray(t.course_ids) || t.course_ids.length > 50 || t.course_ids.some(id => typeof id !== 'string' || id.length > 180)) throw Error('시간표 강좌 목록을 확인하세요.');
    out.timetable.course_ids = [...new Set(t.course_ids)];
    for (const id of out.timetable.course_ids) {
      if (typeof t.session_choices?.[id] === 'string') out.timetable.session_choices[id] = t.session_choices[id].slice(0,100);
      const override = t.overrides?.[id];
      if (!override || !['custom','no_weekly'].includes(override.mode)) continue;
      if (override.mode === 'no_weekly') {out.timetable.overrides[id] = {mode:'no_weekly'};continue;}
      if (!Array.isArray(override.meetings) || !override.meetings.length || override.meetings.length > 20) throw Error('직접 입력한 수업 시간을 확인하세요.');
      out.timetable.overrides[id] = {mode:'custom',meetings:override.meetings.map(m => {
        if (!Number.isInteger(m.weekday) || !finite(m.weekday,0,6) || !/^\d\d:\d\d$/.test(m.start) || !/^\d\d:\d\d$/.test(m.end) || typeof m.room !== 'string' || m.room.length > 100) throw Error('수업 시간·강의실 형식을 확인하세요.');
        return {weekday:m.weekday,start:m.start,end:m.end,room:m.room};
      })};
    }
    const events=t.personal_events || [], seen=new Set();
    if(!Array.isArray(events)||events.length>100)throw Error('개인 일정은 최대 100개입니다.');
    const validClock=value=>{if(typeof value!=='string'||!/^\d\d:\d\d$/.test(value))return false;const [h,m]=value.split(':').map(Number);return h<=23&&m<=59||h===24&&m===0;};
    out.timetable.personal_events=events.map(e=>{
      if(!e||typeof e.id!=='string'||!/^[A-Za-z0-9_-]{1,80}$/.test(e.id)||seen.has(e.id)||typeof e.title!=='string'||!e.title.trim()||e.title.length>80)throw Error('개인 일정 이름과 ID를 확인하세요.');seen.add(e.id);
      if(!Array.isArray(e.weekdays)||!e.weekdays.length||e.weekdays.length>7||new Set(e.weekdays).size!==e.weekdays.length||e.weekdays.some(d=>!Number.isInteger(d)||d<0||d>6)||!validClock(e.start)||!validClock(e.end)||e.start>=e.end)throw Error('개인 일정의 반복 요일·시간을 확인하세요.');
      const room=e.room||'',place=e.place_id||'',kind=e.kind||'personal';if(typeof room!=='string'||room.length>160||typeof place!=='string'||place.length>160||(place&&!/^[A-Za-z0-9_.:/-]+$/.test(place))||!['lunch','dinner','personal'].includes(kind))throw Error('일정 장소·종류를 확인하세요.');
      return {id:e.id,title:e.title.trim(),weekdays:[...e.weekdays].sort((a,b)=>a-b),start:e.start,end:e.end,room,place_id:place,kind};
    });
    if (raw.selected !== undefined && (!Array.isArray(raw.selected) || raw.selected.length > 400 || raw.selected.some(id => typeof id !== 'string' || id.length > 160))) throw Error('선택한 건물 목록을 확인하세요.');
    out.selected = [...new Set(raw.selected || [])];
    for (const [id, scores] of Object.entries(raw.ratings || {}).slice(0,400)) {
      if (!scores || typeof scores !== 'object' || Array.isArray(scores)) throw Error('건물 평가 형식을 확인하세요.');
      const values = {};
      for (const key of Object.keys(CRITERIA).filter(k => k !== 'travel')) {
        if (scores[key] === undefined) continue;
        if (!finite(scores[key],0,5)) throw Error('건물 평가는 0~5점으로 입력하세요.');
        values[key] = scores[key];
      }
      out.ratings[id] = values;
    }
    if (raw.weights) for (const key of Object.keys(CRITERIA)) {
      if (!finite(raw.weights[key],0,5)) throw Error('기준 중요도는 0~5 사이로 설정하세요.');
      out.weights[key] = raw.weights[key];
    }
    for (const [id,g] of Object.entries(raw.gaps || {}).slice(-300)) {
      if (id.length <= 500 && Object.hasOwn(TASKS,g?.task) && finite(g.min_activity,1,480) && finite(g.buffer,0,120)) {
        out.gaps[id] = {task:g.task,min_activity:g.min_activity,buffer:g.buffer};
        if(g.segments!==undefined){
          if(!Array.isArray(g.segments)||g.segments.length<2||g.segments.length>8||g.segments.some(s=>!s||!Object.hasOwn(TASKS,s.task)||(Object.hasOwn(s,'minutes')?(!Number.isInteger(s.minutes)||!finite(s.minutes,1,1440)):!validClock(s.end_time))))throw Error('공강 분할 설정을 확인하세요.');
          out.gaps[id].segments=g.segments.map(s=>Object.hasOwn(s,'minutes')?{minutes:s.minutes,task:s.task}:{end_time:s.end_time,task:s.task});
        }
      }
    }
    if(raw.useHistory!==undefined && typeof raw.useHistory!=='boolean')throw Error('기록 반영 설정을 확인하세요.');
    out.useHistory=raw.useHistory??true;
    if(raw.visits!==undefined){
      if(!Array.isArray(raw.visits)||raw.visits.length>200)throw Error('이용 기록은 최대 200개입니다.');
      out.visits=raw.visits.map(v=>{
        if(!v||typeof v.place_id!=='string'||v.place_id.length>160||!Object.hasOwn(TASKS,v.task)||!finite(v.rating,0,5)||typeof v.date!=='string'||!Number.isFinite(Date.parse(v.date)))throw Error('이용 기록을 확인하세요.');
        return {place_id:v.place_id,task:v.task,rating:v.rating,date:v.date};
      });
    }
    return out;
  }
  let state = defaults(), schedule = null, buildings = [], courses = new Map(), ready = false;
  let generation = 0, scheduleGeneration = 0, searchGeneration = 0, searchTimer, pageNumber = 1, pages = 1, activeGapId = null, mapData=null, mapPlan=null, mapResolution=null, mapExtent='route';
  try {
    const saved = localStorage.getItem(KEY);
    if (saved) state = normalize(JSON.parse(saved));
    else {
      const old = JSON.parse(localStorage.getItem('gap-timetable-v1') || 'null');
      if (old?.timetable) state = normalize({timetable:old.timetable,gaps:old.gaps});
    }
  } catch { $('saveStatus').textContent = '저장된 설정을 읽지 못했어요'; }
  function notice(text='', error=false) {$('notice').hidden = !text;$('notice').textContent = text;$('notice').classList.toggle('error',error);}
  function persist() {
    try {localStorage.setItem(KEY,JSON.stringify(state));$('saveStatus').textContent = '자동 저장됨';}
    catch {$('saveStatus').textContent = '저장·도움말에서 파일로 보관하세요';}
  }
  async function api(url, data) {
    if (window.GapPagesClient) return window.GapPagesClient.request(url,data);
    const r = await fetch(url,data === undefined ? {} : {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
    const body = await r.json();
    if (!r.ok) throw Error(body.error || '요청을 처리하지 못했어요.');
    return body;
  }
  function tab(name, navigate=true) {
    for (const key of ['schedule','places']) {const active = key === name;$(key+'Panel').hidden = !active;$(key+'Tab').classList.toggle('active',active);$(key+'Tab').setAttribute('aria-pressed',String(active));}
    const path = window.GapPagesClient ? window.GapPagesClient.viewUrl(name) : name === 'places' ? '/settings' : '/';
    if (navigate && location.pathname+location.search !== path) history.pushState(null,'',path);
  }
  const isSettingsPage=()=>window.GapPagesClient ? window.GapPagesClient.isSettingsPage() : location.pathname.startsWith('/settings');
  window.addEventListener('popstate',()=>tab(isSettingsPage()?'places':'schedule',false));
  tab(isSettingsPage()?'places':'schedule',false);
  function invalidate() {generation++;$('recommendations').hidden = true;$('recommendations').replaceChildren();}
  const goal = g => {
    const v=state.gaps[g.id] || {task:'study',min_activity:20,buffer:5};
    if(v.segments?.some(s=>!Object.hasOwn(s,'minutes'))){
      let previous=minuteOf(g.start_time);
      v.segments=v.segments.map(s=>{const end=minuteOf(s.end_time),duration=end-previous;previous=end;return {minutes:duration,task:s.task};});
    }
    return v;
  };
  const display = p => p.building_number ? `${p.building_number}동 · ${p.name}` : p.name;
  const meetingText = m => `${DAYS[m.weekday]} ${m.start}–${m.end} ${m.room || m.node_label || '강의실 미정'}`;
  function renderCourses() {
    $('courseCount').textContent = `${state.timetable.course_ids.length}개`;
    $('myCourses').innerHTML = state.timetable.course_ids.length ? state.timetable.course_ids.map(id => {
      const c = courses.get(id);if (!c) return `<div class="course-row"><span>강의를 확인해주세요.<small>${esc(id)}</small></span><button type="button" class="remove" data-remove-course="${esc(id)}" aria-label="강좌 삭제">×</button></div>`;
      const rows = state.timetable.overrides[id]?.meetings || c.effective_meetings || c.meetings || [];
      const shown = rows.length ? rows.map(meetingText).join(' / ') : '수업 시간 확인 필요';
      const editable = rows.length ? rows : [{weekday:0,start:'09:00',end:'10:00',room:''}];
      const field = (m,i) => `<div class="manual-meeting" data-meeting="${i}"><select aria-label="수업 요일" data-meeting-field="weekday">${DAYS.map((d,j)=>`<option value="${j}" ${m.weekday===j?'selected':''}>${d}</option>`).join('')}</select><input aria-label="수업 시작" data-meeting-field="start" type="time" value="${esc(m.start)}" required><input aria-label="수업 종료" data-meeting-field="end" type="time" value="${esc(m.end)}" required><input class="room" aria-label="강의실 동-호" data-meeting-field="room" placeholder="예: 25-101" maxlength="100" value="${esc(m.room||'')}"><button type="button" class="remove" data-delete-meeting aria-label="수업 시간 삭제">삭제</button></div>`;
      return `<div class="course-row"><div><strong>${esc(c.title)} <span class="muted">${esc(c.section)}분반</span></strong><small>${esc(c.professor || '')} · ${esc(c.code)}</small><small>${esc(shown)}</small>${c.session_options?.length?`<label class="small">실습반 <select data-session="${esc(id)}"><option value="">선택하세요</option>${c.session_options.map(s=>`<option ${state.timetable.session_choices[id]===s?'selected':''}>${esc(s)}</option>`).join('')}</select></label>`:''}<details class="course-options" data-course-editor="${esc(id)}"><summary>시간·강의실 수정</summary><div class="meeting-rows">${editable.map(field).join('')}</div><button type="button" class="text-button" data-add-meeting>+ 시간 추가</button> · <button type="button" class="text-button" data-save-meetings>수정 저장</button><div><button type="button" class="text-button" data-no-weekly>정기 주간수업 없음</button> · <button type="button" class="text-button" data-restore-course>원본으로 복원</button></div></details></div><button type="button" class="remove" data-remove-course="${esc(id)}" aria-label="${esc(c.title)} 삭제">×</button></div>`;
    }).join('') : '<div class="empty">이번 학기 듣는 강의를 검색해 담아보세요.</div>';
  }
  function renderSchedule() {
    renderCourses();renderPersonalEvents();
    const pending = schedule?.pending || [], conflicts = schedule?.conflicts || [];
    $('scheduleWarnings').innerHTML = [...pending.map(p => `<p class="warning">${esc(p.title)}: ${esc(p.message)}</p>`),...conflicts.map(c=>`<p class="warning">${DAYS[c.weekday]}요일 ${esc(c.first.title)} · ${esc(c.second.title)} 시간이 겹쳐요.</p>`)].join('');
    renderWeek();
    renderGaps();
  }
  function renderEventPlaces() {
    const selected=$('eventPlace').value;
    $('eventPlace').innerHTML='<option value="">아직 정하지 않음</option>'+(mapData?.places||[]).map(p=>`<option value="${esc(p.id)}">${esc(display(p))}</option>`).join('');
    $('eventPlace').options[0].textContent='아직 정하지 않음';$('eventPlace').value=selected;
  }
  function renderPersonalEvents() {
    $('personalCount').textContent=state.timetable.personal_events.length+'개';
    $('personalEvents').innerHTML=state.timetable.personal_events.map(e=>`<div class="personal-row"><button type="button" class="event-label" data-edit-event="${esc(e.id)}"><strong>${esc(e.title)}</strong><small>${e.weekdays.map(d=>DAYS[d]).join('·')} ${esc(e.start)}–${esc(e.end)} · ${esc(e.room||'장소 미정')}</small></button><button type="button" class="remove" data-delete-event="${esc(e.id)}" aria-label="${esc(e.title)} 일정 삭제">×</button></div>`).join('');
  }
  function editEvent(event) {
    if(!ready)return notice('캠퍼스 자료를 불러온 뒤 일정을 추가해주세요.');
    const e=event || {id:'',kind:'personal',title:'',weekdays:[0],start:'12:00',end:'13:00',place_id:''};
    $('eventId').value=e.id;$('eventKind').value=e.kind;$('eventTitle').value=e.title;$('eventStart').value=e.start;$('eventEnd').value=e.end;$('eventPlace').value=e.place_id||'';
    document.querySelectorAll('[data-event-day]').forEach(input=>input.checked=e.weekdays.includes(Number(input.value)));
    $('eventEditor').open=true;$('eventEditor').scrollIntoView({behavior:'smooth',block:'nearest'});$('eventTitle').focus();
  }
  $('eventDays').innerHTML='<legend>반복 요일</legend>'+DAYS.map((day,i)=>`<label><input type="checkbox" data-event-day value="${i}" ${i<5?'checked':''}>${day}</label>`).join('');
  document.querySelectorAll('[data-event-preset]').forEach(button=>button.addEventListener('click',()=>{
    const kind=button.dataset.eventPreset;editEvent({id:'',kind,title:kind==='lunch'?'점심':kind==='dinner'?'저녁':'',weekdays:kind==='personal'?[0]:[0,1,2,3,4],start:kind==='dinner'?'18:00':'12:00',end:kind==='dinner'?'19:00':'13:00',place_id:''});
  }));
  $('cancelEvent').addEventListener('click',()=>$('eventEditor').open=false);
  $('eventForm').addEventListener('submit',e=>{
    e.preventDefault();const weekdays=[...document.querySelectorAll('[data-event-day]:checked')].map(i=>Number(i.value));
    if(!weekdays.length)return notice('일정의 반복 요일을 하나 이상 고르세요.',true);
    if($('eventStart').value>=$('eventEnd').value)return notice('일정 종료는 시작보다 늦어야 합니다.',true);
    const ident=$('eventId').value;if(!ident&&state.timetable.personal_events.length>=100)return notice('개인 일정은 최대 100개입니다.',true);
    const place=(mapData?.places||[]).find(p=>p.id===$('eventPlace').value);
    const event={id:ident||('event-'+(crypto.randomUUID?.()||Date.now().toString(36))),kind:$('eventKind').value,title:$('eventTitle').value.trim(),weekdays,start:$('eventStart').value,end:$('eventEnd').value,place_id:place?.id||'',room:place?display(place):''};
    if(!event.title)return notice('일정 이름을 입력하세요.',true);
    const index=state.timetable.personal_events.findIndex(e=>e.id===ident);if(index<0)state.timetable.personal_events.push(event);else state.timetable.personal_events[index]=event;
    $('eventEditor').open=false;notice('일정을 저장했어요. 해당 시간을 제외해 공강을 다시 계산합니다.');rebuild();
  });
  $('personalEvents').addEventListener('click',e=>{
    const remove=e.target.closest('[data-delete-event]');if(remove){state.timetable.personal_events=state.timetable.personal_events.filter(x=>x.id!==remove.dataset.deleteEvent);rebuild();return;}
    const edit=e.target.closest('[data-edit-event]');if(edit)editEvent(state.timetable.personal_events.find(x=>x.id===edit.dataset.editEvent));
  });
  const minuteOf = text => {const [h,m]=text.split(':').map(Number);return h*60+m;};
  function courseColor(id) {
    const palette=[['#e5edfc','#385b8f'],['#f9e4db','#945b44'],['#e7e4f6','#67588b'],['#dfeee5','#416c54'],['#faefcf','#8b702d'],['#f3e2ed','#87526e']];
    let hash=0;for(const c of id)hash=(hash*31+c.charCodeAt(0))>>>0;return palette[hash%palette.length];
  }
  function layoutWeekMeetings(meetings) {
    const sorted=[...meetings].sort((a,b)=>minuteOf(a.start)-minuteOf(b.start)||minuteOf(a.end)-minuteOf(b.end));
    const groups=[];let group=[],until=-1;
    for(const m of sorted){if(group.length && minuteOf(m.start)>=until){groups.push(group);group=[];until=-1;}group.push(m);until=Math.max(until,minuteOf(m.end));}if(group.length)groups.push(group);
    return groups.flatMap(ms=>{const ends=[],items=[];for(const m of ms){let lane=ends.findIndex(end=>end<=minuteOf(m.start));if(lane<0)lane=ends.length;ends[lane]=minuteOf(m.end);items.push({m,lane});}return items.map(item=>({...item,lanes:ends.length}));});
  }
  function renderWeek() {
    const meetings=schedule?.meetings || {}, all=Object.values(meetings).flat();
    const dayCount=Math.max(5,...all.map(m=>m.weekday+1));
    const first=Math.floor(Math.min(540,...all.map(m=>minuteOf(m.start)))/60);
    const last=Math.ceil(Math.max(1080,...all.map(m=>minuteOf(m.end)))/60),span=(last-first)*60;
    const hours=Array.from({length:last-first},(_,i)=>first+i);
    const credits=(schedule?.selected_courses || []).reduce((sum,c)=>sum+(Number(c.credits)||0),0);
    $('scheduleCredits').textContent=`2026 · 2학기${all.length?` · ${num(credits)}학점`:''}`;
    let html=`<div class="week-grid" style="--week-days:${dayCount};--week-hours:${last-first}"><div class="grid-corner"></div>${DAYS.slice(0,dayCount).map(d=>`<div class="grid-day-label">${d}</div>`).join('')}<div class="grid-axis" aria-hidden="true">${hours.map(h=>`<span style="top:${(h-first)*60/span*100}%">${String(h).padStart(2,'0')}</span>`).join('')}</div>`;
    for(let day=0;day<dayCount;day++) {
      const gaps=(schedule?.gaps || []).map((g,i)=>({g,i})).filter(({g})=>g.weekday===day && g.applicable!==false);
      html+=`<div class="grid-day-column" aria-label="${DAYS[day]}요일">${gaps.map(({g,i})=>`<button type="button" class="week-gap ${activeGapId===g.id?'active':''}" data-week-gap="${i}" style="top:${(minuteOf(g.start_time)-first*60)/span*100}%;height:calc(${g.minutes/span*100}% - 2px)" aria-label="${DAYS[day]} ${esc(g.start_time)}–${esc(g.end_time)} ${g.minutes}분 공강 선택">${g.minutes>=35?`${g.minutes}분 공강`:'공강'}</button>`).join('')}${layoutWeekMeetings(meetings[String(day)] || []).map(({m,lane,lanes})=>{
        const [bg,ink]=m.kind==='personal'?['#f3e5cd','#876333']:courseColor(m.course_id);
        return `<button type="button" class="week-class ${m.kind==='personal'?'personal-block':''}" ${m.event_id?`data-week-event="${esc(m.event_id)}"`:''} data-week-course="${esc(m.course_id)}" style="--block-bg:${bg};--block-ink:${ink};top:${(minuteOf(m.start)-first*60)/span*100}%;height:calc(${(minuteOf(m.end)-minuteOf(m.start))/span*100}% - 2px);left:calc(${lane/lanes*100}% + 1px);width:calc(${100/lanes}% - 2px)" title="${esc(m.title)} · ${esc(m.start)}–${esc(m.end)} · ${esc(m.room || '강의실 미정')}" aria-label="${esc(m.title)} ${DAYS[day]} ${esc(m.start)}–${esc(m.end)} ${esc(m.node_label || m.room || '강의실 미정')} 수정"><strong>${esc(m.title)}</strong><small>${esc(m.room || '강의실 미정')}</small><time>${esc(m.start)}–${esc(m.end)}</time></button>`;
      }).join('')}</div>`;
    }
    $('weekSchedule').innerHTML=html+'</div>';
  }
  function segmentIssue(g,v) {
    if(!v.segments)return '';
    if(v.segments.some(s=>!Object.hasOwn(TASKS,s.task)||!Number.isInteger(s.minutes)||s.minutes<1||s.minutes>1440))return '각 목적의 시간은 1~1440분 정수로 입력하세요.';
    const sum=v.segments.reduce((a,s)=>a+s.minutes,0),difference=g.minutes-sum;
    return difference>0?`${difference}분 남았습니다. 각 목적에 사용할 시간을 더 배분하세요.`:difference<0?`${-difference}분 초과했습니다. 시간을 줄여주세요.`:'';
  }
  function segmentEditor(g,v) {
    if(!v.segments)return '<button type="button" class="text-button split-toggle" data-split-gap>+ 여러 목적으로 나누기</button>';
    const issue=segmentIssue(g,v),sum=v.segments.reduce((a,s)=>a+s.minutes,0);
    return `<div class="segment-editor"><div class="section-title"><strong>목적별 사용 시간</strong><button type="button" class="text-button" data-unsplit-gap>분할 해제</button></div>${v.segments.map((s,index)=>`<div class="segment-row" data-segment="${index}"><span>${index+1}</span><label class="segment-duration"><span class="sr-only">${index+1}목적 사용 시간</span><input type="number" min="1" max="1440" step="1" data-segment-minutes value="${esc(s.minutes)}" required><span>분</span></label><select data-segment-task aria-label="${index+1}구간 목적">${Object.entries(TASKS).map(([key,label])=>`<option value="${key}" ${s.task===key?'selected':''}>${label}</option>`).join('')}</select><button type="button" class="remove" data-remove-segment="${index}" aria-label="${index+1}구간 삭제">×</button></div>`).join('')}<p class="segment-total small" role="status">총 ${sum}분 / 공강 ${g.minutes}분${sum===g.minutes?' · 배분 완료':''}</p><button type="button" class="text-button" data-add-segment ${v.segments.length>=8?'disabled':''}>+ 구간 추가</button>${sum<g.minutes?'<button type="button" class="text-button" data-fill-segment>남은 시간 마지막 목적에 넣기</button>':''}<p class="small muted">각 목적에 몇 분을 쓸지 입력하세요. 이 시간에 장소 간 이동을 포함하고, 마지막 목적은 강의실 복귀와 수업 전 여유도 확보합니다.</p>${issue?`<p class="segment-error" role="status">${esc(issue)}</p>`:''}</div>`;
  }
  function renderGaps() {
    const gaps = schedule?.gaps || [];
    $('gapCount').textContent = gaps.length ? `${gaps.length}개` : '';
    $('gaps').innerHTML = gaps.length ? gaps.map((g,i) => {
      const v = goal(g);
      return `<article class="gap-row ${activeGapId===g.id?'selected':''}" data-gap-id="${esc(g.id)}"><div class="gap-main"><div class="gap-time"><strong><span class="day">${DAYS[g.weekday]}</span>${esc(g.start_time)}–${esc(g.end_time)}</strong><small>${g.minutes}분 · ${esc(g.previous.room || '?')} → ${esc(g.next.room || '?')}</small></div><select ${v.segments?'hidden':''} aria-label="${DAYS[g.weekday]} ${g.start_time} 공강 목적" data-gap-setting="task">${Object.entries(TASKS).map(([key,label])=>`<option value="${key}" ${v.task===key?'selected':''}>${label}</option>`).join('')}</select><button type="button" class="primary" data-recommend="${i}" ${g.applicable===false?'disabled':''}>추천</button></div>${g.applicable===false?'<p class="small muted">앞뒤 수업·일정의 장소를 설정하세요.</p>':''}<details><summary>시간 여유 설정</summary><div class="gap-settings"><label>최소 활동 <input aria-label="최소 활동" type="number" min="1" max="480" step="1" data-gap-setting="min_activity" value="${v.min_activity}">분</label><label>수업 전 여유 <input aria-label="수업 전 여유" type="number" min="0" max="120" step="1" data-gap-setting="buffer" value="${v.buffer}">분</label></div></details>${segmentEditor(g,v)}</article>`;
    }).join('') : `<div class="panel empty">${schedule?.pending?.length || schedule?.conflicts?.length ? '수업 시간·실습반을 확인하면 공강을 찾아드려요.' : state.timetable.course_ids.length || state.timetable.personal_events.length ? '20분을 초과한 공강이 없어요. 20분 이하의 빈 시간은 제외합니다.' : '강의나 개인 일정을 추가하면 20분을 초과한 공강을 찾아드려요.'}</div>`;
  }
  async function rebuild() {
    const token = ++scheduleGeneration;invalidate();schedule = null;renderSchedule();persist();
    try {
      const data = await api('/api/timetable',state.timetable);
      if (token !== scheduleGeneration) return;
      schedule = data;for (const c of data.selected_courses) courses.set(c.id,c);
      renderSchedule();persist();
    } catch (e) {if (token === scheduleGeneration) notice(e.message,true);}
  }
  async function search(page=1) {
    const token = ++searchGeneration, query = $('courseQuery').value.trim();
    if (!query) {$('courseSearchArea').hidden = true;return;}
    $('courseSearchArea').hidden = false;$('searchCount').textContent = '검색 중…';
    try {
      const data = await api('/api/catalog?' + new URLSearchParams({q:query,status:'설강',limit:'8',page:String(page)}));
      if (token !== searchGeneration) return;
      for (const c of data.courses) courses.set(c.id,{...courses.get(c.id),...c});
      pageNumber = data.page;pages = data.pages;$('searchCount').textContent = `${data.matched.toLocaleString()}개 강좌`;
      $('searchPage').textContent = `${data.page} / ${Math.max(1,data.pages)}`;$('prevPage').disabled = page<=1;$('nextPage').disabled = page>=pages;
      $('courseResults').innerHTML = data.courses.length ? data.courses.map(c => `<div class="search-hit"><div><strong>${esc(c.title)} · ${esc(c.section)}분반</strong><small>${esc(c.professor)} · ${esc(c.code)}</small><small>${esc(c.raw_time || '수업 시간 미정')}</small></div><button type="button" class="secondary" data-add-course="${esc(c.id)}" ${state.timetable.course_ids.includes(c.id)?'disabled':''}>${state.timetable.course_ids.includes(c.id)?'담음':'담기'}</button></div>`).join('') : '<p class="small muted">검색 결과가 없어요.</p>';
    } catch (e) {if (token === searchGeneration) {$('searchCount').textContent = '검색하지 못했어요.';notice(e.message,true);}}
  }
  function selectionCounts() {
    $('selectionBadge').textContent = state.selected.length;$('selectedCount').textContent = state.selected.length;
    $('chosenSummary').textContent = state.selected.length ? `선택한 ${state.selected.length}곳과 평가·중요도를 모든 공강에 적용합니다.` : '선택한 장소가 없습니다.';
    $('commonSettingsSummary').textContent=state.selected.length?`저장한 ${state.selected.length}개 건물의 평가·중요도를 모든 공강에서 공통으로 사용해요.`:'건물을 한 번 고르면 모든 공강에 같은 설정을 적용해요.';
  }
  function renderBuildings() {
    const query = $('buildingQuery').value.replace(/\s/g,'').toLowerCase();
    const found = buildings.filter(p => (display(p)).replace(/\s/g,'').toLowerCase().includes(query));
    $('buildingCount').textContent = `${buildings.length}개 후보`;
    $('buildingList').innerHTML = found.length ? found.map(p=>`<label class="building-option ${state.selected.includes(p.id)?'chosen':''}"><input type="checkbox" data-building="${esc(p.id)}" ${state.selected.includes(p.id)?'checked':''}><span>${esc(p.name)}</span>${p.building_number?`<small>${esc(p.building_number)}동</small>`:''}</label>`).join('') : '<p class="empty">일치하는 건물이 없어요.</p>';
    selectionCounts();
  }
  function historyRatings(){
    const grouped={};
    if(!state.useHistory)return grouped;
    for(const v of state.visits){
      if(!state.selected.includes(v.place_id))continue;
      const entries=grouped[v.task]??={};
      const a=entries[v.place_id]??={sum:0,count:0};a.sum+=v.rating/5;a.count++;
    }
    // Two neutral prior visits keep one observation from dominating the preference.
    return Object.fromEntries(Object.entries(grouped).map(([task,entries])=>[task,Object.fromEntries(Object.entries(entries).map(([id,a])=>[id,{preference:(1+a.sum)/(2+a.count)}]))]));
  }
  function renderHistory(){
    $('useHistory').checked=state.useHistory;
    $('visitPlace').innerHTML=state.selected.map(id=>`<option value="${esc(id)}">${esc(display(buildings.find(p=>p.id===id)||{name:id}))}</option>`).join('');
    $('visitTask').innerHTML=Object.entries(TASKS).map(([k,v])=>`<option value="${k}">${esc(v)}</option>`).join('');
    $('visitList').innerHTML=state.visits.length?state.visits.map((v,i)=>`<p>${esc(display(buildings.find(p=>p.id===v.place_id)||{name:v.place_id}))} · ${esc(TASKS[v.task])} · 만족도 ${v.rating}/5 · ${esc(new Date(v.date).toLocaleDateString('ko-KR'))} <button type="button" data-delete-visit="${i}" aria-label="이용 기록 삭제">삭제</button></p>`).reverse().join(''):'<p class="muted">아직 기록이 없어요. 이용한 뒤 만족도를 남겨보세요.</p>';
  }
  $('visitForm').addEventListener('submit',e=>{
    e.preventDefault();if(!$('visitPlace').value)return notice('먼저 비교할 건물을 선택하세요.',true);
    state.visits.push({place_id:$('visitPlace').value,task:$('visitTask').value,rating:Number($('visitRating').value),date:new Date().toISOString()});
    state.visits=state.visits.slice(-200);persist();invalidate();renderHistory();notice('이용 기록을 저장했어요. 다음 추천부터 반영됩니다.');
  });
  $('useHistory').addEventListener('change',e=>{state.useHistory=e.target.checked;persist();invalidate();});
  $('visitList').addEventListener('click',e=>{const b=e.target.closest('[data-delete-visit]');if(!b)return;state.visits.splice(Number(b.dataset.deleteVisit),1);persist();invalidate();renderHistory();});
  $('clearVisits').addEventListener('click',()=>{if(!confirm('이용 기록을 모두 삭제할까요?'))return;state.visits=[];persist();invalidate();renderHistory();});
  function renderRatings() {
    renderHistory();
    $('placeRatings').innerHTML = state.selected.length ? state.selected.map(id => {
      const p = buildings.find(p=>p.id===id);if (!p) return '';
      const scores = state.ratings[id] || {};
      return `<details class="rating-item" data-rating-id="${esc(id)}"><summary>${esc(display(p))}<small>${Object.keys(scores).length?'평가 '+Object.keys(scores).length+'개':'평가하기'}</small></summary><div class="rating-grid">${Object.entries(CRITERIA).filter(([k])=>k!=='travel').map(([key,label])=>`<label>${label}<input aria-label="${esc(p.name)} ${label}" data-rating="${key}" type="number" min="0" max="5" step="0.5" placeholder="기본" value="${scores[key] ?? ''}"></label>`).join('')}</div><button type="button" class="text-button" data-remove-building="${esc(id)}">비교에서 빼기</button></details>`;
    }).join('') : '<div class="empty">왼쪽 목록에서 갈 곳을 골라주세요.<br>선택한 건물만 여기에 모입니다.</div>';
  }
  function renderWeights() {
    $('weights').innerHTML = Object.entries(CRITERIA).map(([key,label])=>`<label class="weight-control"><span class="weight-heading">${label}<output id="weight-${key}"></output></span><input aria-label="${label} 중요도" type="range" min="0" max="5" step="1" data-weight="${key}" value="${state.weights[key]}"></label>`).join('');
    weightLabels();
  }
  function weightLabels() {
    const total = Object.values(state.weights).reduce((a,b)=>a+b,0);
    for (const key of Object.keys(CRITERIA)) $('weight-'+key).textContent = `${state.weights[key]} · ${total ? Math.round(state.weights[key]/total*100) : 0}%`;
    $('weightHint').textContent = total ? '이동시간을 높이면 가까운 곳을, 집중도를 높이면 집중도 평가가 높은 곳을 우선해요.' : '하나 이상의 중요도를 0보다 높여주세요.';
  }
  async function recommend(g) {
    if (!g || !ready || g.applicable === false) return;
    const gapRow = [...document.querySelectorAll('[data-gap-id]')].find(row=>row.dataset.gapId===g.id);
    const issue=segmentIssue(g,goal(g));if(issue)return notice(issue,true);
    const badTime = gapRow?.querySelector('input:invalid');
    if (badTime) {const details=badTime.closest('details');if(details)details.open=true;badTime.reportValidity();return;}
    const badRating = $('placeRatings').querySelector('input:invalid');
    if (badRating) {tab('places');badRating.closest('details').open = true;badRating.reportValidity();return;}
    activeGapId = g.id;invalidate();renderGaps();renderWeek();
    if (!state.selected.length) {notice('먼저 비교할 건물을 골라주세요.');tab('places');$('buildingQuery').focus();return;}
    if (!Object.values(state.weights).some(v=>v>0)) {notice('하나 이상의 중요도를 0보다 높여주세요.',true);tab('places');return;}
    tab('schedule');const token = generation, v = goal(g);
    notice('선택한 건물의 이동시간과 평가를 비교하고 있어요.');
    const buttons = [...document.querySelectorAll('[data-recommend]')];buttons.forEach(b=>b.disabled = true);
    const ratings = Object.fromEntries(state.selected.map(id=>[id,Object.fromEntries(Object.entries(state.ratings[id] || {}).map(([key,value])=>[key,value/5]))]));
    try {
      const data = await api('/api/campus/recommend',{mode:'automatic',start:g.previous.node_label,end:g.next.node_label,start_meeting:g.previous,end_meeting:g.next,weekday:g.weekday,start_time:g.start_time,end_time:g.end_time,...v,place_ids:state.selected,place_ratings:ratings,task_place_ratings:historyRatings(),ranking_weights:state.weights,limit:3});
      if (token !== generation) return;
      renderResult(g,data);notice();$('recommendations').scrollIntoView({behavior:'smooth',block:'nearest'});
    } catch (e) {if (token === generation) notice(e.message,true);}
    finally {renderGaps();}
  }
  function routeSvg(plan) {
    if(!mapData)return '<p>캠퍼스 지도 자료를 불러오지 못했어요.</p>';
    const W=760,H=390,aspect=Math.cos(37.46*Math.PI/180),geo=new Map(mapData.places.map(p=>[p.id,p]));
    const stops=plan.segments||[plan],markerIds=[mapResolution?.start?.place_id,...stops.map(s=>s.anchor_place_id||s.place_id),mapResolution?.end?.place_id];
    const grouped=new Map();markerIds.forEach((id,i)=>{const p=geo.get(id);if(!p)return;const entry=grouped.get(id)||{point:[p.lat,p.lng],labels:[],stopNumbers:[],name:p.name};if(i===0)entry.labels.push('출발');else if(i===markerIds.length-1)entry.labels.push('도착');else entry.stopNumbers.push(i);grouped.set(id,entry);});
    const markers=[...grouped.values()].map(m=>({point:m.point,label:[...m.labels,...(m.stopNumbers.length?[m.stopNumbers.join('·')+'. '+m.name]:[])].join(' / ')}));
    let points=Object.values(plan.path_coordinates||{}).flat().flat().concat(markers.map(m=>m.point));
    if(mapExtent==='campus')points=mapData.places.map(p=>[p.lat,p.lng]);
    if(!points.length)return '<p>이 경로의 지도 좌표가 없어요.</p>';
    const xs=points.map(p=>p[1]*aspect),ys=points.map(p=>p[0]),padding=mapExtent==='campus'?.0003:.00065;
    const x0=Math.min(...xs)-padding,x1=Math.max(...xs)+padding,y0=Math.min(...ys)-padding,y1=Math.max(...ys)+padding;
    const scale=Math.min((W-35)/(x1-x0),(H-35)/(y1-y0));
    const xy=p=>[W/2+(p[1]*aspect-(x0+x1)/2)*scale,H/2-(p[0]-(y0+y1)/2)*scale];
    const visible=ps=>ps.length&&Math.max(...ps.map(p=>p[1]*aspect))>=x0&&Math.min(...ps.map(p=>p[1]*aspect))<=x1&&Math.max(...ps.map(p=>p[0]))>=y0&&Math.min(...ps.map(p=>p[0]))<=y1;
    const coords=ps=>ps.map(p=>xy(p).join(',')).join(' ');
    const terrain=(mapData.paths||[]).filter(p=>p.kind==='green'&&visible(p.geometry)).map(p=>`<polygon points="${coords(p.geometry)}" fill="#e7eedc"/>`).join('');
    const roads=(mapData.paths||[]).filter(p=>p.kind!=='green'&&visible(p.geometry)).map(p=>`<polyline class="route-map-road" points="${coords(p.geometry)}" fill="none" stroke="${p.kind==='road'?'#d0d9d5':'#d6c19d'}" stroke-width="${p.kind==='road'?2.3:1.1}"/>`).join('');
    const buildings=(mapData.buildings||[]).map(p=>{
      const geometry=p.geometry,rings=geometry.type==='Polygon'?geometry.coordinates:geometry.type==='MultiPolygon'?geometry.coordinates.flat():[];
      const converted=rings.map(r=>r.map(([lng,lat])=>[lat,lng]));if(!visible(converted.flat()))return '';
      const d=converted.map(r=>'M'+r.map(point=>xy(point).join(',')).join(' L')+'Z').join(' ');
      return `<path class="route-map-building" d="${d}" fill="#c5d5cd" stroke="#96afa2" stroke-width=".7" fill-rule="evenodd"><title>${esc(p.name)}</title></path>`;
    }).join('');
    const connectors=new Set((plan.route_sources||[]).filter(e=>e.kind==='estimated_access_connector').map(e=>JSON.stringify(e.geometry)));
    const routes=Object.entries(plan.path_coordinates||{}).map(([side,parts])=>parts.map(line=>`<polyline class="route-direction" points="${coords(line)}" fill="none" stroke="${side==='inbound'?'#087969':'#b8792d'}" stroke-width="3.5" stroke-linejoin="round" ${connectors.has(JSON.stringify(line))?'stroke-dasharray="6 4"':''}/>`).join('')).join('');
    const labels=mapExtent==='route'?mapData.places.filter(p=>p.building_number&&visible([[p.lat,p.lng]])&&!markerIds.includes(p.id)).map(p=>{const [x,y]=xy([p.lat,p.lng]);return `<text x="${x}" y="${y}" text-anchor="middle" font-size="8" fill="#687e72">${esc(p.building_number)}</text>`;}).join(''):'';
    return `<svg class="route-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="실제 캠퍼스 건물 윤곽·도로·녹지 위의 추천 이동 경로"><defs><clipPath id="campusMapClip"><rect width="${W}" height="${H}" rx="10"/></clipPath></defs><g clip-path="url(#campusMapClip)">${terrain}${roads}${buildings}${labels}${routes}${markers.map(({point,label})=>{const [x,y]=xy(point);return `<circle cx="${x}" cy="${y}" r="5" fill="#fff" stroke="#087969" stroke-width="2"/><text x="${x>W-150?x-9:x+9}" y="${y-8}" text-anchor="${x>W-150?'end':'start'}" font-size="11" font-weight="600" fill="#234c40" paint-order="stroke" stroke="#fff" stroke-width="3">${esc(label)}</text>`;}).join('')}</g><text x="12" y="20" fill="#597265" font-size="11">N ↑</text></svg><p class="small">초록: 가는 길 · 갈색: 돌아오는 길 · 점선: 건물 접근 추정<br><a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">© OpenStreetMap contributors · ODbL 1.0</a> · 실제 건물·도로 형상, 이동시간은 추정</p>`;
  }
  function renderResult(g,data) {
    const plans = data.ranked_plans || [], best = plans[0];
    mapPlan=best;mapResolution=data.resolution;mapExtent='route';
    const title = `<div class="section-title"><div><h2>${DAYS[g.weekday]} ${esc(g.start_time)} 공강 추천</h2><p>${data.request.segments?'시간별 '+data.request.segments.length+'가지 목적':esc(TASKS[data.request.task])} · 직접 고른 ${state.selected.length}곳 비교</p></div><button type="button" id="adjustSelection" class="text-button">장소·기준 바꾸기 →</button></div>`;
    if (!best) {
      $('recommendations').innerHTML = title + `<div class="panel empty">${esc(data.segment_issue||(data.missing_bindings?.length?'앞뒤 강의실의 건물 위치를 확인해주세요.':'선택한 건물 중 시간 안에 이용할 수 있는 곳이 없어요.'))}<p class="small">다른 건물을 고르거나 최소 활동시간을 줄여보세요.</p>${(data.rejected || []).map(r=>`<p class="small">${esc(r.place)} · ${esc(r.reason)}</p>`).join('')}</div>`;
    } else if(best.segments) {
      $('recommendations').innerHTML=title+`<article class="best-result"><div><p class="eyebrow">전체 구간을 함께 비교한 동선</p><h3>${best.segments.length}가지 목적의 공강</h3><div class="metrics"><div><strong>${num(best.travel_minutes)}분</strong><small>총 이동</small></div><div><strong>${num(best.activity_minutes)}분</strong><small>총 활동</small></div><div><strong>${time(best.arrival_next)}</strong><small>다음 강의실 도착</small></div></div></div><div class="score"><strong>${num(best.score)}</strong><small>내 기준 점수 / 100</small></div></article><ol class="segment-results">${best.segments.map((s,i)=>`<li><div><strong>${i+1}. ${esc(TASKS[s.task])}</strong><span>${esc(s.start_time)}–${esc(s.end_time)}</span></div><h3>${esc(s.place)}</h3><p>활동 ${time(s.activity_start)}–${time(s.activity_end)} · ${num(s.activity_minutes)}분<br>이 구간으로 이동 ${num(s.inbound_minutes)}분${s.outbound_minutes?` · 다음 강의실로 ${num(s.outbound_minutes)}분`:''}</p></li>`).join('')}</ol><details class="result-details"><summary>추천 근거·동선 보기</summary><p>사용자가 배분한 목적별 시간 안에 이동 후 최소 활동시간을 확보하는 전체 경로 중, 구간별 점수의 시간 가중평균이 가장 높은 조합입니다. 같은 장소에 머무르면 구간 간 이동은 0분입니다. 마지막 구간에만 강의실 복귀와 수업 전 여유 ${data.request.buffer}분을 적용합니다.</p><p>평가·중요도는 공통 건물 설정을 사용합니다. 빈 평가는 목적별 시설 기본값이며 이동시간은 추정입니다.</p><div class="map-controls"><button type="button" class="secondary" data-map-extent="route" aria-pressed="true">동선 크게 보기</button><button type="button" class="text-button" data-map-extent="campus" aria-pressed="false">캠퍼스 전체</button></div><div id="routeMap">${routeSvg(best)}</div></details>`;
    } else {
      $('recommendations').innerHTML = title + `<article class="best-result"><div><p class="eyebrow">가장 잘 맞는 곳</p><h3>${esc(best.place)}</h3><div class="metrics"><div><strong>${num(best.travel_minutes)}분</strong><small>총 이동</small></div><div><strong>${num(best.activity_minutes)}분</strong><small>머무를 시간</small></div><div><strong>${time(best.arrival_next)}</strong><small>다음 강의실 도착</small></div></div></div><div class="score"><strong>${num(best.score)}</strong><small>내 기준 점수 / 100</small></div></article><p class="result-context">${esc(g.previous.room)} → ${esc(best.place)} → ${esc(g.next.room)} · 다음 수업 ${esc(g.end_time)}, 준비 여유 ${data.request.buffer}분 확보</p>${plans.length>1?`<div class="alternatives"><table><thead><tr><th>다른 선택지</th><th>총 이동</th><th>활동</th><th>내 기준 점수</th></tr></thead><tbody>${plans.slice(1).map(p=>`<tr><td>${esc(p.place)}</td><td>${num(p.travel_minutes)}분</td><td>${num(p.activity_minutes)}분</td><td>${num(p.score)}</td></tr>`).join('')}</tbody></table></div>`:''}<details class="result-details"><summary>추천 근거·동선 보기</summary><p>각 기준 점수 × 내가 정한 중요도를 합산했습니다. 이동 점수는 이동에 쓰지 않는 공강의 비율이에요.</p><div class="score-breakdown">${Object.entries(CRITERIA).map(([k,label])=>`<span>${label} ${num((best.ranking_components?.[k]||0)*100)} × ${Math.round((data.ranking_weights?.[k]||0)*100)}%</span>`).join('')}</div><p>내가 입력한 평가 ${best.user_rated_fields?.length || 0}개 적용 · 빈 평가는 시설 종류 기본값 · 실시간 좌석·소음 정보는 아닙니다.</p><div class="map-controls"><button type="button" class="secondary" data-map-extent="route" aria-pressed="true">동선 크게 보기</button><button type="button" class="text-button" data-map-extent="campus" aria-pressed="false">캠퍼스 전체</button></div><div id="routeMap">${routeSvg(best)}</div>${best.location_status?'<p>문서에 기재된 장소로 현재 위치·배정 여부는 미검증입니다.</p>':''}</details>`;
    }
    $('recommendations').insertAdjacentHTML('beforeend',`<p class="small">${state.useHistory?'같은 목적의 이용 만족도를 선호도에 반영합니다. 직접 입력한 선호도가 우선하며 선호도 중요도가 0이면 점수에 영향을 주지 않습니다.':'이용 기록 반영이 꺼져 있습니다.'} 이용 후 건물 설정에서 만족도를 남겨주세요.</p>`);
    $('recommendations').hidden = false;$('adjustSelection').addEventListener('click',()=>tab('places'));
  }
  $('recommendations').addEventListener('click',e=>{
    const button=e.target.closest('[data-map-extent]');if(!button||!mapPlan)return;mapExtent=button.dataset.mapExtent;
    $('routeMap').innerHTML=routeSvg(mapPlan);document.querySelectorAll('[data-map-extent]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.mapExtent===mapExtent)));
  });
  $('scheduleTab').addEventListener('click',()=>tab('schedule'));
  $('placesTab').addEventListener('click',()=>tab('places'));
  $('editPlaces').addEventListener('click',()=>{tab('places');$('buildingQuery').focus();});
  $('weekSchedule').addEventListener('click',e=>{
    const event=e.target.closest('[data-week-event]');if(event){editEvent(state.timetable.personal_events.find(e=>e.id===event.dataset.weekEvent));return;}
    const course=e.target.closest('[data-week-course]');
    if(course){const editor=[...$('myCourses').querySelectorAll('[data-course-editor]')].find(el=>el.dataset.courseEditor===course.dataset.weekCourse);if(editor){editor.open=true;editor.scrollIntoView({behavior:'smooth',block:'center'});editor.querySelector('summary').focus();}return;}
    const button=e.target.closest('[data-week-gap]');if(!button)return;
    const g=schedule?.gaps[Number(button.dataset.weekGap)];if(!g)return;
    if(activeGapId!==g.id)invalidate();activeGapId=g.id;renderGaps();renderWeek();
    const row=[...$('gaps').querySelectorAll('[data-gap-id]')].find(row=>row.dataset.gapId===g.id);row?.scrollIntoView({behavior:'smooth',block:'nearest'});row?.querySelector('select').focus();
  });
  $('courseQuery').addEventListener('input',()=>{searchGeneration++;clearTimeout(searchTimer);searchTimer=setTimeout(()=>search(1),180);});
  $('prevPage').addEventListener('click',()=>search(pageNumber-1));$('nextPage').addEventListener('click',()=>search(pageNumber+1));
  $('courseResults').addEventListener('click',e=>{
    const b = e.target.closest('[data-add-course]');if (!b) return;
    if (state.timetable.course_ids.length >= 50) return notice('강좌는 최대 50개까지 담을 수 있어요.',true);
    const id = b.dataset.addCourse;if (state.timetable.course_ids.includes(id)) return;
    state.timetable.course_ids.push(id);b.disabled = true;b.textContent='담음';notice();rebuild();
  });
  $('myCourses').addEventListener('click',e=>{
    const remove = e.target.closest('[data-remove-course]');
    if (remove) {const id=remove.dataset.removeCourse;state.timetable.course_ids=state.timetable.course_ids.filter(c=>c!==id);delete state.timetable.overrides[id];delete state.timetable.session_choices[id];rebuild();if($('courseQuery').value.trim())search(pageNumber);return;}
    const editor = e.target.closest('[data-course-editor]');if (!editor) return;const id = editor.dataset.courseEditor;
    if (e.target.closest('[data-delete-meeting]')) {e.target.closest('[data-meeting]').remove();return;}
    if (e.target.closest('[data-add-meeting]')) {const row=editor.querySelector('[data-meeting]');if (row && editor.querySelectorAll('[data-meeting]').length<20)editor.querySelector('.meeting-rows').append(row.cloneNode(true));return;}
    if (e.target.closest('[data-no-weekly]')) {state.timetable.overrides[id]={mode:'no_weekly'};rebuild();return;}
    if (e.target.closest('[data-restore-course]')) {delete state.timetable.overrides[id];rebuild();return;}
    if (e.target.closest('[data-save-meetings]')) {
      const rows=[...editor.querySelectorAll('[data-meeting]')];
      if (!rows.length) return notice('수업 시간을 하나 이상 입력하세요.',true);
      if (rows.some(row=>[...row.querySelectorAll('input')].some(i=>!i.reportValidity()))) return;
      const meetings=rows.map(row=>Object.fromEntries([...row.querySelectorAll('[data-meeting-field]')].map(i=>[i.dataset.meetingField,i.dataset.meetingField==='weekday'?Number(i.value):i.value])));
      if (meetings.some(m=>m.start>=m.end)) return notice('수업 종료는 시작보다 늦어야 해요.',true);
      state.timetable.overrides[id]={mode:'custom',meetings};rebuild();
    }
  });
  $('myCourses').addEventListener('change',e=>{if(e.target.dataset.session){state.timetable.session_choices[e.target.dataset.session]=e.target.value;rebuild();}});
  $('gaps').addEventListener('click',e=>{
    const b=e.target.closest('[data-recommend]');if(b){recommend(schedule?.gaps[Number(b.dataset.recommend)]);return;}
    const button=e.target.closest('[data-split-gap],[data-unsplit-gap],[data-add-segment],[data-remove-segment],[data-fill-segment]');if(!button)return;
    const g=schedule?.gaps.find(g=>g.id===button.closest('[data-gap-id]').dataset.gapId);if(!g)return;
    const v=structuredClone(goal(g));
    if(button.hasAttribute('data-unsplit-gap'))delete v.segments;
    else if(button.hasAttribute('data-fill-segment'))v.segments.at(-1).minutes+=g.minutes-v.segments.reduce((a,s)=>a+s.minutes,0);
    else if(button.hasAttribute('data-remove-segment')){
      if(v.segments.length===2)delete v.segments;
      else {const index=Number(button.dataset.removeSegment),removed=v.segments.splice(index,1)[0];v.segments[Math.min(index,v.segments.length-1)].minutes+=removed.minutes;}
    }else{
      if(!v.segments)v.segments=[{minutes:g.minutes,task:v.task}];
      const last=v.segments.at(-1),half=Math.floor(last.minutes/2);
      if(v.segments.length>=8||half<1)return notice('마지막 목적의 시간을 더 나눌 수 없습니다.',true);
      last.minutes-=half;v.segments.splice(v.segments.length-1,0,{minutes:half,task:last.task});
    }
    state.gaps[g.id]=v;invalidate();persist();renderGaps();renderWeek();
  });
  $('gaps').addEventListener('input',e=>{if(e.target.hasAttribute('data-segment-minutes'))invalidate();});
  $('gaps').addEventListener('change',e=>{
    const segment=e.target.closest('[data-segment]');
    if(segment){
      if(!e.target.reportValidity())return;
      const g=schedule?.gaps.find(g=>g.id===segment.closest('[data-gap-id]').dataset.gapId);if(!g)return;
      const v=structuredClone(goal(g)),s=v.segments[Number(segment.dataset.segment)];
      if(e.target.hasAttribute('data-segment-minutes'))s.minutes=Number(e.target.value);else if(e.target.hasAttribute('data-segment-task'))s.task=e.target.value;else return;
      state.gaps[g.id]=v;invalidate();persist();renderGaps();renderWeek();return;
    }
    const field=e.target.dataset.gapSetting;if(!field || !e.target.reportValidity())return;
    const g=schedule?.gaps.find(g=>g.id===e.target.closest('[data-gap-id]').dataset.gapId);if(!g)return;
    state.gaps[g.id]={...goal(g),[field]:field==='task'?e.target.value:Number(e.target.value)};invalidate();persist();
  });
  $('buildingQuery').addEventListener('input',renderBuildings);
  function removeBuilding(id) {state.selected=state.selected.filter(x=>x!==id);invalidate();persist();renderBuildings();renderRatings();}
  $('buildingList').addEventListener('change',e=>{const id=e.target.dataset.building;if(!id)return;if(e.target.checked)state.selected=[...new Set([...state.selected,id])];else state.selected=state.selected.filter(x=>x!==id);invalidate();persist();renderBuildings();renderRatings();});
  $('placeRatings').addEventListener('click',e=>{const b=e.target.closest('[data-remove-building]');if(b)removeBuilding(b.dataset.removeBuilding);});
  $('placeRatings').addEventListener('input',e=>{
    const key=e.target.dataset.rating;if(!key)return;invalidate();
    if(!e.target.checkValidity())return;
    const item=e.target.closest('[data-rating-id]'),id=item.dataset.ratingId;
    state.ratings[id] ||= {};if(e.target.value==='')delete state.ratings[id][key];else state.ratings[id][key]=Number(e.target.value);
    item.querySelector('summary small').textContent=Object.keys(state.ratings[id]).length?`평가 ${Object.keys(state.ratings[id]).length}개`:'평가하기';persist();
  });
  $('weights').addEventListener('input',e=>{const key=e.target.dataset.weight;if(!key)return;state.weights[key]=Number(e.target.value);invalidate();persist();weightLabels();});
  $('resetWeights').addEventListener('click',()=>{state.weights=Object.fromEntries(Object.keys(CRITERIA).map(k=>[k,3]));invalidate();persist();renderWeights();});
  $('usePlaces').addEventListener('click',()=>{
    if(!state.selected.length){notice('비교할 건물을 하나 이상 선택하세요.',true);return;}
    const invalid=$('placeRatings').querySelector('input:invalid');if(invalid){invalid.closest('details').open=true;invalid.reportValidity();return;}
    if(!Object.values(state.weights).some(v=>v>0)){notice('하나 이상의 중요도를 0보다 높여주세요.',true);return;}
    persist();tab('schedule');notice('건물 설정을 저장했어요. 모든 공강에서 같은 평가·중요도를 사용합니다.');
  });
  $('exportSettings').addEventListener('click',()=>{
    const url=URL.createObjectURL(new Blob([JSON.stringify({version:1,...state},null,2)],{type:'application/json'}));
    const a=document.createElement('a');a.href=url;a.download='gap_settings.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  });
  $('importSettings').addEventListener('click',()=>$('settingsFile').click());
  $('settingsFile').addEventListener('change',async e=>{
    const file=e.target.files[0];if(!file)return;
    try {
      if(file.size>500000)throw Error('설정 파일은 500KB 이하로 선택하세요.');
      const data=JSON.parse((await file.text()).replace(/^\uFEFF/,''));if(data.version!==1)throw Error('이 화면에서 내보낸 설정 파일을 선택하세요.');
      const next=normalize(data);next.selected=next.selected.filter(id=>buildings.some(p=>p.id===id));
      state=next;activeGapId=null;notice('설정을 불러왔어요.');renderBuildings();renderRatings();renderWeights();rebuild();
    } catch(err){notice(err.message,true);}finally{e.target.value='';}
  });
  $('clearSettings').addEventListener('click',()=>{if(!confirm('시간표와 장소·평가 설정을 모두 초기화할까요?'))return;state=defaults();activeGapId=null;notice();$('courseQuery').value='';$('courseSearchArea').hidden=true;searchGeneration++;renderBuildings();renderRatings();renderWeights();rebuild();});
  async function init() {
    renderCourses();renderPersonalEvents();renderWeek();renderGaps();renderRatings();renderWeights();
    const loadingMessage='웹 실행 자료를 불러오는 중이에요. 처음 접속할 때는 잠시 걸릴 수 있어요.';
    if(window.GapPagesClient)notice(loadingMessage);
    try {
      const [data,geo]=await Promise.all([api('/api/campus/candidates'),api('/api/campus/map')]);
      mapData=geo;renderEventPlaces();
      buildings=data.records.filter(p=>p.scope!=='named_space' && p.location_known!==false && Number.isFinite(p.lat) && Number.isFinite(p.lng));
      buildings.sort((a,b)=>(a.category==='library'?0:1)-(b.category==='library'?0:1)||a.name.localeCompare(b.name,'ko'));
      const oldCount=state.selected.length;state.selected=state.selected.filter(id=>buildings.some(p=>p.id===id));
      if(oldCount!==state.selected.length)notice('현재 자료에서 찾을 수 없는 건물은 선택에서 제외했어요.');
      ready=true;renderBuildings();renderRatings();await rebuild();
      if($('notice').textContent===loadingMessage)notice();
    }catch(e){notice('자료를 불러오지 못했어요. '+e.message,true);}
  }
  init();
})();
