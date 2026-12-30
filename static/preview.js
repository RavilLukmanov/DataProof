const form = document.querySelector('form')
const get = id => document.getElementById(id)
const panel = form.querySelector('article')
let revision = 0
function node(parent,tag,text=''){
  const item=document.createElement(tag)
  item.textContent=text
  parent.append(item)
  return item
}
function clearPreview(){
  clearQuality()
  revision++
  if(get('run').disabled) form.elements.profile.value=''
  get('profile-status').textContent=''
  get('run').disabled=false
  panel.hidden=true
  for(const id of ['samples','fields','message']) get(id).replaceChildren()
}
for(const file of form.querySelectorAll('[type=file][name],select[name^=enc],select[name^=sep]')) file.onchange=()=>{
  clearPreview()
  get('sheets').replaceChildren()
}
async function preview(names){
  clearPreview()
  const current=revision
  if(!form.reportValidity()) return
  if(names) get('sheets').replaceChildren()
  const data=new FormData(form)
  if(names) data.append('names','1')
  get('message').textContent='Чтение…'
  try{
    const response=await fetch('/preview',{method:'POST',body:data})
    if(!response.ok) throw Error(response.status===413?'Превышен размер файлов':await response.text())
    const sides=await response.json()
    if(current!==revision) return
    get('message').textContent=''
    if(names){
      sides.forEach((titles,i)=>{
        const select=node(node(get('sheets'),'label',i?'После · ':'До · '),'select')
        select.name=i
        titles.forEach((title,j)=>node(select,'option',title).value=j)
        select.onchange=()=>preview(false)
      })
      return preview(false)
    }
    sides.forEach(({headers,count,sample,source},i)=>{
      const box=node(get('samples'),'section')
      box.style.overflow='auto'
      node(box,'b',(i?'После':'До')+' · '+count+' строк')
      node(box,'p',source)
      const table=node(box,'table')
      table.style.tableLayout='auto'
      const head=node(table,'tr')
      headers.forEach(c=>node(head,'th',c))
      for(const row of sample){
        const tr=node(table,'tr')
        headers.forEach(c=>node(tr,'td',row[c]||'⟨пусто⟩'))
      }
    })
    for(const c of sides[0].headers.filter(c=>sides[1].headers.includes(c))){
      const tr=node(get('fields'),'tr')
      node(tr,'td',c)
      function input(name,type,value){
        const el=node(node(tr,'td'),'input')
        Object.assign(el,{name,type,value})
        return el
      }
      const formats=[0,1].map(i=>{
        const sel=node(node(tr,'td'),'select')
        sel.name='fmt'+i+'_'+c
        for(const [id,title] of Object.entries({text:'Текст',dot:'1234.56',comma:'1234,56',ru:'1 234,56',eu:'1.234,56',us:'1,234.56',iso:'ГГГГ-ММ-ДД',dmy:'ДД.ММ.ГГГГ',mdy:'ММ/ДД/ГГГГ'}))
          node(sel,'option',title).value=id
        return sel
      })
      const key=input('key','checkbox',c)
      const ignore=input('ignore','checkbox',c)
      ignore.setAttribute('aria-label','Исключить '+c)
      const control=input('control','checkbox',c)
      const tol=input('tol_'+c,'text','0')
      const sum=input('sum_'+c,'text','0')
      function refresh(){
        key.disabled=ignore.checked
        ignore.disabled=key.checked
        const locked=key.checked || ignore.checked
        formats.forEach(el=>el.disabled=locked)
        control.disabled=locked || !formats.every(el=>['dot','comma','ru','eu','us'].includes(el.value))
        if(control.disabled) control.checked=false
        sum.disabled=tol.disabled=!control.checked
      }
      for(const el of [...formats,key,ignore,control]) el.onchange=refresh
      refresh()
    }
    panel.hidden=false
    profileChanged()
    if(!get('fields').children.length) get('message').textContent='Нет общих полей. Используйте профиль с переименованием.'
  }catch(err){
    if(current===revision) get('message').textContent=err.message
  }
}
get('preview').onclick=()=>preview(true)
const channel = new BroadcastChannel('dataproof-clear')
let pending=false
function resetView(){
  clearPreview()
  form.reset()
  profileChanged()
  get('sheets').replaceChildren()
  get('results')?.remove()
}
channel.onmessage=resetView
window.addEventListener('pagehide',resetView)
get('clear').onclick=async()=>{
  resetView()
  channel.postMessage('clear')
  try {
    const res=await fetch('/clear',{method:'POST'})
    if(!res.ok) throw Error()
    get('message').textContent='Отчёт и выбранные файлы очищены'
  }catch{
    get('message').textContent='Не удалось подтвердить очистку. Остановите сервер.'
  }
}
async function requestReport(url,body){
  if(pending) return
  pending=true
  if(body) get('results')?.remove()
  const current=revision
  const headers=body?{}:{'X-DataProof':get('results').dataset.access}
  get('message').textContent='Обработка…'
  try{
    const response=await fetch(url,{method:'POST',headers,body})
    if(current!==revision) return
    if(!response.ok){
      const text=await response.text()
      throw Error(new DOMParser().parseFromString(text,'text/html').querySelector('strong')?.textContent || (text.startsWith('<')?'Ошибка проверки':text))
    }
    const downloads={
      'application/zip':'dataproof.zip',
      'text/html':'dataproof-summary.html',
      'application/json':response.headers.get('Content-Disposition')?.includes('dataproof-profile.json')
        ? 'dataproof-profile.json' : 'dataproof-summary.json'
    }
    const filename=downloads[response.headers.get('Content-Type')?.split(';')[0]]
    if(filename && response.headers.get('Content-Disposition')?.startsWith('attachment')){
      const blob=await response.blob()
      if(current!==revision) return
      const a=document.createElement('a')
      a.href=URL.createObjectURL(blob)
      a.download=filename
      a.click()
      setTimeout(()=>URL.revokeObjectURL(a.href),1000)
      get('message').textContent=''
      return
    }
    const html=await response.text()
    if(current!==revision) return
    const results=new DOMParser().parseFromString(html,'text/html').getElementById('results')
    if(!results) throw Error('Нет результатов')
    if(body?.has('demo')) resetView()
    get('results')?.remove()
    get('message').textContent=''
    document.body.append(results)
    if(body) results.scrollIntoView()
    else focusEvidence()
  }catch(err){
    if(current===revision) get('message').textContent=err.message
  }finally{pending=false}
}
form.onsubmit=e=>{
  e.preventDefault()
  if(e.submitter?.id==='run' && !form.elements.profile.value && !form.querySelector('[name=key]:checked')){
    get('message').textContent='Выберите ключ'
    return
  }
  const data=new FormData(form)
  if(e.submitter?.name==='demo'){
    const demo=new FormData()
    demo.append('demo','1')
    requestReport('/',demo)
  }else requestReport('/',data)
}
document.addEventListener('submit',e=>{
  if(!e.target.closest('#results')) return
  e.preventDefault()
  requestReport('/audit?'+new URLSearchParams(new FormData(e.target)))
})
function focusEvidence(){
  const title=get('evidence-title')
  title.focus({preventScroll:true})
  title.scrollIntoView({block:'start'})
}

