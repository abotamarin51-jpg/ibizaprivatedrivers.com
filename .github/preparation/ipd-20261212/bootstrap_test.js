const fs=require('fs'),vm=require('vm'),assert=require('assert').strict;
const code=fs.readFileSync(process.argv[2]||__dirname+'/bootstrap.js','utf8');
let tests=0;
function make(saved='denied',ready='complete',canon='https://ibizaprivatedrivers.com/multi-day-chauffeur-ibiza/?secret=SYNTHETIC#private',ref='https://example.org/client/SYNTHETIC?email=PRIVATE'){
 const scripts=[],handlers={};
 const document={readyState:ready,title:'Static commercial title',referrer:ref,querySelector:()=>canon?{href:canon}:null,addEventListener:(name,fn)=>handlers[name]=fn,createElement:()=>({}),head:{appendChild:s=>scripts.push(s)}};
 const window={location:{origin:'https://ibizaprivatedrivers.com',href:'https://ibizaprivatedrivers.com/?SYNTHETIC',pathname:'/'},localStorage:{getItem:()=>saved}};
 const env={window,document,URL,Date};vm.runInNewContext(code,env);
 return {window,document,scripts,handlers,events:()=>window.dataLayer.map(x=>Array.from(x)),repeat:()=>vm.runInNewContext(code,env)};
}
for(const choice of [null,'denied','unexpected']){
 const t=make(choice); assert.equal(t.scripts.length,0); assert.equal(t.events().filter(x=>x[0]==='event').length,0);tests++;
 t.window.ipdAnalytics.setConsent('granted'); t.window.ipdAnalytics.setConsent('granted');t.repeat();
 assert.equal(t.scripts.length,1);assert.equal(t.events().filter(x=>x[0]==='config').length,1);assert.equal(t.events().filter(x=>x[1]==='page_view').length,1);tests++;
 const cfg=t.events().find(x=>x[0]==='config')[2];assert.equal(cfg.send_page_view,false);assert.equal(cfg.page_location,'https://ibizaprivatedrivers.com/multi-day-chauffeur-ibiza/');assert.equal(cfg.page_referrer,'https://example.org/');assert.ok(!JSON.stringify(t.events()).includes('SYNTHETIC'));tests++;
 t.window.ipdAnalytics.setConsent('denied');t.window.ipdAnalytics.setConsent('granted');assert.equal(t.events().filter(x=>x[1]==='page_view').length,1);tests++;
}
const deferred=make('granted','loading');assert.equal(deferred.scripts.length,0);deferred.window.ipdAnalytics.setConsent('granted');deferred.document.readyState='complete';deferred.handlers.DOMContentLoaded();assert.equal(deferred.scripts.length,1);assert.equal(deferred.events().filter(x=>x[1]==='page_view').length,1);tests++;
const withdrawn=make('granted','loading');withdrawn.window.ipdAnalytics.setConsent('denied');withdrawn.document.readyState='complete';withdrawn.handlers.DOMContentLoaded();assert.equal(withdrawn.scripts.length,0);tests++;
for(const canon of [null,'https://other.invalid/private','javascript:alert(1)']){const t=make('granted','complete',canon,'not-a-url');const x=t.events().find(e=>e[0]==='config')[2];assert.equal(x.page_location,'https://ibizaprivatedrivers.com/');assert.equal(x.page_referrer,'');tests++;}
console.log('PASS '+tests+' bootstrap assertions: opt-in, single pageview, clean URL/referrer, duplicate initialisation and withdrawal before DOM-ready. External library not loaded.');
