<script setup>
import {ref,computed,watch,nextTick} from 'vue'
import {Download} from 'lucide-vue-next'
const exporting=ref(false), modal=ref(false), fmt=ref('txt'), filteredOnly=ref(false), receipt=ref('')
async function download(){
 exporting.value=true
 try{
  const result=await api.export(selected.value,fmt.value,filteredOnly.value?term.value:'')
  if(result){receipt.value='已导出 '+result.count.toLocaleString()+' 条 · '+result.path;modal.value=false}
 }catch(e){modal.value=false;error.value='导出失败 · '+e.message}
 finally{exporting.value=false}
}
import {MessagesSquare,Search,RefreshCw,FolderOpen,ArrowDownToLine,Archive,Users,ChevronLeft,ChevronRight,Square,CheckCheck,MessageCircle,Database,X,CalendarDays} from 'lucide-vue-next'
const sessions=ref([]), local=ref([]), selected=ref(''), query=ref(''), tab=ref(0), limit=ref(80)
const loading=ref(true), connected=ref(false), error=ref(''), status=ref({}), info=ref(null)
const term=ref(''), page=ref(0), scroll=ref(), list=ref()
const saved=computed(()=>new Set(local.value.map(s=>s.key)))
const all=computed(()=>{
 const map=new Map(sessions.value.map(s=>[s.key,s]))
 for(const s of local.value) if(!map.has(s.key))map.set(s.key,s)
 return [...map.values()]
})
const current=computed(()=>all.value.find(s=>s.key===selected.value))
const filtered=computed(()=>all.value.filter(s=>(!tab.value||(tab.value===1?s.group:saved.value.has(s.key)))&&
 (s.name+' '+(s.uid||'')).toLowerCase().includes(query.value.toLowerCase().trim())))
