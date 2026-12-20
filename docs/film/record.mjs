// Call via record.py. The two sources cannot share accounts or session state.
import { chromium } from '../../frontend/node_modules/playwright-core/index.mjs'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import assert from 'node:assert/strict'
const flags = process.argv.slice(2)
const cloud = flags.includes('--aws')
const video = !flags.includes('--stills')
const site = cloud ? 'https://d13hnuwq6v4r9u.cloudfront.net/' : flags[flags.indexOf('--local') + 1]
if (!cloud) assert.ok(flags.includes('--local') && /^http:\/\/127\.0\.0\.1:\d+\/$/.test(site))
const dest = join('infra','build','film',(cloud?'aws-':'local-')+Date.now())
mkdirSync(dest,{recursive:true})
const size = {width:1920,height:1080}
const browser = await chromium.launch({channel:'chrome',headless:true})
const page = await browser.newPage({viewport:size,deviceScaleFactor:1,locale:'en-IN',timezoneId:'Asia/Kolkata'})
page.setDefaultTimeout(23000)
const work=page.locator('.workArea')
const panel=page.getByRole('region',{name:'Operations agent'})
const btn=(name,root=page)=>root.getByRole('button',{name,exact:true})
const label=(name,root=work)=>root.getByText(name,{exact:true}).first()
const nav=async name=>btn(name,page.locator('aside')).click()
const beat=(ms=680)=>page.waitForTimeout(video?ms:90)
const cueSheet=[]
const listing=()=>writeFileSync(join(dest,'takes.json'),JSON.stringify(cueSheet,null,2))
const active=async()=>{
  await work.waitFor({state:'visible'})
  assert.equal(new URL(page.url()).origin,new URL(site).origin)
  assert.equal(await page.locator('input[type=password]:visible').count(),0)
  await page.evaluate(()=>document.fonts.ready)
}
async function still(name,focus){
  await active()
  if (focus) {
    await focus.waitFor()
    await focus.evaluate(el=>el.scrollIntoView({block:'center',behavior:'instant'}))
  }
  await beat(540)
  await page.screenshot({path:join(dest,name+'.png')})
  cueSheet.push(name+'.png')
  listing()
}
async function take(name,fn) {
  await active()
  console.log('Take',name)
  if(video) await page.screencast.start({path:join(dest,name+'.webm'),size,fps:24,quality:95})
  try{
    await beat()
    await fn()
    await beat(1300)
  } finally {
    if(video) await page.screencast.stop()
  }
  if(video) cueSheet.push(name+'.webm')
  listing()
}
async function role(value) {
  assert.ok(!cloud && new URL(page.url()).origin===new URL(site).origin)
  await btn('Account and role').click()
  await Promise.all([page.waitForEvent('load'),page.getByLabel('Local role').selectOption(value)])
  await active()
}
const delay=async()=>{
  await work.getByRole('slider').first().fill('7')
  await work.getByText(/4,336 units of unmet demand/).waitFor()
  await work.getByText(/4,336 → 32/).waitFor()
  await label('5,100').waitFor()
}
const ask=async q=>{
  const field=panel.getByLabel('Ask the operations agent')
  await field.fill(q)
  await beat(2600)
  await field.press('Enter')
}
const note='At Puri Referral Hospital 01, outreach is expected to raise amoxicillin demand by 40 percent from 19 to 22 December 2026 inclusive. Demand returns to normal after the 22nd.'
let failed=false
try {
  console.log('Saving private raw takes in',dest)
  await page.goto(site+'?view=Network&state=21&district=369&site=FAC-369-001&sku=AMX500')
  if (cloud) {
    await page.locator('input[name=username]').fill('continuum.planner')
    assert.equal(new URL(page.url()).origin,new URL(site).origin)
    await page.locator('input[name=password]').fill(readFileSync(0,'utf8'))
    await btn('Sign in').click()
  }
  const map=level=>page.getByRole('group',{name:new RegExp(level+' supply map')}).waitFor()
  await map('India')
  await btn('Plan relief transfers',panel).waitFor()
  await take('01-network',async()=>{
    await beat(3500)
    await still('01-india')
    await btn('Map layers').click()
    const layer=page.getByRole('switch',{name:'Disruptions'})
    await layer.click()
    await beat()
    await layer.click()
    await btn('Map layers').click()
    for (const level of ['Districts','Facilities','India']){
      await btn(level,work).click()
      await map(level)
      await beat(1200)
      if (level!=='India') await still('01-'+level)
    }
  })
  await take('02-cyclone',async()=>{
    await work.getByRole('button',{name:/Odisha coastal cyclone/}).click()
    await btn('View affected facility',work).waitFor()
    await still('02-alert')
    await btn('View affected facility',work).click()
    await label('Supply alternatives').waitFor()
    await delay()
    await still('02-delay')
    await still('02-sources',label('Supply alternatives'))
  })
  await nav('Explorer')
  await label('Object explorer').waitFor()
  await take('03-explorer',async()=>{
    await still('03-route',btn('Block lane').first())
    await btn('Block lane').first().click()
    await still('03-cut',label('Destination disconnected'))
    await page.getByRole('button',{name:/Reopen LN-/}).first().click()
    await btn('Block lane').first().waitFor()
    await beat()
  })
  await nav('Ontology')
  await label('Object types').waitFor()
  await take('04-ontology',async()=>{
    await still('04-graph')
    await btn('Position tracks Batch').click()
    await label('Batch properties').waitFor()
    await beat(1500)
    await btn('Batch identifies Product').click()
    await still('04-product',label('Product properties'))
    await btn('Previous object type').click()
    await label('Batch properties').waitFor()
    await still('04-definition',label('Define a linked object'))
  })
  await nav('Lineage')
  await take('05-lineage',async()=>{ await still('05-evidence',label('Source evidence')) })
  await nav('Planner')
  await btn('Plan relief transfers',panel).waitFor()
  if (!cloud || flags.includes('--ask')) {
    await take('06-agent',async()=>{
      if (cloud) await ask('What if the shipment is delayed by 7 days? Trace the supplier route, give me a transfer plan and check for decision updates.')
      else await btn('Plan relief transfers',panel).click()
      await btn('Review proposal',panel).last().waitFor({timeout:75000})
      await still('06-response')
      await panel.getByText(/Plan · .*steps/).last().click()
      await panel.getByText('Resolve linked objects').last().click()
      await still('06-path',panel.locator('.oa-path:visible').first())
      await btn('Review proposal',panel).last().click()
      await still('06-proposal',btn('Save draft',panel))
      await btn('Cancel',panel).click()
    })
    await btn('New thread',panel).click()
    if(cloud){
      await take('06-read-forecast',async()=>{
        await ask('Inspect the recent demand forecast for this facility and product. What does it show?')
        await panel.getByText(/Plan · .*steps/).last().waitFor({timeout:75000})
        await panel.getByText(/Plan · .*steps/).last().click()
        await still('06-inspect')
      })
      await btn('New thread',panel).click()
    }
  }
  if(cloud) await take('07-steering',async()=>{
    await btn('Forecast demand',panel).click()
    await panel.getByLabel('Forecast horizon').selectOption('7')
    await panel.getByLabel('Steering note').fill(note)
    await still('07-note',panel.getByLabel('Steering note'))
    await beat(2000)
  })
  await nav('Forecast lab')
  await label('Observed issues').waitFor()
  await still('08-history',label('Observed issues'))
  if(cloud){
    const saved = btn('9e25157d79cb',work)
    if(await saved.count()){
      await saved.click()
      await btn('Use steered',work).waitFor()
      assert.ok(await btn('Use steered',work).isDisabled())
      await take('08-chronos',async()=>{
        await still('08-forecast',work.getByText(/amazon\/chronos-3-base/i).first())
        await still('08-check',btn('Use steered',work))
      })
    } else {
      console.warn('Missing saved seven-day run. Omit numeric forecast claims until recovered.')
      failed=true
    }
  }
  await take('09-allocation',async()=>{
    await page.keyboard.press('Control+k')
    await page.getByLabel('Find a view or object').fill('District allocation')
    await beat()
    await page.keyboard.press('Enter')
    await label('Compare district').click()
    await label('Run a comparison to see the shared allocation.').waitFor({state:'hidden'})
    await still('09-district',label('Competing facilities'))
  })
  await nav('Cold chain')
  await label('Shipment genealogy').waitFor()
  await take('10-cold-chain',async()=>{
    await still('10-custody',label('Quality hold'))
    await still('10-splits',label('Shipment genealogy'))
    await still('10-notices',label('Notices'))
  })
  await nav('Workshop')
  if(!cloud) await role('steward')
  await label('Configure a workspace artifact').waitFor()
  await take('11-workshop',async()=>{
    await work.getByLabel('API name').fill('ReserveWatch')
    await work.getByRole('combobox',{name:'Artifact'}).selectOption('rule')
    await work.locator('textarea.code').fill(JSON.stringify({metric:'reserveGap',threshold:500},null,2))
    await still('11-rule',btn('Create branch',work))
    if(!cloud){
      await btn('Create branch',work).click()
      await still('11-branch',label('ReserveWatch'))
    }
  })
  if(!cloud){
    await role('reviewer')
    await take('11-publish',async()=>{
      await btn('Publish',work).first().click()
      await still('11-version',label('PUBLISHED'))
    })
    await role('planner')
  }
  await nav('Decisions')
  await label('Review queue').waitFor()
  if(!cloud){
    await page.goto(site+'?view=Inventory')
    await delay()
    await take('12-draft',async()=>{
      await btn('Save draft',work).click()
      await still('12-queue',label('Review queue'))
    })
    for(const [roleName,action,reason,next] of [
      ['planner','submit','Puri needs relief before resupply.','IN_REVIEW'],
      ['reviewer','approve','Donor reserve and route checked.','RESERVED'],
      ['dispatcher','dispatch','Sealed consignment handed to carrier.','IN_TRANSIT'],
      ['receiver','receive','Count and condition verified on receipt.','RECEIVED']
    ]){
      if(roleName!=='planner') await role(roleName)
      await take('12-'+action,async()=>{
        await work.getByLabel('Decision reason').fill(reason)
        await beat()
        await btn(action,work).click()
        await still('12-'+next,label(next))
      })
    }
    await still('12-history',label('Execution history'))
  }
  await nav('Governance')
  await label('Audit trail').waitFor()
  await take('13-governance',async()=>{
    await still('13-permissions')
    if(!cloud) await still('13-audit',label('Audit trail'))
  })
  console.log('Completed',cueSheet.length,'files at',dest)
} catch (e) {
  // Avoid echoing any filled field values on an authentication failure.
  console.error('Capture stopped at',cueSheet.at(-1)||'sign in',e.name, cueSheet.length?e.message.slice(0,440):'Check access and that Chrome can load the app.')
  failed=true
} finally {
  if (cloud && await btn('Account and role').isVisible()){
    await btn('Account and role').click().catch(()=>{})
    await btn('Sign out').click({timeout:3000}).catch(()=>{})
  }
  await browser.close()
}
if(failed) process.exitCode=1
