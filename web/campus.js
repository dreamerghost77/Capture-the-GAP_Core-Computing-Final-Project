/* Persistent campus workspace. Location and walking facts are entered with provenance. */
(() => {
  'use strict';
  const el = id => document.getElementById(id);
  const escape = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const categories = {library:'도서관·학술정보관',cafe:'카페',study_building:'학습·연구동',study_space:'열람·학습실',student_space:'학생공간',restaurant:'식당',cultural:'문화시설',sports:'체육시설',outdoor:'야외공간',department_room:'과방',club_room:'동아리방',classroom:'강의동',other:'기타 시설',waypoint:'보행 경유점'};
  const purposeLabels={study:'집중 공부',laptop:'노트북 과제',rest:'휴식'};
  const isCandidate=p=>typeof p.candidate==='boolean'?p.candidate:!['classroom','waypoint','other'].includes(p.category);
  const candidates=()=>Array.isArray(snapshot.candidates)?snapshot.candidates.filter(isCandidate):snapshot.places.filter(isCandidate);
  const records=()=>[...new Map([...snapshot.places,...candidates()].map(p=>[p.id,p])).values()];
  const scoreLabels = {quiet:'조용함',uncrowded:'좌석 여유',preference:'개인 선호',study:'공부 시설',laptop:'과제 시설',rest:'휴식 시설'};
  const weights = {study:{quiet:45,uncrowded:15,facility:30,preference:10},laptop:{quiet:20,uncrowded:15,facility:50,preference:15},rest:{quiet:20,uncrowded:25,facility:25,preference:30}};
  const days = ['월','화','수','목','금','토','일'];
  let snapshot = {places:[],edges:[],bindings:[],stats:{}}, selected = new Set(), filter = 'candidates', ready = false, lookup = [], searchGeneration = 0, selectedPlan = null;
  let resultsGeneration = 0, activeGap = null, initialLoad = null, mapExtent='route';
  const safeURL = value => {try { const u=new URL(value); return u.protocol==='https:'&&!u.username&&!u.password ? u.href : ''; } catch { return ''; }};
  const status = (message, failed=false) => {el('campusStatus').textContent=message;el('campusStatus').classList.toggle('campus-error',failed);};
  const pretty = n => Number.isFinite(Number(n)) ? Number(n).toFixed(1).replace(/\.0$/, '') : '—';
  const clock = n => {const total=Math.round(Number(n));return `${String(Math.floor(total/60)).padStart(2,'0')}:${String(total%60).padStart(2,'0')}`;};
  const displayName = p => p.building_number ? `${p.building_number}동 · ${p.name}` : p.name;
  const name = id => {const p=snapshot.places.find(p=>p.id===id);return p?displayName(p):id;};
  const options = () => '<option value="">장소 선택</option>'+snapshot.places.filter(p=>p.category!=='waypoint').map(p=>`<option value="${escape(p.id)}">${escape(displayName(p))}</option>`).join('');
  function resolvePlace(value) {
    if(bindings().some(b=>b.room===value)) return value;
    if(snapshot.places.some(p=>p.id===value))return value;
    const matches=snapshot.places.filter(p=>p.name===value||displayName(p)===value||(p.building_number&&`${p.building_number}동`===value));
    if(matches.length>1)throw new Error('이름이 같은 장소가 있어요. 강의실 연결을 저장하거나 장소 ID를 입력하세요.');
    return matches[0]?.id||value;
  }
  function matchesPlace(p,query) {
    const numbered=/^([a-z0-9]+(?:-[a-z0-9]+)*)동$/.exec(query);
    if(numbered)return String(p.building_number||'').toLowerCase()===numbered[1];
    return `${displayName(p)} ${p.name} ${p.department||''} ${p.room||''} ${p.building_number||''}동`.replace(/\s/g,'').toLowerCase().includes(query);
  }
  function rememberSelection(){try{localStorage.setItem('gap-campus-candidates-v2',JSON.stringify([...selected]));}catch{}}
  const bindings = () => Array.isArray(snapshot.bindings) ? snapshot.bindings : Object.entries(snapshot.bindings||{}).map(([room,value])=>({room,...value}));
  async function request(path,payload) {
    const response=await fetch(path,payload===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    const body=await response.json();
    if(!response.ok) throw new Error(body.error || '요청을 처리하지 못했어요. 입력과 서버 연결을 확인하세요.');
    return body;
  }
  function pane(value) {
    if(value==='timetable'){document.querySelector('[data-view="timetable"]')?.click();return;}
    for(const [key,id] of [['recommend','campusRecommendPane'],['places','campusPlacesPane'],['routes','campusRoutesPane']]) el(id).hidden=key!==value;
    document.querySelectorAll('[data-campus-pane]').forEach(b=>{b.classList.toggle('active',b.dataset.campusPane===value);b.setAttribute('aria-pressed',String(b.dataset.campusPane===value));});
  }
  function stale() {
    resultsGeneration++;
    if(el('campusRecommendBtn')){el('campusRecommendBtn').disabled=false;el('campusRecommendBtn').textContent='이 공강에 맞는 장소 추천';}
    selectedPlan=null;
    el('campusResults').innerHTML='<div class="panel campus-empty"><h3>조건에 맞춰 다시 추천해 주세요</h3><p>장소·경로 또는 공강 조건이 바뀌었어요.</p></div>';
    renderMap();
  }
  async function refresh() {
    const data=await request('/api/campus');
    snapshot=data;
    if(!Array.isArray(snapshot.places)||!Array.isArray(snapshot.edges)) throw new Error('캠퍼스 데이터 형식을 확인할 수 없어요.');
    if(!ready) {
      let saved=null;try{saved=JSON.parse(localStorage.getItem('gap-campus-candidates-v2'));}catch{}
      selected=new Set(Array.isArray(saved)?saved.filter(id=>candidates().some(p=>p.id===id)):candidates().map(p=>p.id));
    }
    else selected=new Set([...selected].filter(id=>candidates().some(p=>p.id===id)));
    ready=true;
    el('campusSummary').innerHTML=`<strong>${snapshot.places.filter(p=>p.category!=='waypoint').length}</strong>개 장소 <span>·</span> <strong>${snapshot.edges.length}</strong>개 직접 등록 경로<br><small>강의실 ${bindings().length}곳 연결${snapshot.metadata?.source?.reference_paths?.length?` · 지도 도형 ${snapshot.metadata.source.reference_paths.length}개`:''}</small>`;
    renderCandidateOverview();renderPlaces(); renderRoutes();renderMap();
  }
  function renderCandidateOverview() {
    const all=candidates(),located=all.filter(p=>p.location_known!==false&&Number.isFinite(p.lat)&&Number.isFinite(p.lng));
    const buildingCount=all.filter(p=>p.scope!=='named_space').length;
    const metadata=snapshot.metadata?.candidate_catalog?.metadata||{},missing=metadata.missing_categories||[];
    const coverage=metadata.scope||'저장된 교내 시설을 대상으로 분류했습니다.';
    el('campusCandidateOverview').innerHTML=`<div><strong>${all.length}</strong><span>공강 후보</span></div><div><strong>${buildingCount}</strong><span>건물 단위</span></div><div><strong>${all.length-buildingCount}</strong><span>명명된 세부 공간</span></div><div><strong>${located.length}</strong><span>좌표 연결</span></div><p>${escape(coverage)}. 세부 위치가 아직 없는 공간도 후보에 포함하며 운영시간·권한·점수로 걸러내지 않았습니다.${missing.length?`<br>현재 출처에서 구체 명칭을 확보하지 못한 종류: ${missing.map(escape).join(' · ')}.`:''}</p>`;
    const counts=Object.fromEntries(Object.keys(categories).map(k=>[k,all.filter(p=>p.category===k).length]));
    const filters=[['candidates',`전체 후보 ${all.length}`],...Object.entries(categories).filter(([k])=>counts[k]).map(([k,label])=>[k,`${label} ${counts[k]}`]),['','전체 지도 시설']];
    el('campusCategoryFilters').innerHTML=filters.map(([key,label])=>`<button type="button" class="${key===filter?'active':''}" data-campus-filter="${key}" aria-pressed="${key===filter}">${escape(label)}</button>`).join('');
  }
  function roomDocumentation(place) {
    const historical=place.location_status==='documented_historical';
    const unassigned=place.location_status==='assignment_unverified';
    if(!place.department&&!place.room&&!historical&&!unassigned)return '';
    const room=place.room?`${place.room}${String(place.room).endsWith('호')?'':'호'}`:'';
    const location=[place.building_number?`${place.building_number}동`:'',room].filter(Boolean).join(' ');
    const date=place.source_date||place.candidate_source?.source_date||'';
    return `<div class="campus-room-document">${place.department?`<strong>${escape(place.department)}</strong>`:''}${location?`<span>문서에 기재된 위치 · ${escape(location)}</span>`:''}${date?`<span>자료 시점 · ${escape(date)}</span>`:''}${historical?'<span class="campus-historical-status">과거 문서 근거 · 현재 위치 미검증</span>':''}${unassigned?'<span class="campus-assignment-status">학과·반·동아리 배정 미확인</span>':''}</div>`;
  }
  function renderPlaces() {
    const query=el('campusPlaceSearch').value.trim().replace(/\s/g,'').toLowerCase(),purpose=el('campusPurposeFilter').value;
    const pool=filter===''?records():candidates();
    const entries=pool.filter(p=>p.category!=='waypoint'&&(!filter||filter==='candidates'||p.category===filter)&&(!query||matchesPlace(p,query))&&(!purpose||!p.purposes?.length||p.purposes.includes(purpose)));
    el('campusCandidateCount').textContent=`표시 ${entries.length}곳 · 전체 후보 ${candidates().length}곳 · 추천 비교에 ${selected.size}곳 선택`;
    el('campusPlaceCards').setAttribute('aria-label',`검색 결과 ${entries.length}곳`);
    el('campusPlaceCards').innerHTML=entries.length?entries.map(p=>{
      const candidate=isCandidate(p),located=p.location_known!==false&&Number.isFinite(p.lat)&&Number.isFinite(p.lng);
      const purposeText=(p.purposes||[]).map(x=>purposeLabels[x]||x).join(' · ');
      const evidence=p.candidate_reason||p.selection_reason||(candidate?'직접 등록한 공강 후보':'시설의 이름·용도 확인 후 후보로 분류할 수 있어요.');
      const source=safeURL(p.candidate_source?.url||p.source_url);
      return `<article class="campus-place-card"><div class="campus-card-top"><span class="campus-category">${escape(categories[p.category]||p.category)}</span>${candidate?`<label class="check-label"><input type="checkbox" data-campus-candidate="${escape(p.id)}" ${selected.has(p.id)?'checked':''}>후보 선택</label>`:'<span class="helper">지도 시설</span>'}</div><button type="button" class="campus-place-name" data-campus-edit="${escape(p.id)}">${escape(displayName(p))}</button><p class="campus-candidate-purpose">${candidate?'공강 후보':'미분류 시설'}${purposeText?' · '+escape(purposeText):''}</p><p class="helper campus-candidate-reason">${escape(evidence)}</p>${roomDocumentation(p)}<div class="campus-card-meta"><span>${p.scope==='named_space'?'시설 단위':'건물 단위'} · ${located?'좌표 연결됨':'세부 위치 미연결'}</span>${source?`<a href="${escape(source)}" target="_blank" rel="noopener noreferrer">선정 근거 ↗</a>`:''}</div>${!located&&p.parent_place_id?`<button type="button" class="text-btn campus-parent-link" data-campus-parent="${escape(p.parent_place_id)}">소속 건물 위치 보기</button>`:''}</article>`;
    }).join(''):'<div class="campus-empty panel"><h3>검색 조건에 맞는 후보가 없어요</h3><p>종류나 목적 필터를 바꾸거나 장소를 직접 추가해 주세요.</p></div>';
  }
  function renderRoutes() {
    for(const id of ['campusBindingPlace']){const old=el(id).value;el(id).innerHTML=options();el(id).value=old;}
    el('campusMapPlaces').innerHTML=snapshot.places.filter(p=>p.category!=='waypoint').map(p=>`<option value="${escape(displayName(p))}"></option>`).join('');
    el('campusRouteNodes').innerHTML=snapshot.places.map(p=>`<option value="${escape(p.id)}" label="${escape(displayName(p))} · ${escape(categories[p.category]||p.category)}"></option>`).join('');
    el('campusRoomOptions').innerHTML=[...new Set([...bindings().map(b=>b.room),...snapshot.places.filter(p=>p.category!=='waypoint').map(displayName)])].map(room=>`<option value="${escape(room)}"></option>`).join('');
    el('campusBindings').innerHTML=bindings().map(b=>`<button type="button" class="campus-saved-item" data-campus-binding="${escape(b.room)}"><strong>${escape(b.room)}</strong><span>${escape(name(b.place_id))} · 실내 ${pretty(b.indoor_minutes)}분</span></button>`).join('')||'<p class="helper">아직 연결한 강의실이 없어요.</p>';
    const shown=snapshot.edges.filter(e=>e.kind!=='osm').slice(0,80);
    el('campusEdges').innerHTML=shown.map(e=>`<div class="campus-saved-item"><strong>${escape(name(e.from))} ${e.bidirectional?'↔':'→'} ${escape(name(e.to))}</strong><span>${pretty(e.minutes)}분 · ${escape(e.kind==='osm'?'보행로 기반 추정':e.checked_on||'확인한 경로')}</span></div>`).join('')||'<p class="helper">저장된 경로가 없어요. 지도의 도보 경로부터 확인해 주세요.</p>';
    renderWalkLink();
  }
  function renderMap() {
    document.querySelectorAll('[data-campus-map-extent]').forEach(button=>{const chosen=selectedPlan?mapExtent:'campus';button.disabled=button.dataset.campusMapExtent==='route'&&!selectedPlan;button.classList.toggle('active',button.dataset.campusMapExtent===chosen);button.setAttribute('aria-pressed',String(button.dataset.campusMapExtent===chosen));});
    const places=snapshot.places.filter(p=>p.category!=='waypoint'&&Number.isFinite(p.lat)&&Number.isFinite(p.lng));
    if(!places.length){el('campusMap').innerHTML='<div class="campus-map-empty"><span aria-hidden="true">⌖</span><strong>관악캠퍼스의 내 장소를 연결해요</strong><p>확인한 좌표가 저장되면 여기에 표시됩니다.</p></div>';return;}
    const source=snapshot.metadata?.source||{}, referenceBuildings=source.reference_buildings||[], referencePaths=source.reference_paths||[];
    const hasBasemap=referenceBuildings.length||referencePaths.length;
    let route=[],routeSides=[];
    const coords=selectedPlan?.path_coordinates;
    if(Array.isArray(coords)){route=[coords];routeSides=['inbound'];}
    else if(coords)for(const [side,segments] of Object.entries(coords))if(Array.isArray(segments))for(const line of segments){route.push(line);routeSides.push(side);}
    const normalize=p=>Array.isArray(p)?{lat:p[0],lng:p[1]}:p;
    route=route.map(line=>line.map(normalize).filter(p=>p&&Number.isFinite(p.lat)&&Number.isFinite(p.lng)));
    const schematic=(selectedPlan?.route_sources||[]).filter(edge=>!edge.geometry).map(edge=>[snapshot.places.find(p=>p.id===edge.from),snapshot.places.find(p=>p.id===edge.to)]).filter(line=>line.every(Boolean));
    // Start with the selected journey. Whole-campus view remains available for browsing.
    const routeIDsForBounds=new Set([selectedPlan?.anchor_place_id,selectedPlan?.place_id,...(selectedPlan?.inbound_node_ids||[]),...(selectedPlan?.outbound_node_ids||[])]);
    const journey=[...route.flat(),...schematic.flat(),...places.filter(place=>routeIDsForBounds.has(place.id))];
    const zoomJourney=selectedPlan&&mapExtent==='route'&&journey.length;
    const points=zoomJourney?journey:hasBasemap?places:[...places,...route.flat(),...schematic.flat()];
    let minX=Math.min(...points.map(p=>p.lng)),maxX=Math.max(...points.map(p=>p.lng)),minY=Math.min(...points.map(p=>p.lat)),maxY=Math.max(...points.map(p=>p.lat));
    if(zoomJourney){const padX=Math.max((maxX-minX)*.18,.00035),padY=Math.max((maxY-minY)*.18,.0003);minX-=padX;maxX+=padX;minY-=padY;maxY+=padY;}
    const mapHeight=hasBasemap?480:360, centerY=mapHeight/2;
    const dx=Math.max(maxX-minX,0.001),dy=Math.max(maxY-minY,0.001),scale=Math.min(540/(dx*Math.cos(37.46*Math.PI/180)),(mapHeight-60)/dy);
    const position=p=>[310+(p.lng-(minX+maxX)/2)*Math.cos(37.46*Math.PI/180)*scale,centerY-(p.lat-(minY+maxY)/2)*scale];
    const xy=p=>position(p).map(n=>n.toFixed(1)).join(',');
    const roads=referencePaths.map(path=>{
      if(!Array.isArray(path.geometry))return '';
      const line=path.geometry.map(normalize).filter(p=>p&&Number.isFinite(p.lat)&&Number.isFinite(p.lng));
      if(line.length<2)return '';
      const color=path.kind==='green'?'#b9d8b1':path.kind==='road'?'#d5deda':'#d9cbb0';
      return `<polyline class="campus-reference-path" points="${line.map(xy).join(' ')}" fill="none" stroke="${color}" stroke-width="${path.kind==='road'?3:path.kind==='green'?2:1.2}" stroke-linejoin="round"><title>${path.kind==='footway'?'보도':path.kind==='road'?'도로':'녹지'} 공개 지도 도형 · 실제 통행 여부와 차이가 있을 수 있음</title></polyline>`;
    }).join('');
    const footprints=referenceBuildings.map(b=>{
      const geometry=b.geometry;if(!geometry)return '';
      const polygons=geometry.type==='Polygon'?[geometry.coordinates]:geometry.type==='MultiPolygon'?geometry.coordinates:[];
      const path=polygons.map(rings=>rings.map(ring=>ring.map((v,i)=>`${i?'L':'M'}${xy({lng:v[0],lat:v[1]})}`).join(' ')+' Z').join(' ')).join(' ');
      return path?`<path class="campus-reference-building" d="${path}" fill="#ccd9d2" stroke="#a5bab0" stroke-width=".6" fill-rule="evenodd"><title>${escape(b.name||'건물 윤곽')} · 공개 지도 기준</title></path>`:'';
    }).join('');
    const dashed=schematic.map(line=>`<polyline points="${line.map(xy).join(' ')}" fill="none" stroke="#748d83" stroke-width="3" stroke-dasharray="6 5"><title>경로 연결 개략선 · 실제 보행선 모양은 미등록</title></polyline>`).join('');
    const connectorKeys=new Set((selectedPlan?.route_sources||[]).filter(edge=>edge.kind==='estimated_access_connector'&&Array.isArray(edge.geometry)).map(edge=>JSON.stringify(edge.geometry)));
    const lines=route.map((line,i)=>{const connector=connectorKeys.has(JSON.stringify(line.map(point=>[point.lat,point.lng])));return `<polyline class="${connector?'campus-route-connector':'campus-route-segment'}" points="${line.map(xy).join(' ')}" fill="none" stroke="${routeSides[i]==='outbound'?'#b47d40':'#168e80'}" stroke-width="4" ${connector?'stroke-dasharray="6 5"':''} stroke-linejoin="round" stroke-linecap="round"><title>${connector?'건물 접근 추정 구간':'지도선 기반 추정 이동 경로'}</title></polyline>`;}).join('');
    const query=el('campusMapSearch').value.trim().replace(/\s/g,'').toLowerCase();
    const matches=p=>query&&matchesPlace(p,query);
    const routeIDs=new Set([...(selectedPlan?.inbound_node_ids||[]),...(selectedPlan?.outbound_node_ids||[])]);
    const boxes=[];
    const ordered=[...places].sort((a,b)=>Number(!!matches(b))-Number(!!matches(a))||Number(routeIDs.has(b.id))-Number(routeIDs.has(a.id))||Number(b.category==='library')-Number(a.category==='library'));
    const dots=ordered.map(p=>{
      const [x,y]=position(p);if(x<0||x>620||y<0||y>mapHeight)return '';const focused=matches(p),important=focused||routeIDs.has(p.id)||(selected.size<=12&&selected.has(p.id))||p.category==='library';
      let label=places.length<30||focused||important;
      const text=displayName(p),width=Math.min(190,text.length*9),box={x:Math.min(x+8,610-width),y:y-9,w:width,h:14};
      if(label&&!focused&&boxes.some(b=>box.x<b.x+b.w&&box.x+box.w>b.x&&box.y<b.y+b.h&&box.y+box.h>b.y))label=false;
      if(label)boxes.push(box);
      return `<g><circle cx="${x}" cy="${y}" r="${focused?6:important?4:2}" fill="${focused?'#c57239':important?'#168e80':'#7b9187'}" stroke="white" stroke-width="${important?1.4:.6}"/>${label?`<text x="${box.x}" y="${box.y}" class="campus-map-label ${focused?'campus-map-focus':''}">${escape(text)}</text>`:''}<title>${escape(p.name)}</title></g>`;
    }).reverse().join('');
    el('campusMap').innerHTML=`<svg viewBox="0 0 620 ${mapHeight}" role="img" aria-label="관악캠퍼스 공개 지도 도형과 선택한 추천 경로"><title>등록 건물·도로의 참고 지도와 별도로 확인한 추천 경로</title><defs><pattern id="campusMapGrid" width="30" height="30" patternUnits="userSpaceOnUse"><path d="M30 0H0V30" fill="none" stroke="#e0ebe6" stroke-width=".6"/></pattern></defs><rect width="620" height="${mapHeight}" fill="#f3f8f5"/><rect width="620" height="${mapHeight}" fill="url(#campusMapGrid)"/>${roads}${footprints}<text x="22" y="30" class="campus-map-label">N ↑</text>${dashed}${lines}${dots}</svg>${selectedPlan?'<div class="campus-route-legend"><span><i class="inbound"></i>가는 길</span><span><i class="outbound"></i>돌아오는 길</span><span><i class="access"></i>건물 접근 추정</span></div>':''}${schematic.length?'<p class="helper">점선은 확인한 도보 연결의 개략선이며 실제 경로 모양이 아닙니다.</p>':''}${query?`<p class="helper">검색한 건물 ${places.filter(matches).length}곳을 주황색으로 표시했어요.</p>`:''}`;
    el('campusMapProvenance').innerHTML=hasBasemap?`<span class="campus-map-key"><i class="building"></i>건물 윤곽 <i class="road"></i>도로 <i class="footway"></i>보도 도형</span><br>공개 지도의 건물과 길을 표시합니다. 추천에 표시한 선은 지도 기반으로 추정한 이동 경로입니다. 원자료 취득: 2026-10-27 (한국 시각). 건물 윤곽·명칭 대응은 검수 전이며 점은 출입구 위치가 아닙니다.<br><a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">© OpenStreetMap contributors · ODbL</a> · <a href="${escape(safeURL(source.source_page||source.source_url)||'https://www.openstreetmap.org/copyright') }" target="_blank" rel="noopener noreferrer">원본 자료 출처 ↗</a>`:'점은 저장한 건물 위치예요. 선은 연결 경로를 단순화한 표시이며 건물 내부 동선을 나타내지 않아요.';
  }
  function renderWalkLink() {
    let a,b;try{a=snapshot.places.find(p=>p.id===resolvePlace(el('campusEdgeFrom').value));b=snapshot.places.find(p=>p.id===resolvePlace(el('campusEdgeTo').value));}catch{}
    if(!a||!b){el('campusWalkLink').textContent='두 장소를 선택하면 네이버 지도 도보 확인 링크가 나타나요.';return;}
    const point=p=>{const r=6378137,x=r*p.lng*Math.PI/180,y=r*Math.log(Math.tan(Math.PI/4+p.lat*Math.PI/360));return `${x.toFixed(4)},${y.toFixed(4)},${encodeURIComponent(p.name)},,`;};
    el('campusWalkLink').innerHTML=`<a href="https://map.naver.com/p/directions/${point(a)}/${point(b)}/-/walk" target="_blank" rel="noopener noreferrer">${escape(a.name)} → ${escape(b.name)} 도보 확인 ↗</a>`;
  }
  function editPlace(place={}) {
    searchGeneration++;lookup=[];el('campusSearchResults').innerHTML='';el('campusPlaceForm').reset();
    for(const [id,key] of [['campusPlaceId','id'],['campusPlaceName','name'],['campusLat','lat'],['campusLng','lng'],['campusPlaceSource','source_url'],['campusPlaceDate','checked_on'],['campusPlaceNote','source_note']]) el(id).value=place[key]??'';
    el('campusPlaceCategory').value=place.category||'library';el('campusAccess').value=place.accessible===true?'yes':place.accessible===false?'no':'';
    el('campusHoursConfirmed').checked=place.hours!=null;
    days.forEach((_,i)=>el('campusHours'+i).value=(place.hours?.[i]||[]).map(pair=>pair.join('-')).join(','));
    Object.keys(scoreLabels).forEach(key=>{const n=['study','laptop','rest'].includes(key)?place.facility?.[key]:place[key];el('campusScore'+key).value=n==null?'':Math.round(n*100);});
    el('campusSearchQuery').value='서울대학교 관악캠퍼스 '+(place.name||'');
    const sourceContext=roomDocumentation(place);el('campusSourceContext').innerHTML=sourceContext;el('campusSourceContext').hidden=!sourceContext;
    el('campusPlaceEditor').open=true;el('campusPlaceEditor').scrollIntoView({behavior:'smooth',block:'start'});el('campusPlaceName').focus();
  }
  function renderWeights() {
    const w=weights[el('campusTask').value];
    el('campusWeights').innerHTML=Object.entries({quiet:'조용함',uncrowded:'좌석 여유',facility:'목적별 시설',preference:'개인 선호'}).map(([key,label])=>`<label class="field">${label}<input data-campus-weight="${key}" type="number" min="0" max="100" step="1" value="${w[key]}" required></label>`).join('');
  }
  function readPlace() {
    const score=key=>el('campusScore'+key).value===''?null:Number(el('campusScore'+key).value)/100;
    const hours=el('campusHoursConfirmed').checked?Object.fromEntries(days.map((_,i)=>[String(i),el('campusHours'+i).value.trim()?el('campusHours'+i).value.split(',').map(s=>s.trim().split('-').map(t=>t.trim())):[]])):null;
    const existing=records().find(p=>p.id===el('campusPlaceId').value);
    return {...Object.fromEntries(['candidate','candidate_reason','candidate_source','scope','purposes','parent_place_id','building_number','department','room','source_date','location_status'].filter(k=>existing?.[k]!==undefined).map(k=>[k,existing[k]])),id:el('campusPlaceId').value||undefined,name:el('campusPlaceName').value.trim(),category:el('campusPlaceCategory').value,lat:Number(el('campusLat').value),lng:Number(el('campusLng').value),source_url:el('campusPlaceSource').value.trim(),checked_on:el('campusPlaceDate').value,accessible:el('campusAccess').value===''?null:el('campusAccess').value==='yes',hours,quiet:score('quiet'),uncrowded:score('uncrowded'),preference:score('preference'),facility:{study:score('study'),laptop:score('laptop'),rest:score('rest')},source_note:el('campusPlaceNote').value.trim()};
  }
  function renderResults(result) {
    const automatic=result.mode==='automatic',missing=result.missing_bindings||[],plans=(result.ranked_plans||[]).slice(0,3),q=result.request||{};
    if(missing.length){
      const reasons=result.resolution?Object.values(result.resolution).filter(r=>!r.resolved).map(r=>r.reason).filter(Boolean):[];
      el('campusResults').innerHTML=`<div class="panel campus-empty"><h3>강의실 위치를 확인해 주세요</h3><p>${missing.map(escape).join(', ')}</p>${reasons.map(reason=>`<p>${escape(reason)}</p>`).join('')}<button type="button" class="btn btn-soft" data-campus-open="timetable">내 시간표에서 강의실 확인</button><button type="button" class="text-btn" data-campus-open="routes">직접 위치 연결</button></div>`;return;
    }
    const total=result.ranked_plan_count??result.ranked_plans?.length??0;
    let html=`<div class="campus-result-heading"><div><p class="eyebrow">${automatic?'MY BREAK, MY ROUTE':'SAVED ROUTES'}</p><h3>${escape(purposeLabels[q.task]||'공강')}에 맞는 ${plans.length?'추천 장소':'후보 비교'}</h3><p>${escape(q.start_time||'')}–${escape(q.end_time||'')} · ${escape(q.start||'')} → ${escape(q.end||'')}</p></div><span class="campus-model-badge">${automatic?'지도 기반 추정 이동시간<br>시설 종류 기본평가':'직접 등록한 이동·평가'}</span></div>`;
    if(automatic&&result.resolution?.start?.building_number&&result.resolution?.end?.building_number)html+=`<p class="helper campus-resolved-buildings">연결 건물: ${escape(result.resolution.start.building_number)}동 → ${escape(result.resolution.end.building_number)}동</p>`;
    const trip=result.direct_trip;
    if(trip)html+=`<div class="campus-direct">수업 사이 바로 이동하면 ${pretty(trip.minutes)}분${trip.estimated?' (추정)':''}${trip.feasible===false?' · 수업 사이 이동 시간이 부족해요':''}</div>`;
    if(plans.length)html+=`<p class="helper campus-result-count">이번 조건에서 비교 가능한 ${total}개 계획 중 상위 ${plans.length}곳이에요. 이동 시간과 남는 활동 시간을 함께 비교했어요.</p>`;
    html+=plans.map((p,i)=>{
      const scoreBasis=automatic&&p.suitability_estimated?'시설 종류 기본평가':'저장한 장소 평가';
      const routeNote=automatic?'지도 기반 추정 경로':p.estimated?'보행로 기반 추정 포함':'확인한 도보 시간';
      const sourceURLs=[...new Set((p.route_sources||[]).map(s=>safeURL(s.source_url)).filter(Boolean))];
      return `<article class="panel campus-result-card ${i===0?'campus-best':''}"><div class="campus-card-top"><span>${i===0?'가장 추천해요':`${i+1}번째 대안`}</span><span class="campus-kind">${escape(categories[p.category]||'공강 장소')}</span></div><h3>${escape(p.place)}</h3><p class="campus-purpose-match">${escape(purposeLabels[q.task]||'선택한 목적')} 적합도 ${pretty(Number(p.quality)*100)}점 · ${scoreBasis}</p><div class="campus-result-metrics"><div><strong>${pretty(p.activity_minutes)}<small>분</small></strong><span>머무를 시간</span></div><div><strong>${pretty(p.travel_minutes??p.walk_minutes)}<small>분</small></strong><span>오가는 이동</span></div><div><strong>${clock(p.arrival_next)}</strong><span>다음 강의실 도착</span></div></div><div class="campus-trip-line"><div><small>수업 종료</small><strong>${escape(q.start_time||'')}</strong></div><span>→ ${pretty(p.inbound_minutes)}분 →</span><div><small>공강 활동</small><strong>${clock(p.activity_start)}–${clock(p.activity_end)}</strong></div><span>→ ${pretty(p.outbound_minutes??(p.walk_minutes-p.inbound_minutes))}분 →</span><div><small>다음 수업</small><strong>${escape(q.end_time||'')}</strong></div></div><p class="helper">실내 이동 ${pretty(p.indoor_minutes||0)}분을 포함하고, 수업 전 ${pretty(q.buffer)}분의 여유를 확보해요.</p>${p.location_status==='documented_historical'?'<p class="campus-historical-status">과거 문서에 기재된 공간 · 현재 위치 미검증</p>':''}${p.location_status==='assignment_unverified'?'<p class="campus-assignment-status">학과·반·동아리 배정 미확인</p>':''}<details><summary>추천 이유와 이동 정보</summary><p>${escape(p.explanation||`활동 시간과 ${purposeLabels[q.task]||'목적'} 적합도를 함께 비교한 결과예요.`)}</p><p>${escape((p.inbound_path||[]).join(' → '))}<br>${escape((p.outbound_path||[]).join(' → '))}</p><p>${escape(p.location_note||'')} ${escape(p.source_note||'')}</p><p>${routeNote} · ${scoreBasis}. ${automatic?'실시간 혼잡·운영시간·출입 권한은 계산에 반영하지 않았어요.':''}</p>${automatic?`<p>${sourceURLs.slice(0,3).map((url,j)=>`<a href="${escape(url)}" target="_blank" rel="noopener noreferrer">지도 자료 ${j+1} ↗</a>`).join(' · ')}</p>`:`<ul>${(p.route_sources||[]).slice(0,12).map(source=>`<li>${escape(source.from_name||source.from||'')} → ${escape(source.to_name||source.to||'')} · ${pretty(source.minutes)}분 · ${source.kind==='verified'?'확인한 도보 시간':'추정 이동시간'} ${escape(source.checked_on||'')}</li>`).join('')}</ul>`}</details><button type="button" class="btn btn-soft" data-campus-plan="${i}" aria-pressed="${i===0}">이 장소의 이동 경로 보기</button></article>`;
    }).join('');
    if(plans.length>1)html+=`<section class="panel campus-comparison"><h3>대안 한눈에 비교</h3><div class="campus-comparison-scroll"><table><caption class="sr-only">공강 후보의 이동·활동·도착 시각 비교</caption><thead><tr><th>장소</th><th>이동</th><th>활동</th><th>수업 도착</th></tr></thead><tbody>${plans.map(p=>`<tr><th>${escape(p.place)}</th><td>${pretty(p.travel_minutes??p.walk_minutes)}분</td><td>${pretty(p.activity_minutes)}분</td><td>${clock(p.arrival_next)}</td></tr>`).join('')}</tbody></table></div></section>`;
    if(!plans.length)html+='<div class="panel campus-empty"><h3>이번 조건에서는 여유가 부족해요</h3><p>최소 활동 시간이나 준비 여유를 조절해 보세요. 지도에서 이동 경로를 찾지 못한 장소는 비교에서 빠질 수 있어요.</p></div>';
    if(result.rejected?.length)html+=`<details class="panel campus-rejected"><summary>이번 비교에서 제외된 후보 (${result.rejected.length})</summary><ul>${result.rejected.map(p=>`<li><strong>${escape(p.place||p.name||name(p.place_id))}</strong> · ${escape(p.reason||'조건 확인 필요')}</li>`).join('')}</ul></details>`;
    if(result.assumptions?.length)html+=`<details class="campus-model-details"><summary>계산 기준 보기</summary><ul>${result.assumptions.map(value=>`<li>${escape(value)}</li>`).join('')}</ul></details>`;
    el('campusResults').innerHTML=html;selectedPlan=plans[0]||null;mapExtent='route';el('campusMapSearch').value='';renderMap();
    el('campusResults').querySelectorAll('[data-campus-plan]').forEach(button=>button.addEventListener('click',()=>{selectedPlan=plans[Number(button.dataset.campusPlan)];mapExtent='route';el('campusMapSearch').value='';el('campusResults').querySelectorAll('[data-campus-plan]').forEach(other=>other.setAttribute('aria-pressed',String(other===button)));renderMap();el('campusMap').scrollIntoView({behavior:'smooth',block:'center'});}));
  }
  function syncActiveGapSettings(){
    if(!activeGap)return;
    if(el('campusStart').value!==activeGap.start||el('campusEnd').value!==activeGap.end||el('campusStartTime').value!==activeGap.start_time||el('campusEndTime').value!==activeGap.end_time||Number(el('campusDay').value)!==activeGap.weekday){activeGap=null;return;}
    if(!el('campusMinimum').value||!el('campusBuffer').value)return;
    const state=window.gapPlanner?.updateSettings(activeGap.id,{task:el('campusTask').value,min_activity:Number(el('campusMinimum').value),buffer:Number(el('campusBuffer').value)});
    if(state)activeGap.signature=state.signature;
  }
  async function runCampusRecommendation(){
    const form=el('campusRecommendForm');if(!form.reportValidity())return;
    syncActiveGapSettings();
    const useSelected=el('campusCandidateScope').value==='selected';
    if(useSelected&&!selected.size){status('후보 목록에서 비교할 장소를 선택하거나 교내 후보 전체로 바꿔주세요.',true);return;}
    const token=++resultsGeneration,button=el('campusRecommendBtn'),context=activeGap?{...activeGap}:null;
    const automatic=el('campusMode').value==='automatic';if(context)window.gapPlanner?.clearRecommendation(context.id);button.disabled=true;button.textContent='이동과 활동 시간을 비교하고 있어요';status('앞뒤 수업과 후보 장소의 동선을 계산하고 있어요.');
    const weightValues=Object.fromEntries([...el('campusWeights').querySelectorAll('input')].map(input=>[input.dataset.campusWeight,Number(input.value)]));
    try{
      if(initialLoad)await initialLoad;if(token!==resultsGeneration)return;
      const payload={start:resolvePlace(el('campusStart').value.trim()),end:resolvePlace(el('campusEnd').value.trim()),weekday:Number(el('campusDay').value),start_time:el('campusStartTime').value,end_time:el('campusEndTime').value,task:el('campusTask').value,buffer:Number(el('campusBuffer').value),min_activity:Number(el('campusMinimum').value),weights:weightValues};
      if(automatic){payload.mode='automatic';payload.limit=3;if(context){payload.start_meeting=context.previous;payload.end_meeting=context.next;}}
      if(useSelected)payload.place_ids=[...selected];
      const response=await request('/api/campus/recommend',payload);
      if(token!==resultsGeneration||context&&!window.gapPlanner?.isCurrent(context.id,context.signature))return;
      renderResults(response);
      if(context&&automatic&&response.ranked_plans?.[0])window.gapPlanner?.recordRecommendation(context.id,context.signature,response.ranked_plans[0]);
      status(response.ranked_plans?.length?'추천을 계산했어요. 오가는 시간과 머무를 시간을 비교해 보세요.':'이번 조건과 강의실 정보를 확인해 주세요.');
    }catch(error){if(token===resultsGeneration)status(error.message,true);}finally{if(token===resultsGeneration){button.disabled=false;button.textContent='이 공강에 맞는 장소 추천';}}
  }
  async function save(form,path,payload,message) {
    const button=form.querySelector('button[type="submit"]');if(button)button.disabled=true;
    try {const response=await request(path,payload);
      if(response.place){el('campusPlaceId').value=response.place.id;if(isCandidate(response.place))selected.add(response.place.id);}
      await refresh();rememberSelection();stale();status(message);} catch(e){status(e.message,true);} finally{if(button)button.disabled=false;}
  }
  el('campusHours').innerHTML=days.map((day,i)=>`<label class="field">${day}<input id="campusHours${i}" placeholder="휴무 또는 시간 입력"></label>`).join('');
  el('campusScores').innerHTML=Object.entries(scoreLabels).map(([key,label])=>`<label class="field">${label}<input id="campusScore${key}" type="number" min="0" max="100" step="1" placeholder="미확인"></label>`).join('');
  renderCandidateOverview();
  document.querySelectorAll('[data-campus-pane]').forEach(b=>b.addEventListener('click',()=>pane(b.dataset.campusPane)));
  el('view-campus').addEventListener('click',e=>{const b=e.target.closest('[data-campus-open]');if(b)pane(b.dataset.campusOpen);});
  el('campusCategoryFilters').addEventListener('click',e=>{const b=e.target.closest('[data-campus-filter]');if(!b)return;filter=b.dataset.campusFilter;el('campusCategoryFilters').querySelectorAll('button').forEach(x=>{x.classList.toggle('active',x===b);x.setAttribute('aria-pressed',String(x===b));});renderPlaces();});
  el('campusPlaceSearch').addEventListener('input',renderPlaces);
  el('campusPurposeFilter').addEventListener('change',renderPlaces);
  el('campusSelectAll').addEventListener('click',()=>{selected=new Set(candidates().map(p=>p.id));rememberSelection();renderPlaces();stale();});
  el('campusClearSelection').addEventListener('click',()=>{selected.clear();rememberSelection();renderPlaces();stale();});
  el('campusMapSearch').addEventListener('input',()=>{mapExtent='campus';renderMap();});
  document.querySelectorAll('[data-campus-map-extent]').forEach(button=>button.addEventListener('click',()=>{mapExtent=button.dataset.campusMapExtent;if(mapExtent==='route')el('campusMapSearch').value='';renderMap();}));
  el('campusPlaceCards').addEventListener('click',e=>{
    const parent=e.target.closest('[data-campus-parent]');if(parent){const p=snapshot.places.find(p=>p.id===parent.dataset.campusParent);if(p){pane('recommend');el('campusMapSearch').value=displayName(p);mapExtent='campus';renderMap();el('campusMap').scrollIntoView({behavior:'smooth',block:'center'});}return;}
    const b=e.target.closest('[data-campus-edit]');if(!b)return;
    const place=snapshot.places.find(p=>p.id===b.dataset.campusEdit);
    if(place){editPlace(place);return;}
    const record=candidates().find(p=>p.id===b.dataset.campusEdit);if(record){editPlace({...record,id:record.id,lat:null,lng:null,source_url:record.candidate_source?.url||record.source_url||''});status('후보는 이미 목록에 포함되어 있어요. 위치를 연결하려면 확인한 좌표와 날짜를 입력해 저장하세요.');}
  });
  el('campusPlaceCards').addEventListener('change',e=>{if(e.target.dataset.campusCandidate){const id=e.target.dataset.campusCandidate;e.target.checked?selected.add(id):selected.delete(id);rememberSelection();renderPlaces();stale();}});
  el('campusNewPlace').addEventListener('click',()=>editPlace());
  el('campusQuickPlaces').addEventListener('click',e=>{const b=e.target.closest('[data-campus-template]');if(b)editPlace(snapshot.places.find(p=>b.dataset.campusTemplate&&p.name===b.dataset.campusTemplate)||{name:b.dataset.campusTemplate,category:b.dataset.category});});
  el('campusPlaceForm').addEventListener('submit',async e=>{e.preventDefault();await save(e.target,'/api/campus/places',readPlace(),'장소 정보를 저장했어요. 후보 목록에 반영했어요.');});
  el('campusBindingForm').addEventListener('submit',e=>{e.preventDefault();save(e.target,'/api/campus/bindings',{room:el('campusBindingRoom').value.trim(),place_id:el('campusBindingPlace').value,indoor_minutes:Number(el('campusIndoor').value)},'강의실 연결을 저장했어요.');});
  el('campusBindings').addEventListener('click',e=>{const b=e.target.closest('[data-campus-binding]');if(!b)return;const binding=bindings().find(x=>x.room===b.dataset.campusBinding);el('campusBindingRoom').value=binding.room;el('campusBindingPlace').value=binding.place_id;el('campusIndoor').value=binding.indoor_minutes;el('campusBindingRoom').focus();});
  el('campusEdgeForm').addEventListener('submit',e=>{e.preventDefault();try{save(e.target,'/api/campus/edges',{from:resolvePlace(el('campusEdgeFrom').value),to:resolvePlace(el('campusEdgeTo').value),minutes:Number(el('campusEdgeMinutes').value),source_url:el('campusEdgeSource').value.trim(),checked_on:el('campusEdgeDate').value,walking_confirmed:el('campusEdgeConfirmed').checked,bidirectional:el('campusEdgeBoth').checked,kind:'verified'},'확인한 도보 경로를 저장했어요.');}catch(err){status(err.message,true);}});
  for(const id of ['campusEdgeFrom','campusEdgeTo'])el(id).addEventListener('change',renderWalkLink);
  el('campusTask').addEventListener('change',renderWeights);
  function changedRequest(){stale();el('campusRecommendBtn').disabled=false;el('campusRecommendBtn').textContent='이 공강에 맞는 장소 추천';syncActiveGapSettings();}
  el('campusRecommendForm').addEventListener('input',changedRequest);
  el('campusRecommendForm').addEventListener('change',changedRequest);
  el('campusRecommendForm').addEventListener('submit',e=>{e.preventDefault();runCampusRecommendation();});
  el('campusBackToTimetable').addEventListener('click',()=>pane('timetable'));
  el('campusSearchBtn').addEventListener('click',async()=>{
    const token=++searchGeneration;el('campusSearchBtn').disabled=true;el('campusSearchResults').textContent='네이버 검색 결과를 가져오고 있어요.';
    try {const r=await request('/api/maps/search',{query:el('campusSearchQuery').value.trim(),client_id:el('naverClientId')?.value.trim()||'',client_secret:el('naverClientSecret')?.value.trim()||''});if(token!==searchGeneration)return;lookup=r.items||[];el('campusSearchResults').innerHTML=lookup.map((p,i)=>`<div class="campus-search-candidate"><strong>${escape(p.name)}</strong><p>${escape(p.address)}</p><button type="button" class="btn btn-soft" data-campus-search-result="${i}">관악캠퍼스의 이 장소가 맞아요</button></div>`).join('')||'<p>검색 결과가 없어요. 검색어를 바꾸거나 직접 좌표를 확인하세요.</p>';}catch(e){if(token===searchGeneration)el('campusSearchResults').textContent=e.message;}finally{el('campusSearchBtn').disabled=false;}
  });
  el('campusSearchResults').addEventListener('click',e=>{const b=e.target.closest('[data-campus-search-result]');if(!b)return;const p=lookup[Number(b.dataset.campusSearchResult)];if(!p)return;el('campusPlaceName').value=p.name;el('campusLat').value=p.lat;el('campusLng').value=p.lng;el('campusPlaceSource').value=p.source_url;el('campusPlaceDate').value=(p.checked_at||'').slice(0,10);status('검색 후보를 입력했어요. 장소 이름과 좌표를 확인한 뒤 저장하세요.');});
  el('campusExportBtn').addEventListener('click',async()=>{try{const data=await request('/api/campus/export'),url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'})),a=document.createElement('a');a.href=url;a.download='gwanak_campus.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);status('캠퍼스 데이터를 내려받았어요.');}catch(e){status(e.message,true);}});
  el('campusImportBtn').addEventListener('click',()=>el('campusImportFile').click());
  el('campusImportFile').addEventListener('change',async e=>{const file=e.target.files[0];if(!file)return;try{if(file.size>40*1024*1024)throw new Error('40MB 이하의 캠퍼스 JSON 파일을 선택하세요.');const data=JSON.parse((await file.text()).replace(/^\uFEFF/,''));await request('/api/campus/import',data);await refresh();stale();status('캠퍼스 데이터를 가져왔어요. 후보 장소와 경로를 확인하세요.');}catch(err){status(err.message,true);}finally{e.target.value='';}});
  window.addEventListener('campus-gap',e=>{
    const gap=e.detail||{};stale();
    const start=gap.start||gap.previous?.node_label||'',end=gap.end||gap.next?.node_label||'';
    activeGap={...gap,start,end};
    el('campusStart').value=start;el('campusEnd').value=end;el('campusDay').value=String(gap.weekday??0);el('campusStartTime').value=gap.start_time||'';el('campusEndTime').value=gap.end_time||'';
    el('campusTask').value=gap.task||'study';el('campusMinimum').value=gap.min_activity??20;el('campusBuffer').value=gap.buffer??5;el('campusMode').value='automatic';el('campusCandidateScope').value='all';renderWeights();
    el('campusGapSource').textContent=`내 시간표 · ${days[gap.weekday]||''}요일 ${gap.start_time||''}–${gap.end_time||''}`;el('campusBindingRoom').value=start;pane('recommend');
    status('시간표의 공강과 목적을 가져왔어요.');if(gap.auto_recommend)runCampusRecommendation();
  });
  window.addEventListener('campus-timetable-changed',()=>{if(activeGap){activeGap=null;stale();el('campusRecommendBtn').disabled=false;el('campusRecommendBtn').textContent='이 공강에 맞는 장소 추천';status('시간표가 바뀌었어요. 새 공강에서 다시 추천해 주세요.');}});
  window.addEventListener('campus-gap-settings-changed',e=>{if(activeGap?.id===e.detail.id&&activeGap.signature!==e.detail.signature){stale();status('이 공강의 목적이나 시간이 바뀌었어요. 새 조건으로 추천해 주세요.');}});
  renderWeights();renderMap();pane('recommend');initialLoad=refresh().catch(error=>{status(error.message,true);});
})();
