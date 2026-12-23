const models = ['whistle','needle']
const operations = {restart:'Restart',update:'Update',rollback:'Roll back',install:'Install'}
const markup = `
<style>
:host{display:block;height:100%;color:var(--primary-text-color,#182728);font:15px/1.5 var(--primary-font-family,system-ui);--muted:var(--secondary-text-color,#626f73);--accent:var(--primary-color,#037c76);--line:var(--divider-color,#86959645);--soft:color-mix(in srgb,var(--accent) 10%,transparent)}
*{box-sizing:border-box}
main{height:100%;overflow:auto;background:var(--primary-background-color,#f5f7f7)}
header{display:flex;gap:8px;align-items:center;padding:8px 12px;background:var(--card-background-color,white);border-bottom:1px solid var(--line)}
h1,h2,p{margin:0}
h1{font-size:20px;font-weight:500}h2{font-size:17px;font-weight:600}
p,small,time{color:var(--muted);font-size:14px}
.wrap{max-width:980px;margin:auto;padding:24px 18px 70px}
.row,.title{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.row{justify-content:space-between}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;margin-top:18px}
article{padding:20px;background:var(--card-background-color,white);border-radius:18px;border:1px solid var(--line);overflow-wrap:anywhere}
article ha-icon{color:var(--accent);padding:10px;border-radius:14px;background:var(--soft);box-sizing:content-box}
.metric{font-size:24px;font-weight:500;font-variant-numeric:tabular-nums;margin-top:14px}
.actions{display:flex;flex-wrap:wrap;gap:6px}
button,textarea{color:inherit;background:transparent;font:inherit}
button{cursor:pointer;border:0;border-radius:12px;padding:9px 13px;font-weight:550;font-size:14px;min-height:42px}
button:hover,.actions button{background:var(--soft)}
button:disabled{opacity:.55;cursor:default}
button.primary{background:var(--accent);color:var(--text-primary-color,white)}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
textarea{resize:vertical;width:100%;border:1px solid var(--line);border-radius:10px;margin:16px 0 6px;padding:12px;min-height:120px}
label{display:flex;align-items:center;gap:10px;margin:16px 0;cursor:pointer}
input{margin:0;height:21px;width:21px;accent-color:var(--accent)}
section{margin-top:20px}
#notice{margin-top:12px;overflow-wrap:anywhere}
#notice.error{color:var(--error-color,#bc3636)}
#history div{border-top:1px solid var(--line);padding:10px 0;white-space:pre-wrap}
#history small{display:block}
@media(max-width:680px){.grid{grid-template-columns:1fr}.wrap{padding:16px 12px 72px}article{padding:16px}}
</style>
<main>
<header><button id="menu" aria-label="Menu"><ha-icon icon="mdi:menu"></ha-icon></button><h1>Pop Manager</h1></header>
<div class="wrap">
<div class="row"><div><h2 id="connection">Checking Echo Pop…</h2><p id="stats"></p></div><button id="refresh">Refresh</button></div>
<div role="status" id="notice"></div>
<div class="grid">${models.map((m,i)=>`<article>
<div class="title"><ha-icon icon="mdi:${i?'lightning-bolt-outline':'waveform'}"></ha-icon><div><h2>${i?'Needle':'Whistle'}</h2><p>${i?'Action selection':'Speech to text'}</p></div></div>
<div class="row"><div><div class="metric" id="${m}">—</div><p>Last response</p></div><small id="${m}-version"></small></div>
<div class="actions" id="${m}-actions"></div>
</article>`).join('')}</div>
<p style="margin-top:10px">Only available model actions appear here. Updates require a reviewed package staged locally. Keep the previous version for rollback.</p>
<div class="grid">
<article><h2>Household vocabulary</h2><p>Give Whistle one name or phrase per line. These hints help transcription. They don’t create new actions.</p>
<textarea id="vocab" aria-label="Household vocabulary" placeholder="palak&#10;chai&#10;Al Mulk" rows="7" disabled></textarea>
<div class="row"><small id="counter"></small><button id="undo" disabled>Discard edits</button></div>
<label><input id="fallback" type="checkbox" disabled>Use Whisper if Whistle fails</label>
<p>Requires a local Wyoming Whisper service in Home Assistant.</p>
<section class="row"><button class="primary" id="save" disabled>Save settings</button><small id="dirty"></small></section>
</article>
<article><h2>Recent commands</h2><p>See changes to this Pop’s Last heard and Last reply sensors. Repeated phrases can be missed.</p>
<label><input id="tracking" type="checkbox" disabled>Show recent activity</label>
<p>Shared with admins. Keeps up to 12 changes in memory until switched off or reloaded by Home Assistant. Recorder history is separate.</p>
<section id="history"></section></article>
</div></div></main>`

