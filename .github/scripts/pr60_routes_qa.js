const fs=require("fs"),assert=require("assert").strict;
const baseline=fs.readFileSync("baseline/analytics.js","utf8");
const candidate=fs.readFileSync("candidate/analytics.js","utf8");
const sitemap=fs.readFileSync("baseline/sitemap.xml","utf8");
const paths=[...sitemap.matchAll(/<loc>https:\/\/ibizaprivatedrivers\.com([^<]*)<\/loc>/g)].map(m=>m[1]);
assert.equal(paths.length,99);
const expected={"/travel-advisors-concierge-ibiza/":"b2b_partner","/international-private-clients-ibiza/":"international_client","/blog/private-driver-ibiza-usa-uk-travel-guide-2026/":"international_guide","/fr/guides/chauffeur-prive-ibiza-france-suisse-monaco-2026/":"international_guide","/de/guides/privatchauffeur-ibiza-deutschland-schweiz-2026/":"international_guide","/ar/guides/chauffeur-ibiza-uae-saudi-qatar-kuwait-2026/":"international_guide","/fr/transfert-jet-prive-ibiza/":"private_aviation","/de/privatjet-transfer-ibiza/":"private_aviation","/ar/private-jet-transfer-ibiza/":"private_aviation"};
let consent="granted",events=[];
const win={location:{pathname:"/",origin:"https://ibizaprivatedrivers.com",href:"https://ibizaprivatedrivers.com/?SYNTHETIC_PRIVATE_TEXT",search:"?SYNTHETIC_PRIVATE_TEXT",hash:"#SYNTHETIC_PRIVATE_TEXT"},gtag:(...x)=>events.push(x)};
const doc={documentElement:{lang:"en"},title:"Static page title"};
const slice=(s,a,b)=>s.slice(s.indexOf(a),s.indexOf(b,s.indexOf(a)));
const core=slice(candidate,"  function serviceIntentForPath()","  function addWhatsAppFloat()");
const tech=slice(candidate,"  // Keep the WhatsApp template routing","  document.addEventListener('click', function (event) {\n    var reset");
const old=slice(baseline,"  function serviceIntentForPath()","  function addWhatsAppFloat()");
const oldAPI=new Function("window","document",old+"\nreturn {intent:serviceIntentForPath,url:whatsappUrlForPath};")(win,doc);
const api=new Function("window","document","getConsentChoice",core+"\n"+tech+"\nreturn {intent:analyticsServiceIntentForPath,url:whatsappUrlForPath,track:trackLeadClick};")(win,doc,()=>consent);
const links=[["https://wa.me/34613756211?text=SYNTHETIC_PRIVATE_TEXT","whatsapp_click"],["mailto:info@example.invalid?body=SYNTHETIC_PRIVATE_TEXT","email_click"],["tel:+0000000000","phone_click"],["https://example.invalid/",""]];
let count=0,changed=0;
for(const path of paths){
  win.location.pathname=path;
  doc.documentElement.lang=/^\/(fr|de|ar)\//.exec(path)?.[1]||(path==="/conductor-privado-ibiza/"?"es":"en");
  assert.equal(api.intent(),expected[path]||oldAPI.intent());
  if(api.intent()!==oldAPI.intent())changed++;
  assert.equal(api.url(),oldAPI.url(),"WhatsApp routing changed");
  for(const state of ["granted","denied",null]){
    consent=state;
    for(const [href,event] of links){
      events=[];api.track({href,getAttribute:()=>href});
      assert.equal(events.length,state==="granted"&&event?1:0);
      if(events.length){
        assert.equal(events[0][1],event);
        const p=events[0][2];
        assert.equal(p.service_intent,expected[path]||oldAPI.intent());
        assert.equal(p.page_language,doc.documentElement.lang);
        assert.equal(p.page_location,win.location.origin+path);
        assert.equal(p.page_path,path);
        assert.ok(!("link_url" in p)&&!JSON.stringify(p).includes("SYNTHETIC_PRIVATE_TEXT"));
      }
      count++;
    }
  }
}
assert.equal(changed,9);
console.log("PASS 99 routes; exactly 9 classification changes; 99 unchanged WhatsApp destinations; "+count+" simulated consent/channel cases");
