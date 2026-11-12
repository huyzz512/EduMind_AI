/** Opt-in browser checks against the temporary synthetic UI preview on localhost.
 * Uses an isolated headless Edge debugging port, never a user's browser profile.
 */
import assert from 'node:assert/strict';
import {mkdir,writeFile,readFile,unlink} from 'node:fs/promises';
const previewDirectory=new URL('../frontend/app/ui-review-preview/',import.meta.url);
const previewFile=new URL('page.tsx',previewDirectory);
const fixture=await readFile(new URL('../frontend/tests/fixtures/select-preview.tsx',import.meta.url));
if(process.argv.includes('--prepare')){
  await mkdir(previewDirectory,{recursive:true});await writeFile(previewFile,fixture,{flag:'wx'});
  console.log('Synthetic route prepared. Start a separate Next dev server, then run this check.');process.exit(0);
}
const base=process.env.EDUMIND_UI_TEST_URL??'http://127.0.0.1:3101';
if(!/^http:\/\/127\.0\.0\.1:\d+$/.test(base))throw new Error('Local synthetic preview URL required');
const pages=await(await fetch('http://127.0.0.1:9227/json/list')).json();
const page=pages.find(p=>p.type==='page');
if(!page)throw new Error('Start an isolated headless test browser on port 9227 first');
const socket=new WebSocket(page.webSocketDebuggerUrl),pending=new Map();let serial=0;
const exceptions=[];
socket.addEventListener('message',event=>{
  const result=JSON.parse(event.data);
  if(result.method==='Runtime.exceptionThrown')exceptions.push(result.params.exceptionDetails.exception?.description??result.params.exceptionDetails.text);
  if(!result.id)return;
  const item=pending.get(result.id);if(!item)return;
  pending.delete(result.id);clearTimeout(item.timer);
  result.error?item.reject(new Error(JSON.stringify(result.error))):item.resolve(result.result);
});
await new Promise((resolve,reject)=>{socket.addEventListener('open',resolve,{once:true});socket.addEventListener('error',reject,{once:true});});
function call(method,params={}){return new Promise((resolve,reject)=>{const id=++serial;
  const timer=setTimeout(()=>{pending.delete(id);reject(new Error(`CDP timeout: ${method}`));},30000);
  pending.set(id,{resolve,reject,timer});socket.send(JSON.stringify({id,method,params}));});}