class PopManager extends HTMLElement {
  constructor(){
    super()
    this.attachShadow({mode:'open'}).innerHTML=markup
    const $=this.$=id=>this.shadowRoot.getElementById(id)
    $('menu').onclick=()=>this.dispatchEvent(new CustomEvent('hass-toggle-menu',{bubbles:true,composed:true}))
    $('refresh').onclick=()=>this.refresh()
    $('undo').onclick=()=>this.reset()
    $('vocab').oninput=$('fallback').onchange=()=>this.validate()
    $('save').onclick=()=>this.task(async()=>{
      const data=await this.api('save',{revision:this.saved.revision,vocabulary:$('vocab').value,fallback:$('fallback').checked})
      this.draw(data,true)
      this.notice('Saved for the next request.')
    })
    $('tracking').onchange=()=>this.task(async()=>{
      const enabled=$('tracking').checked
      $('tracking').checked=!enabled
      this.draw(await this.api('track',{enabled}))
    })
  }
  set hass(value){ this.ha=value; this.start() }
  connectedCallback(){ this.start() }
  disconnectedCallback(){
    clearInterval(this.poll)
    this.poll=null
    this.$('history').replaceChildren()
  }
  start(){
    if(!this.ha || !this.isConnected || this.poll)return
    this.poll=setInterval(async()=>{
      if(!this.running && !this.polling && !document.hidden && this.saved){
        this.polling=true
        const seq=this.seq
        try{
          const data=await this.api('view')
          if(this.seq===seq)this.draw(data)
        }catch{ this.$('history').replaceChildren() }
        finally{ this.polling=false }
      }
    },5000)
    this.refresh()
  }
  api(action,params={}){ return this.ha.callWS({type:'cactus_needle/manager',action,...params}) }
  notice(text,err=false){
    this.$('notice').classList.toggle('error',err)
    this.$('notice').textContent=text
  }
  async task(fn){
    if(this.running)return
    this.running=true
    this.seq=(this.seq||0)+1
    this.notice('Working…')
    this.validate()
    try{ await fn(); if(this.$('notice').textContent==='Working…')this.notice('') }
    catch(e){ this.notice(e.message||'Request failed. Please refresh.',true) }
    finally{ this.running=false; this.validate() }
  }
  refresh(){
    this.task(async()=>{
      this.draw(await this.api('view'))
      await this.status()
    })
  }
  async status(){
    const $=this.$
    $('connection').textContent='Checking Echo Pop…'
    $('stats').textContent=''
    for(const m of models){ $(m+'-actions').replaceChildren(); $(m+'-version').textContent='' }
    let data
    try{data=await this.api('status')}
    catch(e){$('connection').textContent='Device status unavailable'; throw e}
    $('connection').textContent='Echo Pop · '+(data.connection||'Status unknown')
    $('stats').textContent=['memory','storage'].map(k=>data[k+'_available_mb']!=null?data[k+'_available_mb']+' MB '+k+' free':'').filter(Boolean).join(' · ')
    for(const m of models){
      const model=data.models?.[m]
      $(m+'-version').textContent=model?.version||''
      for(const action of Object.keys(operations)){
        if(!model?.actions?.includes(action))continue
        const button=document.createElement('button')
        button.style.marginTop='12px'
        button.textContent=operations[action]
        button.onclick=()=>{
          if(confirm(operations[action]+' '+m+'? Voice service may pause briefly.')){
            this.task(async()=>{
              const result=await this.api(action,{model:m})
              this.notice(result.message||'Completed.')
              await this.status()
            })
          }
        }
        $(m+'-actions').append(button)
      }
    }
  }
  reset(){
    this.$('vocab').value=this.saved.vocabulary
    this.$('fallback').checked=this.saved.fallback
    this.validate()
  }
  validate(){
    const $=this.$
    const n=new TextEncoder().encode($('vocab').value).length
    this.edited=this.saved && ($('vocab').value!==this.saved.vocabulary || $('fallback').checked!==this.saved.fallback)
    $('counter').textContent=n+' / 8192 bytes'
    $('dirty').textContent=n>8192?'Vocabulary too long':this.edited?'Unsaved changes':''
    for(const id of ['tracking','fallback','vocab'])$(id).disabled=this.running||!this.saved
    $('undo').disabled=this.running||!this.edited
    $('save').disabled=this.running||!this.edited||n>8192
    $('refresh').disabled=this.running
    this.shadowRoot.querySelectorAll('.actions button').forEach(b=>b.disabled=this.running)
  }
  draw(data,force=false){
    const $=this.$
    if(force||!this.saved||(!this.edited&&this.saved.revision!==data.revision)){
      this.saved={revision:data.revision,vocabulary:data.vocabulary,fallback:data.fallback}
      this.reset()
    }
    $('tracking').checked=data.tracking
    $('history').replaceChildren(...data.history.map(item=>{
      const row=document.createElement('div'), label=document.createElement('small')
      label.textContent=(item.kind==='heard'?'Heard':'Reply')+' · '+new Date(item.at).toLocaleTimeString()
      row.append(label,item.text)
      return row
    }))
    if(data.tracking&&!data.history.length)$('history').textContent='Waiting for sensor changes…'
    for(const m of models){
      const t=data.timing[m]
      $(m).textContent=Number.isFinite(t)?(t>=1000?(t/1000).toFixed(2)+' s':Math.round(t)+' ms'):'—'
    }
  }
}
if(!customElements.get('cactus-pop-manager'))customElements.define('cactus-pop-manager',PopManager)
