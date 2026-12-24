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
.wide{grid-column:1/-1}
#history .review,#rules .review{border-top:1px solid var(--line);padding:14px 0;display:grid;gap:6px}
#history .review small.warn {color:var(--warning-color,#a36007)}
.review .links{display:flex;flex-wrap:wrap;gap:6px;padding:0!important;border:0!important}
.review button{background:var(--soft)}
.review button.primary{background:var(--accent)}
.review input{background:var(--primary-background-color);color:inherit;border:1px solid var(--line);border-radius:10px;padding:10px;width:100%;height:44px;font:inherit;cursor:text}
.review form{display:grid;gap:10px}
.review .links[hidden],.review form[hidden]{display:none}
@media(max-width:680px){.grid{grid-template-columns:1fr}.wrap{padding:16px 12px 72px}article{padding:16px}}

#flows{margin-top:16px}
#flows [hidden]{display:none}
#flows p{margin-top:5px}
#flows .board{display:grid;grid-template-columns:1fr 26px 1.2fr 26px 1fr;align-items:stretch;margin:16px -8px 10px;padding:20px 10px;border-radius:14px;background:radial-gradient(var(--line) 1px,transparent 1px) 0 0/15px 15px,var(--primary-background-color,#f4f7fb)}
#flows fieldset{margin:0;min-width:0;border:1px solid var(--line);border-radius:14px;padding:14px;background:var(--card-background-color,#fff);box-shadow:0 2px 6px #00000008}
#flows fieldset b{display:flex;align-items:center;gap:8px}
#flows fieldset ha-icon{padding:6px;--mdc-icon-size:18px}
#flows .wire{align-self:center;height:2px;position:relative;background:var(--accent)}
#flows .wire:before,#flows .wire:after{content:'';position:absolute;top:-3px;left:-4px;background:var(--accent);border-radius:100%;width:8px;height:8px}
#flows .wire:after{left:auto;right:-4px}
#flows input,#flows select{display:block;box-sizing:border-box;height:42px;width:100%;min-width:0;color:inherit;font:inherit;border:1px solid var(--line);background:var(--card-background-color,#fff);border-radius:9px;padding:0 9px;margin:12px 0 6px;cursor:text}
#flows select{cursor:pointer}
#flows .binding{border-top:1px solid var(--line);padding-top:10px;margin-top:10px;overflow-wrap:anywhere}
#flows .binding>div:first-child{flex:1;min-width:120px}
#flows small{display:block;overflow-wrap:anywhere}
#preview{margin:8px 0 16px;overflow-wrap:anywhere;color:var(--primary-text-color)}
#flows button:not(.primary){background:var(--soft)}
@media(max-width:850px){
 #flows .board{grid-template-columns:1fr;grid-template-rows:auto 22px auto 22px auto}
 #flows .wire{justify-self:center;width:2px;height:100%}
 #flows .wire:before,#flows .wire:after{top:-4px;left:-3px}
 #flows .wire:after{top:auto;bottom:-4px}
}

#family [hidden]{display:none}
#family .line{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
#family .person{padding:14px 0;border-top:1px solid var(--line);overflow-wrap:anywhere}
#family .person div{flex:1;min-width:100px}
#family small{display:block;margin-top:5px}
#family .fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,255px),1fr));gap:16px;margin:20px 0}
#family .fields label{display:grid;gap:6px;margin:0;min-width:0;font-weight:500}
#family select,#family input:not([type=checkbox]){font:inherit;color:inherit;width:100%;min-width:0;height:44px;padding:9px;border:1px solid var(--line);border-radius:11px;background:var(--card-background-color,white)}
#family button:not(.primary){background:var(--soft)}
#family .error,#family #removeMember{color:var(--error-color,#c03e42)}
#family .chips{display:flex;gap:6px;flex-wrap:wrap}
#family .chips button{padding:5px 12px;min-height:34px;overflow-wrap:anywhere;max-width:100%}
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