document.addEventListener('click',e=>{
  if(e.target.closest('#jump-evidence')) return focusEvidence()
  if(e.target.closest('#back-explanation')){
    get('jump-evidence').focus({preventScroll:true})
    get('why-checks').scrollIntoView({block:'start'})
    return
  }
  const link=e.target.closest('#results a')
  if(!link) return
  e.preventDefault()
  requestReport(link.href)
})

function invalidate(){
  revision++
  get('results')?.remove()
}
form.addEventListener('input',invalidate)
form.addEventListener('change',()=>get('results')?.remove())

// This request depends on the input selection and the key, not on tolerances.
const quality=get('quality')
let qualityRevision=0
let qualityTimer
let qualityRequest

function clearQuality(){
  qualityRevision++
  clearTimeout(qualityTimer)
  qualityRequest?.abort()
  quality.textContent='Выберите ключ для проверки всех записей.'
}

function scheduleQuality(importing=false){
  clearQuality()
  if(panel.hidden) return
  const profile=Boolean(form.elements.profile.value)
  if(!profile && !form.querySelector('[name=key]:checked')) return
  const version=qualityRevision
  quality.textContent='Проверяем ключ по всем записям…'
  qualityTimer=setTimeout(async()=>{
    const request=new AbortController()
    qualityRequest=request
    try{
      const response=await fetch('/key-quality',{
        method:'POST', body:new FormData(form), signal:request.signal
      })
      if(!response.ok) throw Error()
      const data=await response.json()
      if(version!==qualityRevision) return
      showQuality(data,profile)
      if(importing){
        get('profile-status').textContent='Профиль проверен и применён.'
        get('run').disabled=false
      }
    }catch{
      if(version===qualityRevision){
        if(importing) rejectProfile('Профиль не прошёл проверку. Сверьте поля и листы с выгрузками.')
        quality.textContent='Проверка недоступна. Проверьте общие поля, листы, кодировки и профиль.'
      }
    }
  },300)
}

