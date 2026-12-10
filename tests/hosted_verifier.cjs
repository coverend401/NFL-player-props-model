const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {verify, HOST, findAppFrame} = require('../scripts/verify_hosted_research.cjs');

(async () => {
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'nfl-host-check-'));
  const output=path.join(dir,'report.json');
  const release={release_id:'synthetic',fixture_slate:{week:13},game_kickoffs:{'2026_13_KC_LA':'future'}};
  const missing=await verify({password:'',release,output,browserType:{launch(){throw new Error('must not launch')}}});
  assert.equal(missing.status,'UNVERIFIED');
  let filled=false;
  const page={goto:async()=>{},url:()=> 'https://share.streamlit.io/',locator:()=>({innerText:async()=> 'synthetic-secret' }),getByLabel(){filled=true;throw new Error('password must not be filled')}};
  const browserType={launch:async()=>({newContext:async()=>({newPage:async()=>({...page,setDefaultTimeout(){}}),close:async()=>{}}),close:async()=>{}})};
  const redirected=await verify({password:'synthetic-secret',release,output,browserType});
  assert.equal(redirected.code,'UNEXPECTED_AUTH_REDIRECT');assert.equal(redirected.attempts,1);assert.equal(filled,false);
  assert.equal(fs.readFileSync(output,'utf8').includes('synthetic-secret'),false);
  await assert.rejects(()=>verify({password:'secret',release,output,browserType,baseUrl:'https://example.com'}),/UNAPPROVED_HOST/);
  assert.equal(HOST,'https://nfl-props-research.streamlit.app');
  const noForm={url:()=>HOST,getByLabel:()=>({count:async()=>0})};
  const embedded={url:()=>HOST+'/~/+/app',getByLabel:()=>({count:async()=>1,isVisible:async()=>true})};
  const unapproved={url:()=> 'https://unapproved.example',getByLabel:()=>{throw new Error('must not inspect unapproved frame')}};
  const wrapped={url:()=>HOST,frames:()=>[noForm,unapproved,embedded]};
  assert.equal(await findAppFrame(wrapped,HOST,100),embedded);
  await assert.rejects(()=>findAppFrame({url:()=> 'https://unapproved.example'},HOST,100),/UNEXPECTED_AUTH_REDIRECT/);
  await assert.rejects(()=>findAppFrame({url:()=>HOST,frames:()=>[embedded,embedded]},HOST,100),/AMBIGUOUS_AUTH_FRAME/);

  let awake=false, wakeClicks=0;
  const sleepFrame={url:()=>HOST,
    getByLabel:()=>({count:async()=>awake?1:0,isVisible:async()=>awake}),
    getByRole:()=>({count:async()=>awake?0:1,isVisible:async()=>!awake,click:async()=>{awake=true;wakeClicks++}}),
    locator:()=>({innerText:async()=> 'This app has gone to sleep. Yes, get this app back up!'})};
  const sleepPage={url:()=>HOST,frames:()=>[unapproved,sleepFrame]};
  const wakeState={clicks:0};
  assert.equal(await findAppFrame(sleepPage,HOST,100,wakeState),sleepFrame);
  assert.equal(wakeClicks,1);assert.equal(wakeState.clicks,1);
  assert.equal(await findAppFrame(sleepPage,HOST,100,wakeState),sleepFrame);
  assert.equal(wakeClicks,1);
  console.log('Hosted verifier safety tests passed');
})().catch(()=>{console.error('Hosted verifier safety test failed');process.exitCode=1});
