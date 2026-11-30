/* Static hosting adapter. Only public JSON is fetched; all requests run in a worker. */
(() => {
  'use strict';
  const base = new URL('.',document.currentScript.src);
  const version=new URL(document.currentScript.src).search;
  const worker = new Worker(new URL('pages-worker.js'+version,base));
  const pending = new Map();let sequence=0, failed=null;
  function fail(message) {failed=message;for(const p of pending.values())p.reject(Error(message));pending.clear();}
  worker.onmessage = ({data}) => {
    const p=pending.get(data.id);if(!p)return;pending.delete(data.id);
    data.error?p.reject(Error(data.error)):p.resolve(data.result);
  };
  worker.onerror = () => fail('웹 실행 자료를 불러오지 못했어요. 페이지를 새로고침해 주세요.');
  window.GapPagesClient = {
    isSettingsPage:()=>new URL(location.href).searchParams.get('view')==='settings',
    viewUrl:name=>base.pathname+(name==='places'?'?view=settings':''),
    request:(url,data)=>new Promise((resolve,reject)=>{
      if(failed){reject(Error(failed));return;}
      const id=++sequence;pending.set(id,{resolve,reject});worker.postMessage({id,url,data});
    }),
  };
})();