function showQuality({sides,matched,overlap,ambiguous},profile){
  quality.replaceChildren()
  node(quality,'h3',profile?'Качество ключа из профиля':'Качество выбранного ключа')
  const table=node(quality,'table')
  const header=node(table,'tr')
  for(const title of ['Показатель','До','После']) node(header,'th',title).scope='col'
  for(const [field,label] of Object.entries({
    rows:'Всего записей', missing:'Неполный ключ', blank:'Включая пустые поля',
    null:'Включая NULL', duplicate_groups:'Группы дублей', duplicate_rows:'Записей в дублях',
    unique:'Полный уникальный ключ', coverage:'Доля от всех записей'
  })){
    const tr=node(table,'tr')
    tr.dataset.metric=field
    node(tr,'th',label).scope='row'
    for(const side of sides){
      let value=side[field]
      if(field==='coverage'){
        value=side.rows
          ? (side.unique/side.rows).toLocaleString('ru-RU',{style:'percent',maximumFractionDigits:4})
          : '—'
      }
      node(tr,'td',value)
    }
  }
  node(quality,'b','Совпало один к одному: '+matched).dataset.metric='matched'
  node(quality,'p','Общих полных ключей: '+overlap+' · Неоднозначных групп: '+ambiguous)
  if(sides.some(side=>!side.rows)){
    node(quality,'aside','В одной или обеих выгрузках нет записей.')
  }else if(!matched){
    node(quality,'aside','Нет однозначных пар. Проверьте выбор полей и представление ключей.')
  }
  if(ambiguous){
    node(quality,'aside','Повтор хотя бы с одной стороны или неполный ключ исключает всю группу из построчного сравнения.')
  }
  node(quality,'small','Дубли считаются среди полных ключей. Пустые поля (включая пробелы) и \\N могут встречаться в одной записи. Ключи сравниваются буквально. Даже полное совпадение не подтверждает выбор ключа.')
}

form.addEventListener('change',event=>{
  if(event.target.name==='key') scheduleQuality()
})
function profileChanged(importing=false){
  get('run').disabled=importing
  get('profile-status').textContent=importing?'Проверяем профиль…':''
  const active=Boolean(form.elements.profile.value)
  get('manual').disabled=active
  get('profile-note').hidden=!active
  scheduleQuality(importing)
}
form.elements.profile.addEventListener('input',()=>profileChanged())

function rejectProfile(message){
  form.elements.profile.value=''
  profileChanged()
  get('profile-status').textContent=message
}

get('profile-file').onchange=async event=>{
  const file=event.target.files[0]
  if(!file) return
  event.target.value=''
  invalidate()
  clearQuality()
  const version=revision
  form.elements.profile.value=''
  get('manual').disabled=true
  get('profile-note').hidden=true
  get('run').disabled=true
  get('profile-status').textContent='Чтение…'
  if(file.size>65536) return rejectProfile('Файл больше 64 КиБ.')
  try{
    const text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer())
    if(version!==revision) return
    JSON.parse(text)
    form.elements.profile.value=text
    profileChanged(true)
  }catch{
    if(version===revision) rejectProfile('Не удалось прочитать JSON в UTF-8.')
  }
}
