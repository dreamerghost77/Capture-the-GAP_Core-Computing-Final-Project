/* Browser implementation of the public timetable and automatic planner.
 * Geometry and policy are built from the same pinned Python sources.
 * No personal data leaves the browser. No external routing service is used.
 */
((root) => {
  'use strict';
  const FEATURES=['quiet','uncrowded','facility','preference'],TASKS=['study','laptop','rest'];
  const clone=x=>JSON.parse(JSON.stringify(x));
  const object=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
  const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
  function number(v,label,min=0,max=Infinity){if(typeof v!=='number'||!Number.isFinite(v)||v<min||v>max)throw Error(label+' 값을 확인하세요.');return v;}
  function clock(v){if(typeof v!=='string'||!/^\d{1,2}:\d{2}$/.test(v))throw Error('시각 형식을 확인하세요.');const [h,m]=v.split(':').map(Number);if(!(h>=0&&h<=23&&m<=59||h===24&&m===0))throw Error('시각의 범위를 확인하세요.');return h*60+m;}
  const normalized=v=>{const n=clock(v);return `${String(Math.floor(n/60)).padStart(2,'0')}:${String(n%60).padStart(2,'0')}`;};
  const compare=(a,b)=>a<b?-1:a>b?1:0;
  const escapeRegExp=s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
  function parseRoom(value){
    const raw=String(value||'').trim(),campus=raw.startsWith('#')?'연건':raw.startsWith('*')?'평창':'기본 표기';
    const clean=raw.replace(/\([^)]*\)/g,'').trim().replace(/^[#*]+/,'').trim();
    const m=clean.match(/^(\d+(?:-\d+)?)-((?:[A-Za-z]-?)?\d+[A-Za-z]?)$/);
    let label=m?`${m[1]}동 ${m[2]}호`:clean;if(label&&campus!=='기본 표기')label=campus+' '+label;
    return {room:clean?(campus==='연건'?'#':campus==='평창'?'*':'')+clean:'',node_label:label,raw_room:raw,campus:clean?campus:'미지정',location_known:!!clean};
  }
  function mergeMeetings(meetings){
    const rows=[...meetings].sort((a,b)=>a.weekday-b.weekday||clock(a.start)-clock(b.start)||clock(a.end)-clock(b.end)),out=[];
    for(const item of rows){const m=clone(item),last=out.at(-1);if(last&&last.weekday===m.weekday&&clock(m.start)<clock(last.end)){
      const rooms=[...new Set([...(last.room_options||[last.room||'']),...(m.room_options||[m.room||''])])].sort();
      if(clock(m.end)>clock(last.end))last.end=m.end;last.room_options=rooms;
      if(rooms.length!==1||rooms.includes(''))Object.assign(last,{room:'',node_label:'강의실 확인 필요',location_known:false});
    }else out.push(m);}return out;
  }
  function normalizeSegments(raw,start,end,purposes){
    if(!Array.isArray(raw)||raw.length<2||raw.length>8)throw Error('공강은 2~8개 구간으로 나누세요.');
    let previous=clock(start);const finish=clock(end),out=[],durationMode=raw.some(item=>object(item)&&own(item,'minutes'));
    for(const item of raw){
      if(!object(item)||!own(purposes,item.task))throw Error('각 구간의 목적을 선택하세요.');
      if(durationMode&&(!Number.isInteger(item.minutes)||item.minutes<1||item.minutes>1440||own(item,'end_time')))throw Error('각 목적의 시간은 1~1440분 정수로 입력하세요.');
      const next=durationMode?previous+item.minutes:clock(item.end_time);if(!(previous<next&&next<=finish))throw Error('목적별 시간의 합계가 공강시간을 초과하거나 올바르지 않습니다.');
      out.push({start_time:`${String(Math.floor(previous/60)).padStart(2,'0')}:${String(previous%60).padStart(2,'0')}`,end_time:`${String(Math.floor(next/60)).padStart(2,'0')}:${String(next%60).padStart(2,'0')}`,minutes:next-previous,task:item.task});previous=next;
    }
    if(previous!==finish)throw Error('목적별 시간의 합계를 전체 공강시간에 맞추세요.');return out;
  }
  function normalizeEvents(raw){
    if(raw==null)return [];if(!Array.isArray(raw)||raw.length>100)throw Error('개인 일정은 최대 100개입니다.');
    const seen=new Set();return raw.map(e=>{
      if(!object(e)||typeof e.id!=='string'||!e.id.match(/^[A-Za-z0-9_-]{1,80}$/)||seen.has(e.id)||typeof e.title!=='string'||!e.title.trim()||e.title.length>80)throw Error('개인 일정 이름과 ID를 확인하세요.');seen.add(e.id);
      const days=e.weekdays??[e.weekday];if(!Array.isArray(days)||!days.length||days.length>7||new Set(days).size!==days.length||days.some(d=>!Number.isInteger(d)||d<0||d>6))throw Error('반복 요일을 확인하세요.');
      if(clock(e.start)>=clock(e.end))throw Error('일정 종료는 시작보다 늦어야 합니다.');
      const room=e.room??'',place=e.place_id??'',kind=e.kind??'personal';if(typeof room!=='string'||room.length>160||typeof place!=='string'||place.length>160||(place&&!/^[A-Za-z0-9_.:/-]+$/.test(place))||!['lunch','dinner','personal'].includes(kind))throw Error('일정 장소와 종류를 확인하세요.');
      return {id:e.id,title:e.title.trim(),weekdays:[...days].sort((a,b)=>a-b),start:normalized(e.start),end:normalized(e.end),room,place_id:place,kind};
    });
  }
  class Heap{
    constructor(){this.items=[];}
    push(distance,node){const item=[distance,node],a=this.items;let i=a.length;a.push(item);while(i){const p=(i-1)>>1;if(a[p][0]<distance||a[p][0]===distance&&a[p][1]<=node)break;a[i]=a[p];i=p;}a[i]=item;}
    pop(){const a=this.items,first=a[0],last=a.pop();if(a.length){let i=0;while(i*2+1<a.length){let j=i*2+1;if(j+1<a.length&&(a[j+1][0]<a[j][0]||a[j+1][0]===a[j][0]&&a[j+1][1]<a[j][1]))j++;if(last[0]<a[j][0]||last[0]===a[j][0]&&last[1]<=a[j][1])break;a[i]=a[j];i=j;}a[i]=last;}return first;}
    get length(){return this.items.length;}
  }
  function dijkstra(graph,start){const distances=new Map([[start,0]]),parents=new Map(),heap=new Heap();heap.push(0,start);
    while(heap.length){const [distance,node]=heap.pop();if(distance!==distances.get(node))continue;
      for(const step of graph.get(node)||[]){const next=distance+step.edge.minutes;if(next<(distances.get(step.to)??Infinity)){distances.set(step.to,next);parents.set(step.to,{previous:node,edge:step.edge});heap.push(next,step.to);}}
    }return {distances,parents};
  }
  function path(result,node,reverse=false){const edges=[];while(result.parents.has(node)){const step=result.parents.get(node);edges.push(step.edge);node=step.previous;}return reverse?edges:edges.reverse();}
  function create({catalog,campus,routing,policy}){
    const byCourse=new Map(catalog.courses.map(c=>[c.id,c])),places=new Map(campus.places.map(p=>[p.id,p])),candidates=new Map(campus.candidates.map(p=>[p.id,p]));
    const byBuilding=new Map();for(const p of places.values())if(p.scope!=='named_space'&&p.building_number){const n=String(p.building_number);if(!byBuilding.has(n))byBuilding.set(n,[]);byBuilding.get(n).push(p);}
    const graph=new Map(),reversed=new Map();
    const add=e=>{if(!graph.has(e.from))graph.set(e.from,[]);if(!reversed.has(e.to))reversed.set(e.to,[]);graph.get(e.from).push({to:e.to,edge:e});reversed.get(e.to).push({to:e.from,edge:e});};
    for(const e of routing.edges){add(e);if(e.bidirectional)add({...e,from:e.to,to:e.from,geometry:e.geometry?[...e.geometry].reverse():undefined});}
    const searchIndex=new Map(catalog.courses.map(c=>[c.id,[...['title','subtitle','code','section','professor','college','department','degree','category','language','raw_room','raw_time'].map(k=>c[k]||''),...c.meetings.map(m=>(m.node_label||'')+' '+(m.room||'')),c.code+c.section].join(' ').toLowerCase().replace(/\s/g,'')]));
    function search(params){
      const query=params.get('q')||'',limit=Number(params.get('limit')||30);let page=Number(params.get('page')||1);
      if(!Number.isInteger(page)||page<1||!Number.isInteger(limit)||limit<1||limit>100)throw Error('검색 페이지를 확인하세요.');
      const words=query.toLowerCase().trim().split(/\s+/).filter(Boolean),status=params.get('status'),college=params.get('college'),degree=params.get('degree');
      const rows=catalog.courses.filter(c=>(!status||c.status===status)&&(!college||c.college===college)&&(!degree||c.degree===degree)&&(!(params.get('scheduled')==='1')||c.meetings.length)&&words.every(w=>searchIndex.get(c.id).includes(w)));
      const code=query.toLowerCase().replace(/\s/g,'');if(code)rows.sort((a,b)=>Number(a.code.toLowerCase()!==code)-Number(b.code.toLowerCase()!==code)||Number(a.title.toLowerCase().replace(/ /g,'')!==code)-Number(b.title.toLowerCase().replace(/ /g,'')!==code)||compare(a.title,b.title)||compare(a.code,b.code)||compare(a.section,b.section));
      const pages=Math.max(1,Math.ceil(rows.length/limit));page=Math.min(page,pages);const {courses,...metadata}=catalog;
      return {...metadata,total:courses.length,matched:rows.length,page,pages,limit,courses:rows.slice((page-1)*limit,page*limit)};
    }
    function timetable(payload){
      const ids=payload.course_ids,choices=payload.session_choices||{},overrides=payload.overrides||{},events=normalizeEvents(payload.personal_events);
      if(!Array.isArray(ids)||ids.length>50||new Set(ids).size!==ids.length||ids.some(id=>!byCourse.has(id))||!object(choices)||!object(overrides))throw Error('시간표 강좌 목록을 확인하세요.');
      const days=Object.fromEntries(Array.from({length:7},(_,i)=>[String(i),[]])),selected=[],pending=[],warnings=[],conflicts=[],gaps=[];
      for(const id of ids){const c=byCourse.get(id),override=overrides[id],options=c.session_options||[],choice=choices[id],issues=[];let rows,mode='source';
        if(override!==undefined){mode=override.mode;if(mode==='no_weekly')rows=[];else{
          if(mode!=='custom'||!Array.isArray(override.meetings)||override.meetings.length<1||override.meetings.length>20)throw Error('직접 입력 시간을 확인하세요.');
          rows=override.meetings.map((m,i)=>{if(!Number.isInteger(m.weekday)||m.weekday<0||m.weekday>6||typeof m.room!=='string'||m.room.length>100||clock(m.start)>=clock(m.end))throw Error('수업 시간·강의실을 확인하세요.');return {weekday:m.weekday,start:normalized(m.start),end:normalized(m.end),...parseRoom(m.room),slot_index:i,format:'직접 입력',manual:true};});
        }}else{rows=clone(c.meetings);if(options.length){if(choice!=null&&!options.includes(choice))throw Error('이 강좌에 없는 실습반입니다.');if(!choice){issues.push('실습반 선택 필요');pending.push({course_id:id,title:c.title,section:c.section,kind:'session_choice',message:'실습반을 선택하세요.'});}rows=rows.filter(m=>!m.choice_group||m.choice_option===choice);}
          if(!c.meetings.length){issues.push('수업 시간 미지정');pending.push({course_id:id,title:c.title,section:c.section,kind:'missing_time',message:'수업 시간을 직접 입력하거나 정기 주간수업 없음으로 확인하세요.'});}}
        rows=mergeMeetings(rows);if(c.status==='폐강대상')warnings.push(c.title+' '+c.section+': 원본 개설상태가 폐강대상입니다.');
        selected.push({...c,effective_meetings:rows,schedule_mode:mode,chosen_session:choice??null,schedule_issues:issues});
        rows.forEach((m,i)=>days[String(m.weekday)].push({...m,course_id:id,meeting_index:i,title:c.title,subtitle:c.subtitle||'',section:c.section,code:c.code,source_url:c.source_url}));
      }
      for(const event of events){const location=parseRoom(event.room);if(event.place_id)Object.assign(location,{node_label:event.place_id,location_known:true});for(const day of event.weekdays)days[String(day)].push({...location,weekday:day,start:event.start,end:event.end,course_id:'personal:'+event.id,meeting_index:day,title:event.title,event_id:event.id,kind:'personal',event_kind:event.kind,section:'',code:'',source_url:''});}
      for(let day=0;day<7;day++){const rows=days[String(day)];rows.sort((a,b)=>clock(a.start)-clock(b.start)||clock(a.end)-clock(b.end)||compare(a.course_id,b.course_id));let active=[],hasConflict=false;
        for(const m of rows){active=active.filter(p=>clock(p.end)>clock(m.start));for(const previous of active){if(previous.course_id===m.course_id)continue;conflicts.push({weekday:day,first:previous,second:m});hasConflict=true;}active.push(m);}
        if(hasConflict||pending.length)continue;
        for(let i=1;i<rows.length;i++){const before=rows[i-1],after=rows[i],gap=clock(after.start)-clock(before.end);if(gap<=policy.gap_threshold_minutes)continue;
          const applicable=[before,after].every(m=>m.location_known??!!m.room);gaps.push({id:`${day}:${before.course_id}:${before.meeting_index}:${after.course_id}:${after.meeting_index}`,weekday:day,minutes:gap,start_time:before.end,end_time:after.start,previous:before,next:after,applicable,location_issue:applicable?'':'앞뒤 수업·일정의 장소를 확인하세요.'});}
      }
      return {year:catalog.year,semester:catalog.semester,meetings:days,selected_courses:selected,personal_events:events,conflicts,gaps,pending,warnings,gap_threshold_minutes:policy.gap_threshold_minutes,notice:'20분을 초과한 빈 시간만 공강으로 표시합니다. 반복 주간 시간표이며 휴강·시험은 별도 확인하세요.'};
    }
    function resolve(label,meeting={},indoor=2){
      if(typeof label!=='string'||!label.trim())return {resolved:false,label,reason:'강의실이 비어 있습니다.'};
      const binding=campus.bindings.find(b=>b.room===label&&places.has(b.place_id));if(binding)return {...binding,resolved:true,label,source:'user_binding'};
      if(places.has(label))return {resolved:true,label,place_id:label,indoor_minutes:indoor,source:'place_id'};
      const context=[label,meeting?.campus,meeting?.room,meeting?.raw_room].filter(Boolean).join(' ');
      if(/연건|평창|시흥|수원|병원|[#*]/.test(context)||meeting?.location_known===false)return {resolved:false,label,reason:'다른 캠퍼스 또는 미지정 강의실입니다.'};
      const prefix=raw=>[...byBuilding.keys()].filter(n=>raw===n||new RegExp('^'+escapeRegExp(n)+'-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*$').test(raw)).sort((a,b)=>b.length-a.length)[0];
      let num;const raw=meeting?.room||meeting?.raw_room;
      if(typeof raw==='string')num=prefix(raw.replace(/\(무선랜제공\)\s*$/,'').trim().replace(/^\(관악\)\s*/,''));
      if(!num){const text=label.trim().replace(/^\(?관악(?:캠퍼스)?\)?\s*/,''),m=text.match(/^(\d+(?:-\d+)?)동(?:\s*[A-Za-z0-9-]+호)?$/);num=m?m[1]:prefix(text);}
      const matches=byBuilding.get(num)||[];if(matches.length!==1)return {resolved:false,label,reason:'건물번호를 정확하게 연결할 수 없습니다.'};
      return {resolved:true,label,place_id:matches[0].id,building_number:num,indoor_minutes:indoor,source:'exact_building_number',source_url:matches[0].source_url};
    }
    function recommend(q){
      if(!object(q)||!own(policy.purposes,q.task)||!Number.isInteger(q.weekday)||q.weekday<0||q.weekday>6)throw Error('공강 목적과 요일을 확인하세요.');
      const purpose=policy.purposes[q.task],baseTask=purpose.base;
      const begin=clock(q.start_time),finish=clock(q.end_time),buffer=q.buffer??5,minimum=q.min_activity??20;
      if(begin>=finish)throw Error('공강 종료 시각을 확인하세요.');number(buffer,'준비 여유',0,1440);number(minimum,'최소 활동',.01,1440);
      if(q.speed_m_per_min!==undefined&&q.speed_m_per_min!==70)throw Error('웹 실행의 보행 모델은 70m/분입니다.');
      if(q.respect_availability)throw Error('웹 실행은 운영시간과 출입 권한을 반영하지 않습니다.');
      const classroom=number(q.classroom_indoor_minutes??2,'실내 이동',0,120),room=number(q.named_space_indoor_minutes??2,'시설 실내 이동',0,120),limit=q.limit??10;
      if(!Number.isInteger(limit)||limit<1||limit>50)throw Error('추천 개수는 1~50개입니다.');
      const selected=q.place_ids;if(selected!==undefined&&(!Array.isArray(selected)||selected.some(id=>!candidates.has(id))))throw Error('등록된 건물을 선택하세요.');
      const ratings=q.place_ratings??{};if(!object(ratings)||Object.keys(ratings).some(id=>!candidates.has(id)))throw Error('건물 평가를 확인하세요.');
      for(const scores of Object.values(ratings)){if(!object(scores)||Object.keys(scores).some(k=>!FEATURES.includes(k)))throw Error('건물 평가 항목을 확인하세요.');for(const value of Object.values(scores))number(value,'건물 평가',0,1);}
      const taskRatings=q.task_place_ratings??{};
      if(!object(taskRatings)||Object.keys(taskRatings).some(t=>!Object.hasOwn(policy.purposes,t)))throw Error('목적별 평가를 확인하세요.');
      for(const entries of Object.values(taskRatings)){
        if(!object(entries)||Object.keys(entries).some(id=>!candidates.has(id)))throw Error('목적별 평가의 후보를 확인하세요.');
        for(const values of Object.values(entries)){if(!object(values)||Object.keys(values).some(k=>k!=='preference'))throw Error('이용 선호도를 확인하세요.');for(const v of Object.values(values))number(v,'이용 선호도',0,1);}
      }
      let ranking=q.ranking_weights??null,weights=q.weights??policy.weights[baseTask];
      if(ranking!==null){if(!object(ranking)||Object.keys(ranking).sort().join()!==[...FEATURES,'travel'].sort().join())throw Error('중요도 항목을 확인하세요.');for(const v of Object.values(ranking))number(v,'중요도',0,100);const sum=Object.values(ranking).reduce((a,b)=>a+b,0);if(!sum)throw Error('하나 이상의 중요도를 높여주세요.');ranking=Object.fromEntries(Object.entries(ranking).map(([k,v])=>[k,v/sum]));weights=Object.fromEntries(FEATURES.map(k=>[k,ranking[k]]));if(!FEATURES.some(k=>weights[k]))weights=policy.weights[baseTask];}
      if(!object(weights)||Object.keys(weights).sort().join()!==[...FEATURES].sort().join())throw Error('중요도를 확인하세요.');for(const v of Object.values(weights))number(v,'중요도',0,100);const scale=Object.values(weights).reduce((a,b)=>a+b,0);if(!scale)throw Error('중요도 중 하나 이상을 높여주세요.');
      const request={...q,buffer,min_activity:minimum},resolution={start:resolve(q.start,q.start_meeting,classroom),end:resolve(q.end,q.end_meeting,classroom)};
      const result={mode:'automatic',request,ranked_plans:[],rejected:[],missing_bindings:['start','end'].filter(s=>!resolution[s].resolved).map(s=>q[s]),resolution,direct_trip:null,weights,ranking_weights:ranking,candidate_count:candidates.size,assumptions:routing.metadata.assumptions,model_defaults:{speed_m_per_min:70,classroom_indoor_minutes:classroom,named_space_indoor_minutes:room,suitability_measured:false}};
      if(own(q,'segments'))normalizeSegments(q.segments,q.start_time,q.end_time,policy.purposes);
      if(finish-begin<=policy.gap_threshold_minutes)return {...result,gap_not_eligible:true,gap_issue:'20분 이하의 빈 시간은 공강 추천에서 제외합니다.'};
      if(result.missing_bindings.length)return result;
      if(own(q,'segments'))return segmented(q,result);
      const start=resolution.start.place_id,end=resolution.end.place_id,ds=dijkstra(graph,start),de=dijkstra(reversed,end),indoor=resolution.start.indoor_minutes+resolution.end.indoor_minutes;
      const direct=ds.distances.get(end);if(Number.isFinite(direct))result.direct_trip={minutes:direct+indoor,arrival:begin+direct+indoor,feasible:direct+indoor<=finish-begin-buffer,estimated:true};
      for(const p of candidates.values()){
        if(selected!==undefined&&!selected.includes(p.id))continue;
        if(p.purposes?.length&&!p.purposes.includes(baseTask)&&!(ranking!==null&&selected!==undefined)){result.rejected.push({place_id:p.id,place:p.name,reason:'선택한 공강 목적과 맞지 않는 시설 종류'});continue;}
        const anchor=places.has(p.id)?p.id:p.parent_place_id,into=ds.distances.get(anchor),out=de.distances.get(anchor),inside=p.scope==='named_space'?room:0;
        const inbound=(into??Infinity)+resolution.start.indoor_minutes+inside,outbound=(out??Infinity)+resolution.end.indoor_minutes+inside,travel=inbound+outbound,activity=finish-begin-buffer-travel;
        if(!Number.isFinite(travel)||activity<minimum){result.rejected.push({place_id:p.id,place:p.name,reason:'경로가 없거나 최소 활동시간을 충족하지 못함'});continue;}
        const profile=policy.profiles[p.category]||policy.profiles.other,defaults={quiet:profile[0],uncrowded:profile[1],preference:profile[2],facility:purpose.facility?.[p.category]??profile[3][TASKS.indexOf(baseTask)]},components={},modeled=[];
        for(const k of FEATURES){const value=ratings[p.id]?.[k]??q.task_place_ratings?.[q.task]?.[p.id]?.[k]??(k==='facility'?p.facility?.[baseTask]:p[k]);if(value==null)modeled.push(k);components[k]=value??defaults[k];}
        const quality=FEATURES.reduce((sum,k)=>sum+weights[k]*components[k],0)/scale,rankingComponents={...components,travel:Math.max(0,Math.min(1,1-travel/(finish-begin-buffer)))};
        const score=ranking?100*Object.keys(ranking).reduce((sum,k)=>sum+ranking[k]*rankingComponents[k],0):activity*quality;
        const incoming=path(ds,anchor),outgoing=path(de,anchor,true);
        result.ranked_plans.push({place_id:p.id,place:p.name,category:p.category,quality,components,ranking_components:rankingComponents,score,activity_minutes:activity,activity_start:begin+inbound,activity_end:finish-buffer-outbound,walk_minutes:travel,inbound_minutes:inbound,outbound_minutes:outbound,travel_minutes:travel,wait_minutes:0,arrival_next:finish-buffer,indoor_minutes:indoor+inside*2,outdoor_walk_minutes:travel-indoor-inside*2,estimated:true,suitability_estimated:!!modeled.length,modeled_score_fields:modeled,user_rated_fields:Object.keys(ratings[p.id]||{}),anchor_place_id:anchor,source_date:p.source_date,location_status:p.location_status,inbound_path:[q.start,p.name],outbound_path:[p.name,q.end],path_coordinates:{inbound:incoming.filter(e=>e.geometry).map(e=>e.geometry),outbound:outgoing.filter(e=>e.geometry).map(e=>e.geometry)},route_sources:[...incoming,...outgoing],source_note:p.source_note||'시설 종류 기본평가 (미실측)'});
      }
      result.ranked_plans.sort((a,b)=>b.score-a.score||a.travel_minutes-b.travel_minutes||compare(a.place_id,b.place_id));result.ranked_plan_count=result.ranked_plans.length;result.evaluated_candidates=result.ranked_plans.length+result.rejected.length;result.ranked_plans=result.ranked_plans.slice(0,limit);return result;
    }
    function segmented(q,result){
      const segments=normalizeSegments(q.segments,q.start_time,q.end_time,policy.purposes);
      result.request.segments=segments;
      const ranking=result.ranking_weights,ratings=q.place_ratings||{},room=result.model_defaults.named_space_indoor_minutes;
      const options=[...candidates.values()].filter(p=>q.place_ids===undefined||q.place_ids.includes(p.id)).map(p=>({record:p,anchor:places.has(p.id)?p.id:p.parent_place_id,inside:p.scope==='named_space'?room:0})).filter(o=>places.has(o.anchor)).sort((a,b)=>compare(a.record.id,b.record.id));
      const cache=new Map(),route=(a,b)=>{if(!cache.has(a))cache.set(a,dijkstra(graph,a));const data=cache.get(a);return {minutes:data.distances.get(b)??Infinity,edges:()=>path(data,b)};};
      const better=(a,b)=>!b||a.value>b.value||a.value===b.value&&(a.travel<b.travel||a.travel===b.travel&&compare(a.key,b.key)<0);
      const resolution=result.resolution,minimum=result.request.min_activity,buffer=result.request.buffer;
      let active=[{option:null,value:0,travel:0,key:'',steps:[]}];
      for(let index=0;index<segments.length;index++){
        const segment=segments[index],last=index===segments.length-1,available=clock(segment.end_time)-clock(segment.start_time)-(last?buffer:0),purpose=policy.purposes[segment.task],baseTask=purpose.base;
        const weights=q.weights||policy.weights[baseTask],scale=Object.values(weights).reduce((a,b)=>a+b,0),next=[];
        for(const option of options){
          const p=option.record;
          if(p.purposes?.length&&!p.purposes.includes(baseTask)&&!(ranking!==null&&q.place_ids!==undefined))continue;
          const profile=policy.profiles[p.category]||policy.profiles.other,defaults={quiet:profile[0],uncrowded:profile[1],preference:profile[2],facility:purpose.facility?.[p.category]??profile[3][TASKS.indexOf(baseTask)]},scores={},modeled=[];
          for(const k of FEATURES){const value=ratings[p.id]?.[k]??q.task_place_ratings?.[segment.task]?.[p.id]?.[k]??(k==='facility'?p.facility?.[baseTask]:p[k]);if(value==null)modeled.push(k);scores[k]=value??defaults[k];}
          const quality=FEATURES.reduce((a,k)=>a+weights[k]*scores[k],0)/scale;
          let best=null;
          for(const previous of active){
            const prev=previous.option,origin=prev?prev.anchor:resolution.start.place_id,walk=route(origin,option.anchor).minutes;
            const inbound=prev&&prev.record.id===p.id?0:walk+(prev?prev.inside:resolution.start.indoor_minutes)+option.inside;
            const outbound=last?route(option.anchor,resolution.end.place_id).minutes+option.inside+resolution.end.indoor_minutes:0,travel=inbound+outbound,activity=available-travel;
            if(!Number.isFinite(travel)||activity+1e-9<minimum)continue;
            const components={...scores,travel:Math.max(0,Math.min(1,1-travel/available))},score=ranking?100*Object.keys(ranking).reduce((a,k)=>a+ranking[k]*components[k],0):activity*quality;
            const step={...segment,place_id:p.id,place:p.name,anchor_place_id:option.anchor,activity_start:clock(segment.start_time)+inbound,activity_end:clock(segment.end_time)-(last?buffer:0)-outbound,activity_minutes:activity,inbound_minutes:inbound,outbound_minutes:outbound,travel_minutes:travel,score,quality,ranking_components:components,origin,modeled_score_fields:modeled};
            const proposal={option,value:previous.value+(ranking?score*available:score),travel:previous.travel+travel,key:previous.key+'\u0000'+p.id,steps:[...previous.steps,step]};if(better(proposal,best))best=proposal;
          }
          if(best)next.push(best);
        }
        active=next;
        if(!active.length)return {...result,failed_segment:index,segment_issue:`${index+1}번째 구간에서 이동 후 최소 ${minimum}분 활동할 수 있는 전체 동선이 없습니다. 목적별 시간이나 최소 활동시간을 조절하세요.`};
      }
      let winner=null;for(const proposal of active)if(better(proposal,winner))winner=proposal;
      const steps=winner.steps,allSources=[],coordinates={inbound:[],outbound:[]};
      steps.forEach((step,index)=>{
        const sources=route(step.origin,step.anchor_place_id).edges(),back=index===steps.length-1?route(step.anchor_place_id,resolution.end.place_id).edges():[];delete step.origin;
        step.path_coordinates={inbound:sources.filter(e=>e.geometry?.length).map(e=>e.geometry),outbound:back.filter(e=>e.geometry?.length).map(e=>e.geometry)};
        allSources.push(...sources,...back);for(const side of ['inbound','outbound'])coordinates[side].push(...step.path_coordinates[side]);
      });
      const budget=clock(q.end_time)-clock(q.start_time)-buffer;
      return {...result,ranked_plan_count:1,segment_optimization:'exact_layered_dynamic_programming',ranked_plans:[{segments:steps,place:steps.map(s=>s.place).join(' → '),score:ranking?winner.value/budget:winner.value,travel_minutes:winner.travel,activity_minutes:steps.reduce((a,s)=>a+s.activity_minutes,0),arrival_next:clock(q.end_time)-buffer,path_coordinates:coordinates,route_sources:allSources}]};
    }
    function request(url,data){const parsed=new URL(url,'https://example.invalid'),path=parsed.pathname;
      if(path==='/api/catalog')return search(parsed.searchParams);
      if(path==='/api/catalog/selected'){const ids=(parsed.searchParams.get('ids')||'').split(',').filter(Boolean);return {courses:ids.filter(id=>byCourse.has(id)).map(id=>byCourse.get(id)),missing:ids.filter(id=>!byCourse.has(id))};}
      if(path==='/api/timetable')return timetable(data);
      if(path==='/api/campus/map')return campus.map;
      if(path==='/api/campus/candidates')return {records:campus.candidates,metadata:{},stats:{candidate_count:candidates.size}};
      if(path==='/api/campus/recommend')return recommend(data);
      throw Error('이 기능은 Python으로 실행한 고급 화면에서 사용할 수 있습니다.');
    }
    return {request};
  }
  const exported={create};if(typeof module!=='undefined'&&module.exports)module.exports=exported;else root.GapPagesEngine=exported;
})(typeof self!=='undefined'?self:globalThis);