const running=computed(()=>all.value.find(s=>s.key===status.value.key))
const checked=ref([]), expanded=ref(false)
const pending=computed(()=>status.value.queue||[])
const tasks=computed(()=>[...new Set([status.value.key,...pending.value,...Object.keys(status.value.results||{})].filter(Boolean))])
const busy=k=>status.value.key===k||pending.value.includes(k)
const state=k=>status.value.key===k?status.value.text:pending.value.includes(k)?'候补 '+(1+pending.value.indexOf(k)):status.value.results?.[k]
const taskName=k=>all.value.find(s=>s.key===k)?.name||'会话'
const action=computed(()=>busy(selected.value)?state(selected.value):status.value.key?'加入候补':info.value?.count?'重新解析':'解析并保存')
const max=computed(()=>Math.max(1,...(info.value?.months||[]).map(x=>x[1])))
const tint=s=>['#d8ebe6','#f9e5ce','#dce7fb','#ebdef3','#f7ddd9'][parseInt(s.key[0],16)%5]
const avatar=s=>Array.from(s.name.trim())[0]||'友'
let api,serial=0,timer
function choose(s){selected.value=s.key;term.value='';page.value=0;info.value=null;read()}
async function read(){
 const id=++serial
 if(!selected.value)return
 try{
 const result=await api.read(selected.value,term.value,page.value)
 if(id===serial){info.value=result;await nextTick();if(scroll.value)scroll.value.scrollTop=0}
 }catch(e){error.value='无法读取本地记录，请检查消息文件'}
}
watch(term,()=>{page.value=0;clearTimeout(timer);timer=setTimeout(read,220)})
watch([query,tab],()=>{limit.value=80;list.value.scrollTop=0})
async function refresh(){
 loading.value=true;error.value=''
 try{
 local.value=await api.archives()
 if(!current.value&&local.value.length)choose(local.value[0])
 sessions.value=await api.connect();connected.value=true
 if(!current.value&&all.value.length)choose(all.value[0])
 }catch(e){connected.value=false;error.value='本地服务未连接，可查看已保存记录或点击刷新'}
 finally{loading.value=false}
}
let version=0, pollId=0
async function sync(keys=[selected.value]){
 try{status.value=await api.sync(keys);checked.value=[];expanded.value=true;poll(++pollId)}catch(e){error.value='启动失败，请刷新会话后重试'}
}
async function cancel(k){status.value=await api.cancel(k)}
async function poll(id){
 try{
 if(api){
 const s=await api.poll()
 if(id!==pollId)return
 status.value=s
 if(s.version!==version){
 local.value=await api.archives()
 if(s.results[selected.value] || saved.value.has(selected.value) && !info.value?.count)await read()
 version=s.version
 }
 }
 }catch(e){error.value='队列状态暂不可用'}
 if(id===pollId&&(status.value.key||pending.value.length))setTimeout(()=>poll(id),900)
}
function init(){if(api)return;api=window.pywebview.api;refresh()}
if(window.pywebview?.api)init();else window.addEventListener('pywebviewready',init)
</script>
<template>
<aside>
 <header><i class="logo"><MessagesSquare :size="23"/></i><b>拾语</b><span>EchoMemo</span>
 <button title="刷新会话" @click="refresh" :disabled="loading||status.key||pending.length"><RefreshCw :class="{spin:loading}"/></button></header>
 <label><Search/><input v-model="query" placeholder="搜索会话或微信号"><X v-if="query" @click="query=''"/></label>
 <nav><button v-for="(t,i) in ['全部会话','群聊','已保存']" :class="{on:tab===i}" @click="tab=i">{{t}}</button></nav>
 <div class="list" ref="list" @scroll="e=>{if(e.target.scrollTop+e.target.clientHeight>e.target.scrollHeight-140)limit+=80}">
  <div v-for="s in filtered.slice(0,limit)" :key="s.key" class="item" :class="{active:s.key===selected}" @click="choose(s)">
   <input type="checkbox" :aria-label="'选择 '+s.name" v-model="checked" :value="s.key" :disabled="!s.uid||busy(s.key)" @click.stop>
   <i :style="{background:tint(s)}">{{avatar(s)}}</i>
   <div><strong>{{s.name}}</strong><small><Users v-if="s.group" :size="13"/>{{s.uid?s.group?'群聊':'私聊':'本地存档'}}
   <em v-if="saved.has(s.key)"><CheckCheck :size="14"/>已保存</em></small></div>
   <time>{{status.key===s.key?'解析中':pending.includes(s.key)?state(s.key):s.date?.slice(0,5)}}</time>
  </div>
  <p v-if="!filtered.length">{{loading?'正在连接…':'没有匹配的会话'}}</p>
 </div>
 <footer v-if="checked.length"><button @click="checked=[]">清空</button><button class="primary" @click="sync([...checked])">加入解析队列 ({{checked.length}})</button></footer>
 <footer v-else><span><u :class="{online:connected}"></u>{{loading?'正在连接':connected?'本地服务在线':'离线模式'}}</span>
 <button @click="api.open_folder('')"><FolderOpen/>存储目录</button></footer>
 <small class="credit" title="感谢 waawei/chatlog_alpha 的作者和贡献者提供本地会话与历史消息接口">感谢 Chatlog Alpha 提供解析支持</small>