<article id="flows">
<div class="row"><h2>Voice actions</h2><button class="primary" id="newFlow">+ New action</button></div>
<p>Say “turn on” followed by an exposed script or scene name or alias. For a custom phrase, link it to a control below.</p>
<form id="designer" hidden>
<div class="board">
<fieldset><b><ha-icon icon="mdi:microphone-outline"></ha-icon>When I say</b>
<input id="phrase" maxlength="256" required placeholder="Start the dishwasher" aria-label="Spoken phrase">
<small>Use a full phrase. The Pop asks before running it.</small></fieldset>
<span class="wire"></span>
<fieldset><b><ha-icon icon="mdi:devices"></ha-icon>Control</b>
<input id="filter" type="search" aria-label="Filter entities" placeholder="Find a device or script">
<select id="entity" aria-label="Target entity" required></select>
<small id="entityHint"></small></fieldset>
<span class="wire"></span>
<fieldset><b><ha-icon icon="mdi:lightning-bolt-outline"></ha-icon>Then do</b>
<select id="operation" aria-label="Action" required></select>
<select hidden id="choice" aria-label="Option"></select>
<input hidden id="level" aria-label="Brightness percent" type="number" min="1" max="100" step="1" value="50">
<small id="verbHint"></small></fieldset>
</div>
<div id="preview" role="status"></div>
<div class="row"><small>Saving never operates a device.</small><div><button type="button" id="cancelFlow">Cancel</button> <button class="primary" id="bind" disabled>Save action</button></div></div>
</form><div id="bindings"></div>
</article>
<div class="grid">
<article><h2>Household vocabulary</h2><p>Give Whistle one name or phrase per line. These hints help transcription. They don’t create new actions.</p>
<textarea id="vocab" aria-label="Household vocabulary" placeholder="palak&#10;chai&#10;Al Mulk" rows="7" disabled></textarea>
<div class="row"><small id="counter"></small><button id="undo" disabled>Discard edits</button></div>
<label><input id="fallback" type="checkbox" disabled>Use Whisper if Whistle fails</label>
<p>Requires a local Wyoming Whisper service in Home Assistant.</p>
<section class="row"><button class="primary" id="save" disabled>Save settings</button><small id="dirty"></small></section>
</article>
<article><h2>Recent commands</h2><p>Review this speaker’s Cactus requests and replies. Failure labels are estimates based on the reply.</p>
<label><input id="tracking" type="checkbox" disabled>Show recent activity</label>
<p>Shared with admins. Keeps up to 12 requests in memory until switched off or reloaded by Home Assistant. Recorder history is separate.</p>
<section id="history"></section></article>

