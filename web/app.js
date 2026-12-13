const $ = id => document.getElementById(id)
const modal = document.querySelector('dialog')
const el = (tag, text, cls) => {
  const node = document.createElement(tag)
  if (text != null) node.textContent = text
  if (cls) node.className = cls
  return node
}
const sources={synthetic:'Synthetic data',cached:'Historical Adzuna',live:'Live Adzuna'}
let snapshots=[], activeSource='synthetic'
let report, local, cloud, decisionPort, token, action, generation = 0

// Contour lines and a plotted route, drawn entirely in the browser.
let contours = ''
for (let i = 0; i < 42; i++) {
  const r = 15 + i * 10
  let path = ''
  for (let a = 0; a <= 6.3; a += .035) {
    const d = r * (1 + .13*Math.sin(3*a+r/80) + .075*Math.cos(5*a))
    path += (a ? 'L' : 'M') + (338+d*Math.cos(a)).toFixed(1)+' '+(96+d*.71*Math.sin(a)).toFixed(1)
  }
  contours += '<path d="'+path+'Z"/>'
}
$('terrain').innerHTML = '<g fill="none" stroke="#82cea8" stroke-opacity=".37">'+contours+
  '</g><path d="M30 211 Q190 56 214 134 T338 96" fill="none" stroke="#c6f391" stroke-width="2" stroke-dasharray="5 6"/>'+
  '<g fill="#d2ff9f"><circle cx="210" cy="123" r="5"/><circle cx="338" cy="96" r="33" opacity=".18"/><circle cx="338" cy="96" r="16" opacity=".42"/><circle cx="338" cy="96" r="8"/></g>'

