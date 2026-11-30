// Run the exact browser worker engine in Node for Python/JavaScript parity checks.
const fs=require('fs'),path=require('path');
const {create}=require('../web/pages-engine.js');
const folder=process.argv[2],load=name=>JSON.parse(fs.readFileSync(path.join(folder,'data',name+'.json'),'utf8'));
const engine=create({catalog:load('catalog'),campus:load('campus'),routing:load('routing'),policy:load('policy')});
const requests=JSON.parse(fs.readFileSync(0,'utf8'));
process.stdout.write(JSON.stringify(requests.map(({url,data})=>{try{return engine.request(url,data);}catch(error){return {error:error.message};}})));
