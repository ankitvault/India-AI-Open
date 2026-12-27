const $ = id => document.getElementById(id)
const chatId = location.hash.match(/^#chat=([a-f0-9]{32})$/)?.[1]
const fresh = () => crypto.randomUUID().replaceAll('-', '')
localStorage.demo ||= fresh()
let token = sessionStorage.operator || '', selected = '', list = [], timeline = false
let busy = false, refreshing = false, last = ''
const reasons = {
  CUSTOMER_NOT_REACHABLE:'Customer unreachable', ADDRESS_ISSUE:'Address issue',
  CUSTOMER_REFUSED:'Delivery declined', COD_NOT_READY:'Cash unavailable',
  FUTURE_DELIVERY_REQUESTED:'Later delivery requested'
}
function node(tag, text, cls=''){
  const el = document.createElement(tag)
  el.textContent = text
  el.className = cls
  return el
}
function status(text, ok=false){
  $('status').textContent = text
  $('status').classList.toggle('ok',ok)
}
function error(e){
  $('notice').hidden = !e
  $('notice').textContent = e?.message || ''
}
// Vercel forwards /api to Render. Local static servers call the configured API directly.
const apiOrigin = ['localhost','127.0.0.1'].includes(location.hostname) ? window.API_URL : ''
async function api(path, data){
  const auth = chatId ? 'Chat '+chatId : token ? 'Bearer '+token : 'Demo '+localStorage.demo
  let res
  try {
    res = await fetch(apiOrigin+'/api/'+path,{
      method:data?'POST':'GET', cache:'no-store', headers:{Authorization:auth,'Content-Type':'application/json'},
      body:data?JSON.stringify(data):undefined, signal:AbortSignal.timeout(90000)
    })
  } catch (cause) {
    if(!navigator.onLine) throw Error('You are offline. Reconnect to resume updates.')
    if(cause.name==='TimeoutError') throw Error('The server took too long to respond. Refreshing the conversation.')
    throw Error('The network request failed. Check your connection. Updates will retry automatically.')
  }
  const result = await res.json().catch(()=>null)
  if(!res.ok){
    const message = typeof result?.detail==='string' ? result.detail :
      'The service returned HTTP '+res.status+'. Please try again shortly.'
    throw Object.assign(Error(message),{code:res.status})
  }
  if(result===null && !data) throw Error('Unexpected server response. Please reload the dashboard.')
  return result
}
function metrics(m){
  $('cost').textContent=m?'Estimated cost per rescue '+(m.cost_per_rescue==null?'—':'₹'+m.cost_per_rescue.toFixed(2))+
    ' · ₹'+m.outbound_rate+' per outbound message + ₹'+m.overhead+' total overhead':''
  const values = [
    ['Contacted',m?.contacted,'M4 4h16v12H9l-5 4z M8 9h8 M8 12h5'],
    ['Resolved',m?.resolved,'M21 12a9 9 0 1 1-9-9h3 M9 11l3 3 9-10'],
    ['Rescued',m?m.rescued+'%':null,'M3 17l6-6 4 4 8-9 M14 6h7v7'],
    ['Median resolution',m?.seconds==null?null:m.seconds<60?Math.round(m.seconds)+'s':Math.round(m.seconds/60)+' min','M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 6v6l4 2']
  ]
  $('metrics').replaceChildren(...values.map(([label,value,path])=>{
    const item=node('div','','metric')
    item.innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="'+path+'"/></svg>'
    item.append(node('span',label),node('b',value??'—'))
    return item
  }))
}
function state(c){
  if(c.opted_out) return 'Opted out'
  if(c.outcome) return 'Resolved'
  if(c.state==='closed') return 'Closed'
  if(c.state==='pending') return 'Pending'
  return c.human_takeover?'Human':'Open'
}
function queue(){
  const q=$('search').value.trim().toLowerCase(), filter=$('filter').value
  const rows=list.filter(c=>(c.awb+' '+c.city+' '+c.brand+' '+reasons[c.reason]).toLowerCase().includes(q)
    && (filter==='All cases'||filter===state(c)))
  $('count').textContent=rows.length
  $('queue').replaceChildren(...rows.map(c=>{
    const b=node('button',c.awb,'case'+(selected===c.id?' active':''))
    b.prepend(node('span',state(c),'pill '+state(c)))
    b.append(node('small',(reasons[c.reason]||c.reason)+' · '+c.city+' · '+c.lang.toUpperCase()))
    b.onclick=()=>{
      if(busy)return
      selected=c.id
      $('compose').elements[0].value=''
      queue()
      detail().catch(error)
      if(innerWidth<801)$('detail').scrollIntoView({behavior:'smooth'})
    }
    return b
  }))
  if(!rows.length)$('queue').append(node('p',list.length?'No matching shipments':'Waiting for open NDRs','foot'))
}
function paint(box, rows){
  const key=JSON.stringify([selected,timeline,rows])
  if(last===key)return
  last=key
  box.replaceChildren()
  for(const row of rows){
    const date=new Date(row.created_at.replace(' ','T')+'Z')
    const time=date.toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'})
    const mine=chatId?row.direction==='inbound':row.actor!=='customer'
    if(timeline){
      box.append(node('div',time+' · '+row.actor+' · '+row.event_type,'event'))
    }else if(row.text){
      const bubble=node('div',row.text,'bubble'+(mine?' mine':''))
      bubble.prepend(node('small',(chatId?(mine?'You':'Dellivery'):row.actor)+' · '+time))
      box.append(bubble)
    }
  }
  box.scrollTop=box.scrollHeight
}
function enable(form,yes,placeholder){
  for(const el of form.elements)el.disabled=!yes||busy
  form.elements[0].placeholder=placeholder
}
async function detail(){
  const c=list.find(r=>r.id===selected)
  if(!c)return
  $('awb').textContent=c.awb
  $('reason').textContent=[c.brand,reasons[c.reason]||c.reason,c.city,c.outcome||state(c)].filter(Boolean).join(' · ')
  $('take').textContent=c.human_takeover?'Resume agent':'Take over'
  $('take').disabled=busy||!['Open','Human'].includes(state(c))
  $('customer').href='#chat='+c.id
  $('customer').textContent=token?'Customer link ↗':'Try customer chat ↗'
  $('timeline').classList.toggle('selected',timeline)
  $('conversation').classList.toggle('selected',!timeline)
  enable($('compose'),state(c)==='Human',state(c)==='Human'?'Reply as operator':'Take over to reply')
  const events=await api('cases/'+c.id)
  if(selected===c.id)paint($('thread'),events)
}
async function customer(){
  const result=await api('chat')
  $('order').textContent=result.awb+' · '+(result.closed?'Closed':result.human?'Operator connected':'Delivery assistant')
  paint($('chat'),result.messages)
  enable($('send'),!result.closed,result.closed?'Conversation closed':'Type a message…')
  $('quick').replaceChildren()
  if(result.closed||result.human)return
  const text=result.messages.at(-1)?.text||''
  const choices=/Confirm|Pakka|पुष्टि|உறுதி/.test(text)?['Yes','No']:
    ['Day after tomorrow morning','Pay online','Return it']
  for(const label of choices){
    const b=node('button',label)
    b.onclick=()=>{$('send').elements[0].value=label;$('send').requestSubmit()}
    $('quick').append(b)
  }
}
async function refresh(){
  if(refreshing||busy)return
  refreshing=true
  try{
    if(chatId){
      await customer()
      status('Connected',true)
    }else{
      const current=token
      const data=await api('cases')
      if(current!==token)return
      list=data.cases
      if(!list.some(c=>c.id===selected))selected=list[0]?.id||''
      metrics(data.metrics)
      queue()
      await detail()
      status(data.sync==='Simulated'?'Demo connected':data.sync,!data.sync.includes('unavailable'))
    }
    if($('notice').dataset.network)error()
  }catch(e){
    status(!navigator.onLine?'Offline':e.code===401?'Sign in required':e.code?'HTTP '+e.code:'Reconnecting...')
    $('notice').dataset.network='yes'
    error(e)
  }finally{refreshing=false}
}
async function action(path,data,form){
  if(busy)return
  busy=true
  error()
  delete $('notice').dataset.network
  try{
    await api(path,data)
    if(form)form.reset()
  }catch(e){error(e)}
  finally{busy=false;await refresh()}
}
for(const id of ['compose','send']){
  $(id).onsubmit=e=>{
    e.preventDefault()
    const text=$(id).elements[0].value.trim()
    if(text)action(chatId?'chat':'cases/'+selected+'/reply',{text},$(id))
  }
}
$('take').onclick=()=>action('cases/'+selected+'/takeover',{enabled:!list.find(c=>c.id===selected).human_takeover})
$('timeline').onclick=()=>{timeline=true;detail().catch(error)}
$('conversation').onclick=()=>{timeline=false;detail().catch(error)}
$('search').oninput=queue
$('filter').onchange=queue
$('reset').onclick=()=>{localStorage.demo=fresh();location.reload()}
$('mode').onclick=()=>{
  if(token){sessionStorage.removeItem('operator');location.reload()}
  else document.querySelector('dialog').showModal()
}
$('login').onsubmit=e=>{
  e.preventDefault()
  sessionStorage.operator=$('login').elements[0].value.trim()
  location.reload()
}
$('cancel').onclick=()=>document.querySelector('dialog').close()
if(chatId){
  $('desk').hidden=$('mode').hidden=true
  $('phone').hidden=false
  $('product').textContent='Customer chat'
}else{
  metrics()
  if(token){
    $('badge').textContent='Live workspace'
    $('reset').hidden=true
    $('mode').textContent='Sign out'
  }
}
refresh()
setInterval(refresh,5000)
window.onfocus=refresh
window.ononline=refresh
