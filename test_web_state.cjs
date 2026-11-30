// 모의 DOM으로 입력·응답·상태를 검증한다. 브라우저 렌더링 검증은 아니다.
const path=require('path');
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const fixtures=JSON.parse(fs.readFileSync(path.join(__dirname,'tests/ui_fixtures.json'),'utf8'));
const source=fs.readFileSync(path.join(__dirname,'web/advanced.html'),'utf8');
const ids=[...source.matchAll(/id="([^"]+)"/g)].map(m=>m[1]);
const elements=new Map();function el(id){if(!elements.has(id))elements.set(id,{id,value:'',checked:false,hidden:false,innerHTML:'',textContent:'',disabled:false,dataset:{},events:{},classList:{toggle(){},add(){},remove(){}},setAttribute(){},removeAttribute(){},addEventListener(type,fn){(this.events[type]??=[]).push(fn);},scrollIntoView(){},setCustomValidity(){},append(){},remove(){},click(){}});return elements.get(id);}ids.forEach(el);el('courseStatus').value='설강';
const courses=new Map(fixtures.all_courses.map(c=>[c.id,c]));
let calls=[];
async function fetchMock(address,options){calls.push(address);const u=new URL(address,'http://localhost');let body;if(u.pathname==='/api/catalog'){body=fixtures.queries[(u.searchParams.get('q')||'')+'|'+(u.searchParams.get('page')||'1')]||fixtures.queries['|1'];}else if(u.pathname==='/api/catalog/selected'){body={courses:(u.searchParams.get('ids')||'').split(',').map(id=>courses.get(id)).filter(Boolean),missing:[]};}else if(u.pathname==='/api/timetable'){const req=JSON.parse(options.body);body=req.course_ids.length===0?fixtures.cases.empty:req.course_ids.includes(fixtures.unknown_id)?fixtures.cases.unknown:req.course_ids.length===1?fixtures.cases.computing:fixtures.cases.two;}else if(u.pathname==='/api/maps/status'){body={search_configured:false,walking_api:false};}else if(u.pathname==='/api/maps/walk'){body={edge:{...JSON.parse(options.body),minutes:Number(JSON.parse(options.body).minutes),source:'naver_maps_user_verified',mode:'walk'}};}else throw new Error('Unexpected URL '+address);return {ok:true,json:async()=>body};}
const context=vm.createContext({console,fetch:fetchMock,document:{getElementById:id=>{assert(ids.includes(id),'Unknown static ID '+id);return el(id);},querySelectorAll:()=>[],querySelector:()=>el('selector'),addEventListener(){},body:el('body')},window:{innerWidth:1400,addEventListener(){},scrollTo(){}},setTimeout:()=>0,clearTimeout(){},confirm:()=>true,Blob,URL,URLSearchParams,CSS:{escape:s=>s}});
vm.runInContext(fs.readFileSync(path.join(__dirname,'web/app.js'),'utf8'),context);const run=code=>vm.runInContext(code,context);
const flush=()=>new Promise(resolve=>setImmediate(resolve));
(async()=>{
 await flush();
 assert.equal(run('catalog.total'),8654);assert.equal(run('catalog.courses.length'),30);assert.equal(run('data.timetable.course_ids.length'),0);
 el('courseSearch').value='컴퓨팅핵심';await run('loadCatalog(1)');assert.equal(run('catalog.matched'),4);
 const event={target:{closest:()=>({dataset:{courseId:'2026-2-F37.204-002'}})}};
 for(const fn of el('courseList').events.click)await fn(event);
 assert.equal(run('data.timetable.course_ids[0]'),'2026-2-F37.204-002');
 assert(el('weeklySchedule').innerHTML.includes('컴퓨팅 핵심'));
 assert(el('weeklySchedule').innerHTML.includes('10:00'));
 assert(el('selectedCourses').innerHTML.includes('우현제'));
 el('courseSearch').value='';await run('loadCatalog(2)');
 assert.equal(run('catalog.page'),2);assert.equal(run('data.timetable.course_ids.length'),1);
 assert.equal(run('knownCourse("2026-2-F37.204-002").professor'),'우현제');
 // 캐시/검색 페이지에 없어도 입력 파일의 선택 강좌를 복원한다.
 run('courseCache.delete("2026-2-F31.110-002");data.timetable.course_ids=["2026-2-F31.105-001","2026-2-F31.110-002"]');
 await run('rebuildTimetable()');assert.equal(run('schedule.selected_courses.length'),2);
 assert(calls.some(x=>x.startsWith('/api/catalog/selected?')));
 assert(el('selectedCourses').innerHTML.includes('수학 2'));
 for(const fn of el('gapList').events.click)fn({target:{closest:()=>({dataset:{applyGap:'0'}})}});
 assert.equal(run('data.request.weekday'),0);assert.equal(run('data.request.start_time'),'10:50');assert.equal(run('data.request.end_time'),'12:30');
 assert.equal(run('data.request.start'),'25동 101호');assert.equal(run('data.edges.length'),0);
 assert.equal(run('data.request.buffer'),null);
 context.unknownId=fixtures.unknown_id;run('data.timetable.course_ids=[unknownId]');await run('rebuildTimetable()');
 assert(el('conflictNotice').textContent.includes('수업 시간을 직접 입력'));
 assert(!el('gapList').innerHTML.includes('data-apply-gap'));
 // 시간 기반 배치와 공강 선택은 목록 및 격자에서 같은 입력을 사용한다.
 assert(el('weeklySchedule').innerHTML.includes('week-grid'));
 const lanes=JSON.parse(run('JSON.stringify(layoutDay([{start:"09:00",end:"10:00"},{start:"09:30",end:"11:00"},{start:"10:30",end:"11:30"},{start:"12:00",end:"13:00"}]).map(r=>[r.lane,r.lanes]))'));
 assert.deepEqual(lanes,[[0,2],[1,2],[0,2],[0,1]]);
 context.unknownId=fixtures.unknown_id;run('data.timetable.course_ids=["2026-2-F37.204-002"]');await run('rebuildTimetable()');
 assert.equal(run('schedule.buildings.length'),1);
 assert(el('weeklySchedule').innerHTML.includes('top:11.11111111111111%'));
 assert(!el('weeklySchedule').innerHTML.includes('data-apply-gap="0"'));
 assert.equal(run('applyGap(0)'),false);
 run('data.timetable.course_ids=["2026-2-F31.105-001","2026-2-F31.110-002"]');await run('rebuildTimetable()');
 assert.equal(run('applyGap(0)'),true);
 assert.equal(el('planGapSelect').value,'0');assert.equal(el('manualGapFields').open,false);
 assert(el('selectedGapSummary').innerHTML.includes('100'));
 // 방향별 시간 수정은 반대 방향의 기존 관측치를 보존한다.
 run('data=emptyData();schedule=null;data.nodes=["A","B","C"];data.request.start="A";data.request.end="C";data.places=[{node:"B",accessible:true,restaurant:false}];data.edges=[{from:"A",to:"B",minutes:8,bidirectional:true}];upsertWalkEdge({from:"A",to:"B",minutes:12,bidirectional:false})');
 assert.equal(run('data.edges.length'),2);assert(run('routeExists("B","A")'));assert(!run('routeExists("B","C")'));
 run('upsertWalkEdge({from:"B",to:"A",minutes:10,bidirectional:false})');assert.equal(run('data.edges.find(e=>e.from==="B").minutes'),10);
 run('upsertWalkEdge({from:"A",to:"B",minutes:6,bidirectional:true})');assert.equal(run('data.edges.length'),1);
 /* 아래 좌표는 단위 검증용 합성 값이며 실제 장소 조사값이 아니다. */
 run('geoState()["node:A"]={name:"A",lat:37.46,lng:126.95,source_url:"https://naver.me/synthetic-fixture"};geoState()["node:B"]={name:"B",lat:37.47,lng:126.96,source_url:"https://naver.me/synthetic-fixture"};renderGeography()');
 el('walkFrom').value='A';el('walkTo').value='B';run('renderWalkLinks()');assert(el('walkMapLinks').innerHTML.includes('/-/walk'));
 assert(el('buildingList').innerHTML.includes('위치 확인'));
 el('naverClientId').value='key-must-stay-in-form';el('naverClientSecret').value='secret-must-stay-in-form';
 assert(!run('JSON.stringify(data)').includes('secret-must-stay-in-form'));
 assert(!run('JSON.stringify(data)').includes('key-must-stay-in-form'));
 el('walkMinutes').value='9';el('walkDistance').value='600';el('walkSourceUrl').value='https://naver.me/synthetic-fixture';el('walkCheckedOn').value='2026-11-01';el('walkConfirmed').checked=true;el('walkBoth').checked=false;
 for(const fn of el('walkForm').events.submit)await fn({preventDefault(){}});
 assert.equal(run('data.edges.find(e=>e.from==="A"&&e.to==="B").minutes'),9);
 assert.equal(run('data.edges.find(e=>e.from==="A"&&e.to==="B").source'),'naver_maps_user_verified');
 assert(el('edgeList').innerHTML.includes('2026-11-01'));
 assert.equal(run('safeMapUrl("javascript:alert(1)")'),'#');
 assert.equal(run('safeMapUrl("https://map.naver.com.evil.example/path")'),'#');
 console.log('UI state checks passed: XLS search, paging, selection/restore, hour grid, overlap lanes, gap application, pending-time block, deduplicated buildings, directed route update, walking provenance, credential separation');
})().catch(e=>{console.error(e);process.exitCode=1;});