async function evaluate(expression){const result=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});
  if(result.exceptionDetails)throw new Error(result.exceptionDetails.exception?.description??result.exceptionDetails.text);
  return result.result.value;}
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function until(expression){for(let i=0;i<150;i++){if(await evaluate(expression))return;await delay(200);}throw new Error(`Not ready: ${expression}`);}
async function point(selector){return evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});if(!e)throw new Error('Element missing');e.scrollIntoView({block:'center',behavior:'instant'});const r=e.getBoundingClientRect();return{x:r.x+r.width/2,y:r.y+r.height/2};})()`);}
async function click(selector){const p=await point(selector);await call('Input.dispatchMouseEvent',{type:'mouseMoved',...p});
  await call('Input.dispatchMouseEvent',{type:'mousePressed',...p,button:'left',clickCount:1});
  await call('Input.dispatchMouseEvent',{type:'mouseReleased',...p,button:'left',clickCount:1});await delay(80);}
async function key(key,modifiers=0){await call('Input.dispatchKeyEvent',{type:'keyDown',key,modifiers});await call('Input.dispatchKeyEvent',{type:'keyUp',key,modifiers});await delay(60);}
async function touch(selector){const p=await point(selector);await call('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{...p,id:0,radiusX:1,radiusY:1,force:1}]});await call('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});await delay(120);}
const results=[];async function check(name,fn){await fn();results.push(name);console.log(`PASS ${name}`);}
const artifacts='tmp/frontend-ui-review';await mkdir(artifacts,{recursive:true});
let ownsPreview=false;
async function screenshot(name){const result=await call('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});await writeFile(`${artifacts}/${name}.png`,Buffer.from(result.data,'base64'));}
async function bounds(){return evaluate(`(()=>{const p=document.querySelector('.edm-select-popover'),r=p?.getBoundingClientRect();return r&&{left:r.left,right:r.right,top:r.top,bottom:r.bottom,radius:getComputedStyle(p).borderRadius,width:innerWidth,height:innerHeight,portal:p.parentElement===document.body};})()`);}
try{
  if(!(await readFile(previewFile)).equals(fixture))throw new Error('Run --prepare before starting the test dev server; do not replace an existing route');
  ownsPreview=true;
  await call('Page.enable');await call('Runtime.enable');await call('Page.bringToFront');
  await call('Emulation.setDeviceMetricsOverride',{width:1280,height:900,deviceScaleFactor:1,mobile:false});
  const response=await fetch(`${base}/ui-review-preview`,{signal:AbortSignal.timeout(60000)});
  if(!response.ok)throw new Error('Synthetic route is not ready; prepare it before starting Next dev');
  await call('Page.navigate',{url:`${base}/ui-review-preview`});await until(`document.querySelector('[data-ui-ready="true"]')!==null`);
  await check('rounded listbox and options render in an unclipped portal',async()=>{
    await click('#preview-select');await until(`document.querySelector('[role="listbox"]')!==null`);
    const box=await bounds();assert.equal(box.radius,'16px');assert.equal(box.portal,true);
    await until(`document.activeElement.getAttribute('role')==='listbox'`);
    assert.equal(await evaluate(`getComputedStyle(document.querySelector('[role="option"]')).borderRadius`),'12px');
    assert.equal(await evaluate(`document.querySelector('#preview-select').getAttribute('aria-expanded')`),'true');
    await screenshot('desktop-light-menu');
  });
  await check('keyboard skips disabled options and commits only on Enter',async()=>{
    await key('End');await key('ArrowUp');await key('ArrowUp');await key('Enter');
    assert.equal(await evaluate(`document.querySelector('#preview-value').textContent`),'mindmap');
    assert.equal(await evaluate(`document.querySelector('[role="listbox"]')`),null);
  });
  await check('Escape cancels navigation and restores trigger focus',async()=>{
    await click('#preview-select');await key('ArrowDown');await key('Escape');
    assert.equal(await evaluate(`document.activeElement.id`),'preview-select');
    assert.equal(await evaluate(`document.querySelector('#preview-value').textContent`),'mindmap');
  });
  await check('Vietnamese typeahead and native Tab order work across the portal',async()=>{
    await evaluate(`document.querySelector('#preview-select').focus()`);await key('d');await key('Enter');
    assert.equal(await evaluate(`document.querySelector('#preview-value').textContent`),'qa');
    await click('#preview-select');await key('Tab');assert.equal(await evaluate(`document.activeElement.id`),'preview-topic');
    await click('#preview-select');await key('Tab',8);assert.equal(await evaluate(`document.activeElement.id`),'theme-preview');
  });
  await check('outside click dismisses and dark theme shares semantic colors',async()=>{
    await click('#preview-select');await click('#theme-preview');
    assert.equal(await evaluate(`document.querySelector('[role="listbox"]')`),null);
    await click('#preview-select');
    assert.equal(await evaluate(`document.documentElement.classList.contains('dark')`),true);
    assert.equal(await evaluate(`getComputedStyle(document.querySelector('.edm-select-popover')).backgroundColor`),'rgb(15, 23, 42)');
    await screenshot('desktop-dark-menu');await key('Escape');
  });
  await check('disabled and empty selects remain disabled',async()=>{
    assert.equal(await evaluate(`document.querySelector('#preview-disabled').disabled && document.querySelector('#preview-empty').disabled`),true);
  });
  await check('menu is visible outside overflow-hidden cards',async()=>{
    await click('#preview-clipped');const box=await bounds();assert.equal(box.portal,true);
    const cardBottom=await evaluate(`document.querySelector('#preview-clipped').closest('section').getBoundingClientRect().bottom`);
    assert.ok(box.bottom>cardBottom);await screenshot('clipped-card-menu');await key('Escape');
  });
  await check('shared header-layer dismissal handles Escape and outside click',async()=>{
    await click('#preview-layer');await key('Escape');assert.equal(await evaluate(`document.querySelector('#preview-layer-panel')`),null);
    assert.equal(await evaluate(`document.activeElement.id`),'preview-layer');
    await click('#preview-layer');await click('#preview-select');assert.equal(await evaluate(`document.querySelector('#preview-layer-panel')`),null);await key('Escape');
  });
  await call('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
  await call('Emulation.setTouchEmulationEnabled',{enabled:true});await delay(200);
  await check('mobile touch selection and long labels wrap without horizontal overflow',async()=>{
    await touch('#preview-select');await until(`document.querySelector('[role="listbox"]')!==null`);
    const box=await bounds();assert.ok(box.left>=0&&box.right<=390);
    await touch('[role="option"]:last-child');
    assert.equal(await evaluate(`document.querySelector('#preview-value').textContent`),'long');
    assert.ok(await evaluate(`document.documentElement.scrollWidth<=innerWidth`));
    assert.ok(await evaluate(`Array.from(document.querySelectorAll('.edm-select-trigger')).every(e=>{const r=e.getBoundingClientRect();return r.width<=innerWidth && r.left>=0 && r.right<=innerWidth;})`));
    await touch('#preview-select');await until(`document.querySelector('[role="listbox"]')!==null`);
    await until(`(()=>{const list=document.querySelector('[role="listbox"]'),active=document.getElementById(list.getAttribute('aria-activedescendant'));const r=active.getBoundingClientRect(),box=list.getBoundingClientRect();return r.top>=box.top&&r.bottom<=box.bottom;})()`);
    await screenshot('mobile-dark-menu');await key('Escape');
  });
  await check('dropdown near mobile viewport bottom flips upward',async()=>{
    await evaluate(`window.scrollTo({top:document.body.scrollHeight,behavior:'instant'})`);await delay(100);
    // Do not center this trigger: this check specifically exercises the viewport edge.
    const p=await evaluate(`(()=>{const r=document.querySelector('#preview-bottom-select').getBoundingClientRect();return{x:r.x+r.width/2,y:r.y+r.height/2};})()`);
    await call('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{...p,id:0}]});await call('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
    await until(`document.querySelector('[role="listbox"]')!==null`);
    assert.equal(await evaluate(`document.querySelector('.edm-select-popover').dataset.placement`),'top');
    const box=await bounds();assert.ok(box.top>=0&&box.bottom<=844);await screenshot('mobile-flipped-menu');await key('Escape');
  });
  await check('mobile header menu has an accessible Escape dismissal',async()=>{
    await click('button[aria-label="Mở menu"]');await until(`document.querySelector('#mobile-navigation')!==null`);
    await key('Escape');assert.equal(await evaluate(`document.querySelector('#mobile-navigation')`),null);
  });
  await call('Emulation.setDeviceMetricsOverride',{width:320,height:640,deviceScaleFactor:1,mobile:true});
  await delay(150);
  await check('320px phone keeps trigger and popup inside the screen',async()=>{
    await touch('#preview-select');await until(`document.querySelector('[role="listbox"]')!==null`);
    const box=await bounds();assert.ok(box.left>=0&&box.right<=320&&box.top>=0&&box.bottom<=640);
    assert.ok(await evaluate(`document.querySelector('#preview-select').getBoundingClientRect().right<=innerWidth`));
    await screenshot('mobile-320-menu');await key('Escape');
  });
  assert.deepEqual(exceptions,[]);
  await writeFile(`${artifacts}/results.json`,JSON.stringify({passed:results.length,checks:results,uncaughtBrowserErrors:exceptions},null,2));
  console.log(`All ${results.length} browser checks passed. Screenshots: ${artifacts}`);
}catch(error){await screenshot('failure').catch(()=>{});throw error;}
finally{socket.close();if(ownsPreview)await unlink(previewFile);}
