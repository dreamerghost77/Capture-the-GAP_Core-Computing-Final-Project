'use strict';
importScripts('pages-engine.js'+self.location.search);
const ready=Promise.all(['catalog','campus','routing','policy'].map(async name=>{
  const response=await fetch(`data/${name}.json${self.location.search}`);
  if(!response.ok)throw Error('웹 실행 자료를 불러오지 못했어요. 잠시 후 새로고침해 주세요.');
  return response.json();
})).then(([catalog,campus,routing,policy])=>GapPagesEngine.create({catalog,campus,routing,policy}));
// Handle rejection even before the first UI request arrives.
ready.catch(()=>{});
self.onmessage=async ({data:{id,url,data}})=>{
  try{self.postMessage({id,result:(await ready).request(url,data)});}
  catch(error){self.postMessage({id,error:error.message || '계산하지 못했어요.'});}
};