const pct = (n,total) => total ? Math.round(n*100/total)+'%' : '—'
const skill = s => /^(sql|hris|rest apis|power bi)$/i.test(s) ? s.replace(/sql|hris|rest|bi/gi,t=>t.toUpperCase()).replace(/^./,c=>c.toUpperCase()) : s[0].toUpperCase()+s.slice(1)
function render(r) {
  report = r
  if(r.snapshots) snapshots=r.snapshots
  const source=r.source||'synthetic'
  $('source').textContent=sources[source]+' · '+(r.calls||0)+(r.calls===1?' API call':' API calls')
  $('foot').textContent=source==='synthetic'?'Fictional postings for demonstration only. No Adzuna requests.':
    source==='cached'?r.brief.notes.find(n=>n.startsWith('Historical Adzuna'))+' · Dates reflect collection time.':
    'Source · Adzuna · One search request for the past 14 days. See Run notes for coverage.'
  $('title').textContent = r.plan.titles[0]
  $('place').textContent = r.plan.location + (r.plan.country==='xx' ? '' : ' · '+r.plan.country.toUpperCase())
  const n = r.jobs.length, paid = r.jobs.filter(j=>j.annual).length
  $('stats').replaceChildren()
  for (const [name,value,note] of [
    ['Relevant postings',n,'of '+r.screened+' screened'],
    ['Employers',r.employers.length,'Named companies'],
    ['Pay coverage',pct(paid,n),paid+' usable ranges'],
    ['Hiring outlook',r.brief.outlook,n ? 'Employer demand' : 'No evidence']
  ]) {
    const box = el('div',null,'stat')
    box.append(el('span',name),el('strong',value),el('span',note))
    $('stats').append(box)
  }
  tab('overview')
}
function card(title,desc) {
  const box = el('article',null,'single')
  box.append(el('h2',title))
  if (desc) box.append(el('p',desc))
  return box
}
function bars(title, items, employers=false) {
  const box = card(title, employers ? 'Top employers by number of matching ads' : 'Share of matching ads mentioning each skill')
  if(employers) box.className='company'
  if(!items.length) box.append(el('p','Insufficient evidence.'))
  for(const [name,n] of items.slice(0,5)){
    const row = el('div',null,'bar'), track = el('div',null,'track'), fill = el('div')
    const share = pct(n,report.jobs.length)
    fill.style.width = employers ? pct(n,items[0][1]) : share
    track.append(fill)
    row.append(el('span',employers?name:skill(name)),track,el('em',employers?n+(n===1?' ad':' ads'):share))
    row.title = n+' of '+report.jobs.length+' postings'
    box.append(row)
  }
  return box
}
function tab(name) {
  document.querySelectorAll('nav button').forEach(b=>{
    b.classList.toggle('active',b.dataset.tab===name)
    b.setAttribute('aria-pressed',b.dataset.tab===name)
  })
  const root = $('content'), b = report.brief, rec = b.recommendations
  root.replaceChildren()
  if (name==='overview'){
    const grid=el('div',null,'grid'), advice=card('Hiring recommendations')
    for(const [label,value] of [['Suggested title',rec.Title],['Annual salary band',rec.Salary],['Priority skills',rec.Skills]]){
      const line=el('div',null,'rec')
      line.append(el('small',label))
      if(Array.isArray(value) && value.length) value.forEach(v=>line.append(el('span',skill(v),'tag')))
      else line.append(el('b',Array.isArray(value)?'Insufficient evidence':value))
      advice.append(line)
    }
    const readout = card('Market outlook', b.summary.replace(/^SYNTHETIC DEMO\. /,''))
    readout.append(el('b',b.outlook),el('p',b.reason),el('p','Postings indicate employer demand. Candidate availability is unknown.'))
    grid.append(bars('Most requested skills',report.skills),advice,bars('Hiring employers',report.employers,true),readout)
    root.append(grid)
  } else if(name==='evidence'){
    const evidence=card('Findings','Confidence reflects the number of supporting ads. Expand a finding to see its posting IDs.')
    for(const i of b.insights){
      const d=el('details'), s=el('summary',i.finding+' · '+i.confidence+' confidence · n='+i.postings)
      d.append(s,el('p',i.ids.join(', ')))
      evidence.append(d)
    }
    const source=card('Matching postings','Pay is the annualized midpoint in '+(report.currency||'local currency')+'. A dash means the range was missing or excluded.')
    const wrap=el('div',null,'table'), table=el('table')
    for(const row of [['ID','Title','Employer','Skills','Annual pay'],...report.jobs.map(j=>[j.id,j.title,j.company,j.skills.map(skill).join(', '),j.annual?Math.round(j.annual).toLocaleString('en-US'):'—'])]){
      const tr=table.insertRow()
      row.forEach((cell,index)=>{
        const td=el(tr.rowIndex===0?'th':'td',cell)
        const url=b.sources?.[cell]
        if(tr.rowIndex && index===0 && /^https:\/\/([a-z0-9-]+\.)*adzuna\.[a-z.]+\//i.test(url)){
          const a=el('a',cell+' ↗')
          Object.assign(a,{href:url,target:'_blank',rel:'noopener noreferrer'})
          td.replaceChildren(a)
        }
        tr.append(td)
      })
    }
    wrap.append(table)
    source.append(wrap)
    root.append(evidence,source)
  } else {
    const notes=card('Run notes',report.attempts+' search pass'+(report.attempts===1?'':'es')+' · '+report.screened+' unique candidates · '+report.calls+(report.calls===1?' Adzuna call':' Adzuna calls'))
    const list=el('ol')
    b.notes.forEach(note=>list.append(el('li',note)))
    notes.append(list)
    root.append(notes)
  }
}
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>tab(b.dataset.tab))
document.addEventListener('click',e=>{if(!$('export').contains(e.target)) $('export').open=false})
for(const ext of ['md','json']) $(ext).onclick=()=>{
  const a=el('a')
  a.href=URL.createObjectURL(new Blob([ext==='md'?report.markdown:JSON.stringify(report.brief,null,2)]))
  a.download='talent-market-brief.'+ext
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),1000)
  $('export').open=false
}
function field(label,name,value='',max=100) {
  const l=el('label',label), input=el('input')
  Object.assign(input,{name,value,required:true,maxLength:max})
  input.pattern='.*\\S.*'
  l.append(input)
  $('fields').append(l)
  return input
}
function select(parent, label, name, options) {
  const l=el('label',label), menu=el('select')
  menu.name=name
  for(const [key,text] of Object.entries(options)){
    const option=el('option',text)
    option.value=key
    menu.append(option)
  }
  l.append(menu)
  parent.append(l)
  return menu
}
function screening(fields,source,saved,request) {
  const mode=select(fields,'Screening','mode',{
    offline:'Offline · simulated screening',llm:'Supervisor only',
    shadow:'Shadow · compare decisions',hybrid:'Hybrid · delegate screening'})
  mode.value=local?'llm':'offline'
  const models=el('fieldset'), specialist=el('fieldset'), info=el('p')
  const providers={'llama.cpp':'llama.cpp · local'}
  if(cloud) Object.assign(providers,{openai:'OpenAI',gemini:'Google Gemini',groq:'Groq'})
  const provider=select(models,'Supervisor','provider',providers)
  select(specialist,'Decision strategy','strategy',{hierarchical:'Hierarchical checks',single:'Single relevance check'})
  const port=field('System One port','port',decisionPort,5)
  Object.assign(port,{type:'number',min:'1',max:'65535'})
  const alias=field('Decision model alias (optional)','alias')
  alias.required=false
  alias.placeholder='Use server or .env default'
  specialist.append(port.parentNode,alias.parentNode)
  const gaps=el('div',null,'row')
  for(const name of ['accept','reject']){
    const input=field(name==='accept'?'Accept margin':'Reject margin',name,'0.15')
    Object.assign(input,{type:'number',min:'0',max:'1',step:'any'})
    gaps.append(input.parentNode)
  }
  specialist.append(gaps,el('p','Margins set the minimum gap between the top two choices. Smaller gaps go to the supervisor in hybrid mode.'))
  fields.append(models,info,specialist)
  function update(){
    const cached=source.value==='cached'
    const reference=cached && snapshots.find(s=>s.id===saved.value)?.reference
    saved.parentNode.hidden=saved.disabled=!cached
    request.hidden=request.disabled=cached
    const offline=mode.options[0]
    offline.disabled=source.value==='live'||(cached&&!reference)
    offline.textContent=reference?'Offline · replay reference labels':'Offline · simulated screening'
    if(offline.disabled && mode.value==='offline') mode.value='llm'
    models.hidden=models.disabled=mode.value==='offline'
    specialist.hidden=specialist.disabled=!['shadow','hybrid'].includes(mode.value)
    info.textContent=models.hidden?(cached?'Uses saved labels and HR keyword counts. No inference or Adzuna calls.':'Try Engineer in Texas to see clarification.'):
      provider.value==='llama.cpp'?'Uses your local llama.cpp configuration.':
      'Your request, answers and posting excerpts will be sent to the selected cloud provider. Charges may apply.'
  }
  source.onchange=saved.onchange=()=>{
    if(!local) mode.value='offline'
    update()
  }
  mode.onchange=provider.onchange=update
  update()
}
function show(r) {
  token=r.token
  if(r.stage==='report'){modal.close();$('mode').textContent=r.label;render(r);window.scrollTo(0,0);return}
  const fields=$('fields')
  fields.oninput=null
  fields.replaceChildren()
  activeSource=r.source||'synthetic'
  $('status').textContent=''
  $('submit').disabled=false
  $('step').textContent=r.stage==='start'?'Search settings':(r.label||'Search')+' · '+sources[activeSource]
  if(r.stage==='start'){
    action='start'
    $('heading').textContent='New market search'
    $('submit').textContent='Continue'
    const source=select(fields,'Data source','source',{
      synthetic:'Synthetic · 0 API calls',cached:'Cached Adzuna · 0 API calls',live:'Live Adzuna · 1 API call'})
    source.options[1].disabled=!snapshots.length
    const saved=select(fields,'Saved search','snapshot',Object.fromEntries(snapshots.map(s=>[s.id,s.name])))
    const request=el('fieldset')
    const role=field('Hiring role','role'), city=field('Location','location')
    request.append(role.parentNode,city.parentNode)
    fields.append(request)
    request.append(el('p','Try a sample request'))
    for(const [a,b] of [['Engineer','Texas'],['HR Manager','Bangalore'],['Data Analyst','Bangalore']]){
      const btn=el('button',a+' · '+b)
      btn.type='button'
      btn.onclick=()=>{role.value=a;city.value=b}
      request.append(btn)
    }
    screening(fields,source,saved,request)
  } else if(r.stage==='clarify'){
    action='answer'
    $('heading').textContent='Clarify your request'
    r.prompt.forEach((q,i)=>field(q,'answer'+i,'',240))
    $('submit').textContent='Continue'
  } else if(r.stage==='review'){
    action='approve'
    $('heading').textContent='Review search plan'
    const p=r.prompt.plan
    const replay=activeSource==='cached'
    fields.append(el('p',replay?'The saved query is fixed. Replay processes only the original postings.':'Check the titles and location. Any changes will return here for approval.'))
    field('Job titles (up to three, comma-separated)','titles',p.titles.join(', '),304)
    field('Location','location',p.location)
    field('Country code','country',p.country,2).pattern='[A-Za-z]{2}'
    p.assumptions.forEach(a=>fields.append(el('p',a)))
    $('submit').textContent='Approve & run'
    if(replay){
      fields.querySelectorAll('input').forEach(x=>x.readOnly=true)
      $('submit').textContent='Replay snapshot'
    }
    if(activeSource==='live'){
      const label=el('label',null,'confirm'), consent=el('input')
      Object.assign(consent,{type:'checkbox',name:'confirmLive',required:true})
      label.append(consent,el('span','I approve one Adzuna request for the first title over 14 days and saving a private local snapshot.'))
      fields.append(label)
      $('submit').textContent='Use 1 call'
    }
    if(r.prompt.warning){$('status').textContent=r.prompt.warning;$('submit').disabled=true}
    fields.oninput=e=>{
      if(e.target.type==='checkbox')return
      const consent=fields.querySelector('input[type=checkbox]')
      if(consent)consent.disabled=consent.parentNode.hidden=true
      if(action==='approve'){action='edit';$('submit').textContent='Review edits';$('submit').disabled=false}
    }
  } else {
    action='restart'
    $('heading').textContent='Search paused'
    $('status').textContent=r.message
    $('submit').textContent='Start again'
  }
  if(!modal.open) modal.showModal()
  fields.querySelector('input:not(:disabled):not([readonly])')?.focus()
  modal.scrollTop=0
}
async function post(data){
  const res=await fetch('/step',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
  return res.json()
}
$('flow').onsubmit=async e=>{
  e.preventDefault()
  if(action==='restart')return show({stage:'start'})
  const id=++generation
  const data=Object.fromEntries(new FormData(e.target))
  if(action==='answer') data.answers=Object.values(data)
  if(action==='approve' && activeSource==='live') data.confirmLive=data.confirmLive==='on'
  $('submit').disabled=true
  $('fields').querySelectorAll('button,input,select').forEach(x=>x.disabled=true)
  $('status').textContent=action==='approve'?'Screening postings and building your brief…':'Preparing the next step…'
  const result=await post({...data,action,token}).catch(()=>({stage:'error',message:'Could not reach the demo server.'}))
  if(id===generation)show(result)
  else if(result.token)post({action:'cancel',token:result.token}).catch(()=>{})
}
$('new').onclick=()=>show({stage:'start'})
$('close').onclick=$('cancel').onclick=()=>modal.close()
modal.onclose=()=>{generation++;if(token)post({action:'cancel',token}).catch(()=>{});token=null}
fetch('/example').then(res=>res.json()).then(r=>{
  cloud=r.cloud
  decisionPort=r.decisionPort
  local=r.local
  if(local)$('mode').textContent='Local LLM · Offline sample'
  render(r)
}).catch(()=>{$('title').textContent='Unable to load sample. Refresh to retry.'})