</aside>
<main>
 <div class="notice good" v-if="receipt"><span style="overflow-wrap:anywhere">{{receipt}}</span><X @click="receipt=''"/></div>
 <div class="overlay" v-if="modal" @click.self="!exporting&&(modal=false)">
  <section class="exporter" role="dialog" aria-label="导出聊天记录">
   <h1>导出聊天记录</h1><p>{{current.name}} · {{(filteredOnly?info.total:info.count).toLocaleString()}} 条</p>
   <div class="formats"><button v-for="(name,id) in {txt:'纯文本',csv:'电子表格',json:'结构化数据',html:'可搜索网页',md:'Markdown'}"
    :class="{active:fmt===id}" @click="fmt=id">{{id.toUpperCase()}} <small>{{name}}</small></button></div>
   <label v-if="term.trim()"><input type="checkbox" v-model="filteredOnly">仅导出匹配搜索的全部消息</label>
   <p>导出文件为明文，不包含图片和语音原件。</p>
   <footer><button :disabled="exporting" @click="modal=false">取消</button><button class="primary" :disabled="exporting||(filteredOnly&&!info.total)" @click="download">{{exporting?'正在导出…':'选择保存位置'}}</button></footer>
  </section>
 </div>
 <div class="notice" v-if="error">{{error}}<X @click="error=''"/></div>
 <div class="jobs" v-if="tasks.length">
 <div class="notice good"><button @click="expanded=!expanded">解析队列 · 候补 {{pending.length}}</button>
 <small>{{running?running.name.slice(0,9)+' · '+status.text:'本轮完成'}}</small>
 <button @click="expanded=!expanded">{{expanded?'收起':'展开'}}</button></div>
 <div v-if="expanded" class="tray">
 <div v-for="k in tasks" :key="k"><button @click="choose(all.find(s=>s.key===k)||current)">{{taskName(k).slice(0,16)}}</button>
 <small>{{state(k)}}</small><button v-if="busy(k)" @click="cancel(k)">{{pending.includes(k)?'移出候补':'停止'}}</button></div>
 </div></div>
 <template v-if="current">
 <section class="hero">
  <i :style="{background:tint(current)}">{{avatar(current)}}</i>
  <div><h1>{{current.name}}</h1><small>{{current.uid?current.group?'群聊':'个人会话':'本地存档'}} · {{info?.count?'已保存到本机':'尚未保存'}}</small></div>
  <button class="outline" v-if="info?.count" title="打开会话文件夹" @click="api.open_folder(selected)"><FolderOpen/></button>
  <button class="outline" v-if="info?.count" @click="filteredOnly=false;modal=true"><Download/>导出</button>
  <button class="primary" :disabled="!current.uid||busy(selected)" @click="sync()"><RefreshCw v-if="info?.count"/><ArrowDownToLine v-else/>{{action}}</button>
 </section>
 <template v-if="info?.count">
 <section class="stats">
  <div><small><MessageCircle/>消息总数</small><b>{{info.count.toLocaleString()}}</b> 条</div>
  <div><small><CalendarDays/>记录时间</small><strong>{{info.start}} <span>至</span> {{info.end}}</strong></div>
  <div class="bars"><small>月消息量</small><article><div v-for="[month,n] in info.months" :style="{height:Math.max(6,n/max*100)+'%'}" :title="month+' · '+n+' 条'"></div></article></div>
 </section>
 <section class="history">
  <div class="tools"><b>聊天记录</b><span>最新在前</span><label><Search/><input v-model="term" placeholder="搜索内容、发送人或日期"><X v-if="term" @click="term=''"/></label></div>
  <div class="rows" ref="scroll">
   <div class="msg" v-for="r in info.messages"><i>{{Array.from(r.sender||'?')[0]}}</i><div><small>{{r.sender}} <time>{{r.time}}</time></small><div class="bubble">{{r.content||'［'+r.type+'］'}}</div></div></div>
   <p v-if="!info.total">没有匹配的消息</p>
  </div>
  <footer>共 {{info.total.toLocaleString()}} 条<button :disabled="!page" @click="page--;read()"><ChevronLeft/></button>{{page+1}} / {{Math.max(1,Math.ceil(info.total/60))}}<button :disabled="(page+1)*60>=info.total" @click="page++;read()"><ChevronRight/></button></footer>
 </section>
 </template>
 <div class="empty" v-else><i><Archive :size="42"/></i><h2>{{info?'将这段对话保存到本机':'正在加载…'}}</h2>
 <p>解析完成后自动保存。需要更新时，请手动重新解析。</p><small><Database/>本地明文存储 · JSON 与 HTML</small>
 <button v-if="info" class="primary" :disabled="!current.uid||busy(selected)" @click="sync()"><ArrowDownToLine/>{{action}}</button></div>
 </template>
 <div class="empty" v-else><i><MessagesSquare :size="42"/></i><h2>{{loading?'正在加载会话':'选择一个会话'}}</h2><button class="primary" :disabled="loading" @click="refresh">刷新会话</button></div>
</main>
</template>