<article class="wide" id="family" hidden>
<div class="line"><h2>Family members</h2><button id="addMember" class="primary">Add member</button></div>
<p>Use names or nicknames for reminders and tasks. Share each local calendar and task list with Assist.</p>
<div id="members"></div>
<form id="editMember" hidden>
<h3 id="memberTitle"></h3>
<div class="fields">
<label>Name<input name="name" required maxlength="80" autocomplete="off"></label>
<label>Also known as<input name="alias" maxlength="80" placeholder="Type a nickname and press Enter" autocomplete="off"></label>
</div>
<div class="chips"></div>
<div class="fields">
<label>Room<select name="area"></select></label>
<label>Companion app phone<select name="phone"></select></label>
<label>Reminder calendar<select name="calendar"></select></label>
<label>Task list<select name="todo"></select></label>
<label>Notification priority<select name="priority"><option value="active">Normal</option><option value="time-sensitive">Time sensitive</option></select></label>
<label>Critical alert volume (%)<input name="volume" type="number" required min="1" max="100"></label>
<label>Calling contact (reserved)<input name="contact" maxlength="80" autocomplete="off" placeholder="Optional · calling unavailable"></label>
</div>
<label><input type="checkbox" name="announce">Announce scheduled reminders on the Pop</label>
<p>Reminders require a local calendar. Say “urgently remind” for a critical alert on a compatible phone with permission. Changing the phone cancels pending snoozes.</p>
<div class="line"><button id="removeMember" type="button">Remove member</button><button id="cancelMember" type="button">Cancel</button><button type="submit" class="primary">Save member</button></div>
</form>
<p id="familyStatus" role="status"></p>
</article>
<article class="wide"><h2>Saved corrections</h2>
<p>Only exact phrases match, ignoring case, extra spaces and final punctuation. The Pop asks before using a correction. Removing it restores normal handling.</p>
<section id="rules"></section></article>
</div></div></main>`

class PopManager extends HTMLElement {
  constructor(){
    super()
    this.attachShadow({mode:'open'}).innerHTML=markup
    const $=this.$=id=>this.shadowRoot.getElementById(id)
    $('newFlow').onclick=()=>this.design('')
    $('cancelFlow').onclick=()=>{$('designer').hidden=true}
    $('designer').onsubmit=e=>{
      e.preventDefault()
      this.task(async()=>{
        if(this.edited)throw Error('Save or discard vocabulary edits first.')
        const spec=this.spec()
        if(!spec)throw Error('Choose an available action.')
        this.draw(await this.api('bind',{...spec,heard:$('phrase').value,previous:this.previous,revision:this.flowRevision}))
        $('designer').hidden=true
        this.notice('Saved. Say the phrase and confirm to run it.')
      })
    }
    $('filter').oninput=()=>this.showTargets()
    $('entity').onchange=()=>this.operations()
    $('operation').onchange=()=>this.options()
    for(const id of ['phrase','level','choice'])$(id).oninput=()=>this.preview()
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
    this.reviewSig=null
    this.$('history').replaceChildren()
    this.$('rules').replaceChildren()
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
  design(phrase,existing=null){
    this.task(async()=>{
      const $=this.$
      if(!this.saved||this.edited)throw Error('Finish your current edits first.')
      const {targets}=await this.api('targets')
      this.targets=targets
      this.previous=existing?phrase:''
      this.flowRevision=this.saved.revision
      $('designer').reset()
      $('designer').hidden=false
      $('phrase').value=phrase
      this.showTargets(existing)
      $('phrase').focus()
      $('designer').scrollIntoView({block:'nearest'})
    })
  }
  showTargets(existing){
    const $=this.$
    const query=$('filter').value.trim().toLowerCase()
    const rows=this.targets.filter(x=>([x.name,x.entity,...(x.aliases||[])].join(' ')).toLowerCase().includes(query))
    $('entity').replaceChildren(new Option(rows.length?'Choose a control':'No matching controls',''),
      ...rows.map(x=>new Option(x.name+' · '+x.entity+(x.online?'':' (offline)'),x.entity)))
    if(existing)$('entity').value=existing.entity
    this.operations(existing)
  }
  operations(existing){
    const $=this.$
    const t=this.picked=this.targets.find(x=>x.entity===$('entity').value)
    $('entityHint').textContent=t?t.entity+(t.aliases?.length?' · Also called '+t.aliases.join(', '):'')+(t.online?'':' · Offline'):'Only supported entities exposed to Assist appear here.'
    const choices=Object.entries(t?.choices||{})
    $('operation').replaceChildren(new Option('Choose an action',''),...choices.map(([k,v])=>new Option(v,k)))
    if(existing)$('operation').value=existing.operation
    else if(choices.length===1)$('operation').value=choices[0][0]
    this.options(existing)
  }
  options(existing){
    const $=this.$,op=$('operation').value
    $('choice').hidden=$('choice').disabled=op!=='select_option'
    $('level').hidden=$('level').disabled=op!=='brightness'
    $('choice').replaceChildren(new Option('Choose an option',''),...(this.picked?.options||[]).map(v=>new Option(v,v)))
    if(existing&&op==='select_option')$('choice').value=existing.value
    $('level').value=existing&&op==='brightness'?existing.value:'50'
    $('verbHint').textContent=op==='brightness'?'Brightness from 1 to 100%':op==='turn_on'?'Power and cycle start can be separate controls.':''
    this.preview()
  }
  spec(){
    const $=this.$,operation=$('operation').value,t=this.picked
    if(!t||!operation||!$('phrase').value.trim())return null
    const value=operation==='brightness'?$('level').value:operation==='select_option'?$('choice').value:''
    if(operation==='brightness'&&(!value||!$('level').checkValidity())||operation==='select_option'&&!value)return null
    return {identity:t.identity,entity:t.entity,operation,value}
  }
  preview(){
    const $=this.$,s=this.spec()
    $('bind').disabled=!s
    $('preview').textContent=s?'“'+$('phrase').value.trim()+'” → Confirm → '+this.picked.choices[s.operation]+' · '+this.picked.name+(s.value?' · '+s.value+(s.operation==='brightness'?'%':''):''):'Choose a phrase, control and action to preview.'
  }
  review(data){
    const make=(tag,text,cls='')=>{
      const el=document.createElement(tag)
      el.className=cls
      if(text)el.textContent=text
      return el
    }
    const button=(label,fn)=>{
      const el=make('button',label)
      el.type='button';el.onclick=fn;return el
    }
    const action=(name,props)=>this.task(async()=>{
      if(this.edited&&name!=='dismiss')throw Error('Save or discard your vocabulary edits first.')
      this.draw(await this.api(name,{revision:this.saved.revision,...props}))
      this.notice({teach:'Correction saved. No action was run.',unbind:'Voice action removed.',forget:'Correction removed.',dismiss:'Dismissed.'}[name])
    })
    const bindings=this.$('bindings')
    bindings.replaceChildren(...Object.entries(data.bindings||{}).map(([phrase,spec])=>{
      const row=make('div','','row binding'),desc=make('div')
      desc.append(make('strong',phrase),make('small',spec.label+' · '+spec.entity))
      row.append(desc,button('Edit',()=>this.design(phrase,spec)),button('Remove action',()=>{
        if(confirm('Remove “'+phrase+'”?'))action('unbind',{previous:phrase})
      }))
      return row
    }))
    const history=this.$('history'),rules=this.$('rules')
    const old=new Map([...history.children].map(row=>[row.dataset.id,row]))
    const nodes=(data.history||[]).map(item=>{
      if(item.id&&old.has(item.id))return old.get(item.id)
      const row=make('div','','review')
      row.dataset.id=item.id||''
      row.append(make('small',(item.status||'Heard')+' · '+new Date(item.at).toLocaleTimeString(),item.status==='Possible failure'?'warn':''),make('strong',item.text),make('p',item.reply))
      const links=make('div','','links'), form=make('form')
      form.hidden=true
      if(item.editable){
        links.append(button('Link action',()=>this.design(item.text)))
        const input=make('input')
        input.autocomplete='off';input.required=true;input.maxLength=256
        input.setAttribute('aria-label','Intended command')
        input.placeholder='Turn on the kitchen lights'
        const save=make('button','Save correction','primary')
        save.type='submit'
        const actions=make('div','','links')
        actions.append(save,button('Cancel',()=>{form.hidden=true;links.hidden=false;input.value=''}))
        form.append(make('strong','What were you trying to do?'),input,make('small','Enter a command Assist already understands. This saves the phrase for all users of this Pop.'),actions)
        form.onsubmit=e=>{e.preventDefault();action('teach',{row:item.id,replacement:input.value})}
        links.append(button('Correct',()=>{form.hidden=false;links.hidden=true;input.focus()}))
      }
      links.append(button('Dismiss',()=>action('dismiss',{row:item.id})))
      row.append(links,form)
      return row
    })
    for(const child of [...history.children])if(!nodes.includes(child))child.remove()
    if(!nodes.length)history.textContent=data.tracking?'Waiting for a request…':''
    else{
      if(!history.children.length)history.textContent=''
      nodes.forEach((row,i)=>{if(history.children[i]!==row)history.insertBefore(row,history.children[i]||null)})
    }
    rules.replaceChildren(...Object.entries(data.rules||{}).map(([heard,replacement])=>{
      const row=make('div','','review')
      row.append(make('small',heard),make('strong',replacement),button('Remove',()=>action('forget',{heard})))
      return row
    }))
    if(!rules.children.length)rules.textContent='No corrections yet.'
  }

  drawFamily(data){
    if(!data)return
    const $=this.$, form=$('editMember'), list=$('members'), status=$('familyStatus')
    $('family').hidden=false
    this.latestFamily=data
    const sig=JSON.stringify(data)
    if(!form.hidden || sig===this.familySig)return
    this.familySig=sig
    list.replaceChildren()
    const node=(tag,text)=>{const el=document.createElement(tag);el.textContent=text;return el}
    const feedback=(text,bad=false)=>{status.textContent=text;status.classList.toggle('error',bad)}
    const open=(id='',m={})=>{
      feedback('')
      form.hidden=false
      list.hidden=$('addMember').hidden=true
      $('memberTitle').textContent=id?'Edit '+m.name:'New member'
      $('removeMember').hidden=!id
      const field=k=>form.elements.namedItem(k)
      const aliases=[...(m.aliases||[])]
      const chips=form.querySelector('.chips')
      function render(){
        chips.replaceChildren()
        aliases.forEach((value,i)=>{
          const b=node('button',value+' ×')
          b.type='button'
          b.setAttribute('aria-label','Remove '+value)
          b.onclick=()=>{aliases.splice(i,1);render()}
          chips.append(b)
        })
      }
      const commit=()=>{
        aliases.push(...field('alias').value.split(',').map(v=>v.trim()).filter(Boolean))
        field('alias').value=''
        render()
      }
      render()
      field('alias').value=''
      field('alias').onkeydown=e=>{if(!e.isComposing&&['Enter',','].includes(e.key)){e.preventDefault();commit()}}
      field('alias').onblur=commit
      for(const k of ['area','calendar','todo','phone']){
        const select=field(k), opts=data.options[k]
        select.replaceChildren(new Option('Unassigned',''))
        for(const [key,label] of Object.entries(opts))select.add(new Option(label+' · '+key,key))
        if(m[k]&&!Object.hasOwn(opts,m[k]))select.add(new Option(m[k]+' · unavailable',m[k]))
        select.value=m[k]||''
      }
      for(const k of ['name','contact','priority','volume'])field(k).value=m[k]??({priority:'time-sensitive',volume:60}[k]??'')
      field('announce').checked=m.announce??true
      field('name').focus()
      const close=()=>{
        form.hidden=true
        list.hidden=$('addMember').hidden=false
        this.familySig=null
        this.drawFamily(this.latestFamily)
      }
      $('cancelMember').onclick=()=>{feedback('');close()}
      const save=async(action,member)=>{
        if(this.savingMember)return
        this.savingMember=true
        this.seq=(this.seq||0)+1
        const controls=[...form.querySelectorAll('button,input,select')]
        controls.forEach(el=>el.disabled=true)
        feedback('Saving…')
        try{
          const result=await this.api(action,{revision:data.revision,person:id,...member?{member}:{}})
          this.latestFamily=result.family
          close()
          feedback(member?'Member saved':'Member removed')
        }catch(e){feedback(e.message||'Could not save. Try again.',true)}
        finally{controls.forEach(el=>el.disabled=false);this.savingMember=false}
      }
      $('removeMember').onclick=()=>{if(confirm('Remove this member and stop their reminders? Their calendar and lists will remain.'))save('family_remove')}
      form.onsubmit=e=>{
        e.preventDefault()
        commit()
        const member=Object.fromEntries(new FormData(form))
        delete member.alias
        save('family_save',{...member,aliases,volume:Number(member.volume),announce:field('announce').checked})
      }
    }
    $('addMember').onclick=()=>open()
    for(const [id,m] of Object.entries(data.members)){
      const row=node('div',''), info=node('div',''), edit=node('button','Edit')
      row.className='line person'
      info.append(node('strong',m.name),node('small',m.aliases.join(' · ')),node('small',[data.options.area[m.area],m.phone?(data.options.phone[m.phone]||'Phone unavailable'):'No phone'].filter(Boolean).join(' · ')))
      edit.onclick=()=>open(id,m)
      row.append(info,edit)
      list.append(row)
    }
  }
  draw(data,force=false){
    this.drawFamily(data.family)
    const $=this.$
    if(force||!this.saved||(!this.edited&&this.saved.revision!==data.revision)){
      this.saved={revision:data.revision,vocabulary:data.vocabulary,fallback:data.fallback}
      this.reset()
    }
    $('tracking').checked=data.tracking
    const sig=JSON.stringify([data.tracking,data.history,data.rules,data.bindings])
    if(sig!==this.reviewSig){
      this.reviewSig=sig
      this.review(data)
    }
    for(const m of models){
      const t=data.timing[m]
      $(m).textContent=Number.isFinite(t)?(t>=1000?(t/1000).toFixed(2)+' s':Math.round(t)+' ms'):'—'
    }
  }
}
if(!customElements.get('cactus-pop-manager'))customElements.define('cactus-pop-manager',PopManager)
