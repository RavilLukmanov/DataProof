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
  revision++
  panel.hidden=true
  for(const id of ['samples','fields','message']) get(id).replaceChildren()
}
for(const file of form.querySelectorAll('[type=file],select[name^=enc]')) file.onchange=()=>{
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
    sides.forEach(({headers,count,sample},i)=>{
      const box=node(get('samples'),'section')
      box.style.overflow='auto'
      node(box,'b',(i?'После':'До')+' · '+count+' строк')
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
      const control=input('control','checkbox',c)
      const tol=input('tol_'+c,'text','0')
      const sum=input('sum_'+c,'text','0')
      function refresh(){
        formats.forEach(el=>el.disabled=key.checked)
        control.disabled=key.checked || !formats.every(el=>['dot','comma','ru','eu','us'].includes(el.value))
        if(control.disabled) control.checked=false
        sum.disabled=tol.disabled=!control.checked
      }
      for(const el of [...formats,key,control]) el.onchange=refresh
      refresh()
    }
    panel.hidden=false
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
    if(response.headers.get('Content-Type')?.startsWith('application/zip')){
      const blob=await response.blob()
      if(current!==revision) return
      const a=document.createElement('a')
      a.href=URL.createObjectURL(blob)
      a.download='dataproof.zip'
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
    results.scrollIntoView()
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
document.addEventListener('click',e=>{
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
