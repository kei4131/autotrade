'use strict';
(()=>{
const $=id=>document.getElementById(id),view=$('lab'),pages=['账户总览','实时模拟','历史训练','经验库管理','交易统计','对照实验','模型与系统设置'];
let tab=0,state,library='',account='',timer,page=0,tradePage=0,serial=0;
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const f=(x,n=2)=>x==null?'—':Number(x).toLocaleString('zh-CN',{maximumFractionDigits:n,minimumFractionDigits:n});
const date=t=>t?new Date(t*1000).toISOString().slice(0,19).replace('T',' '):'—';
const pct=x=>x==null?'—':f(x*100)+'%';
const val=id=>$(id).value;
const btn=(a,title,css='',id='')=>'<button data-action="'+a+'" class="'+css+'" data-id="'+esc(id)+'">'+title+'</button>';
const field=(id,label,v='',type='text')=>'<label>'+label+'<input id="'+id+'" type="'+type+'" value="'+esc(v)+'"></label>';
const tick=(id,label,v)=>'<label><input id="'+id+'" type="checkbox" '+(v?'checked':'')+'>'+label+'</label>';
const options=(rows,selected)=>rows.map(([id,name])=>'<option value="'+esc(id)+'" '+(id===selected?'selected':'')+'>'+esc(name)+'</option>').join('');
const select=(id,label,rows,v)=>'<label>'+label+'<select id="'+id+'">'+options(rows,v)+'</select></label>';
const table=(head,rows)=>rows.length?'<div class="scroll"><table><thead><tr>'+head.split('|').map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>':'<div class="empty2">暂无记录</div>';
const detail=(s,data)=>'<details><summary>'+s+'</summary><pre>'+esc(JSON.stringify(data,null,2))+'</pre></details>';
const metrics=rows=>'<div class="metrics">'+rows.map(([l,x])=>'<div><small>'+l+'</small><strong>'+x+'</strong></div>').join('')+'</div>';
const libs=()=>state.libraries.map(m=>[m.id,m.name+(m.owner?' · 实验快照':'')]);
const jobs=()=>state.jobs.filter(j=>(j.groups.length===3)===(tab===5));
function flash(t){$('flash').textContent=t;$('flash').hidden=false;clearTimeout(timer);timer=setTimeout(()=>$('flash').hidden=true,4800)}
async function api(a,b={}){
 const r=await fetch('/api/lab/'+a,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)});
 const j=await r.json();if(!j.ok)throw Error(j.error||'操作未完成');return j.data;
}
async function home(){
 if(!$('homeMeter'))return;
 const h=await api('home'),u=h.usage;
 if(!$('homeMeter'))return;
 $('homeMeter').innerHTML='<b>前瞻 · '+esc(h.phase.phase)+'</b><span>'+esc(h.phase.reason||'监测中')+'</span><span>经验 '+h.cards+' 张</span><span>本次前瞻与测试 '+u.calls+' 次 · '+(u.input+u.output)+' tokens · '+((state.model.input_price||state.model.output_price)?'估费 '+f(u.cost,5):'未设单价')+'</span><span>历史任务 '+(h.active?'运行中':'空闲')+'</span>';
}
function status(s){
 const d=s.trade;
 const el=$('phasebar');
 if(el.childElementCount!==4)el.innerHTML='<b></b><span></span><small></small><small></small>';
 const values=[s.phase+' · '+s.seconds+' 秒',s.reason||'监测中','上次模型成功 UTC '+date(s.success),'最近一局 '+(d?d.outcome+' '+f(d.R)+' R':'—')];
 values.forEach((v,i)=>{if(el.children[i].textContent!==v)el.children[i].textContent=v});
 el.children[1].title=s.reason||'';
}
function nav(){
 $('labnav').innerHTML='<strong>AutoTrade</strong>'+pages.map((x,i)=>btn('tab',x,i===tab?'on':'',i)).join('')+'<small>● 纯模拟</small>';
}
async function go(n){
 tab=Number(n);nav();const version=++serial;
 $('liveOps').hidden=tab!==1;
 view.hidden=[1,6].includes(tab);
 if(view.hidden){
   $('main').classList.remove('no-side');
   document.querySelector('[data-tab="'+(tab===6?'settings':'decision')+'"]').click();
   return;
 }
 view.innerHTML='<p>正在读取本地记录…</p>';view.scrollTop=0;
 state=await api('status');if(version!==serial)return;
 const h='<h1>'+pages[tab]+'</h1>'+(tab===0?'<div id="homeMeter" class="wrap"></div>':'');
 if(tab===3){view.innerHTML=h+libraryPage();await browse()}
 else if(tab===2||tab===5){view.innerHTML=h+training();estimate();progress()}
 else{view.innerHTML=h+dashboard();await balances();await home()}
}
const funds=()=>field('capital','虚拟初始资金',10000,'number')+field('rate','单边手续费 · bp',10,'number')+field('slippage','单边滑点 · bp',2,'number');
const getFunds=()=>({initial:val('capital'),fee:val('rate'),slip:val('slippage')});
function dashboard(){
 const acc=state.accounts.map(m=>[m.id,m.name+(m.id===state.active?' · 当前前瞻':'')]);
 for(const j of state.jobs)for(const g of j.groups)acc.push([j.id+':'+g.mode,j.name+' · '+g.mode+' · '+j.id.slice(0,5)]);
 if(!acc.some(r=>r[0]===account))account=state.active;
 const current=state.accounts.find(m=>m.id===state.active);
 return '<div class="wrap"><select id="acc">'+options(acc,account)+'</select>'+btn('refresh','刷新数据')+'</div><div id="balance"></div>'+
 (tab===4?'':'<article><h2>前瞻账户</h2><p>当前使用 '+esc(current.name)+' · '+esc(state.libraries.find(m=>m.id===current.library)?.name)+'。切换在下次启动生效，旧账户与活动局单独保留。</p>'+
 table('名称|经验库|状态|操作',state.accounts.map(m=>[esc(m.name),esc(state.libraries.find(l=>l.id===m.library)?.name),m.id===state.active?'运行目录':m.id===state.next?'下次启用':'未启用',btn('activate','下次启动使用','',m.id)]))+
 '<details><summary>＋ 新建独立前瞻账户</summary><div class="fields">'+field('accountName','账户名')+select('accountLib','绑定一个已有库',state.libraries.filter(m=>!m.owner).map(m=>[m.id,m.name]),current.library)+funds()+'</div><p>需要隔离经验时，请先到经验库管理新建空库。同一个库会共享经验。</p>'+btn('accountCreate','创建账户','primary')+'</details></article>');
}
function curve(points){
 const values=points.map(p=>p[1]);if(!values.length)return '';
 let lo=Infinity,hi=-Infinity;for(const x of values){lo=Math.min(lo,x);hi=Math.max(hi,x)}
 const d=values.map((v,i)=>(i?'L':'M')+((i/(values.length-1||1))*1000).toFixed(2)+' '+(hi===lo?100:190-180*(v-lo)/(hi-lo)).toFixed(2)).join(' ');
 return '<article><h2>连续净值 · 按记账顺序</h2><small>最高 '+f(hi)+'　最低 '+f(lo)+'　共 '+values.length+' 点</small><svg viewBox="0 0 1000 200" preserveAspectRatio="none"><defs><linearGradient id="navfill" x2="0" y2="1"><stop stop-color="#38bdf8" stop-opacity=".25"/><stop offset="1" stop-color="#38bdf8" stop-opacity=".01"/></linearGradient></defs><path d="M0 50H1000M0 100H1000M0 150H1000" stroke="#203345"/><path d="'+d+' L1000 200H0Z" fill="url(#navfill)"/><path d="'+d+'" stroke="#5eead4" fill="none" stroke-width="2.5"/></svg><small>第一条为初始资金。策略暂停时净值不盯市。</small></article>'
}
const actions={hold:'观望',place_stop:'止损挂单',place_limit:'限价挂单',cancel:'撤单',modify:'修改',filled:'成交',auto_exit:'出场'};
async function balances(){
 const id=val('acc');account=id;
 const d=await api('account',{id});if(!$('balance')||account!==id)return;
 if(d.empty){$('balance').innerHTML='<article>尚未建账。前瞻主账户请在模型与系统设置底部锁定资金，历史账户在训练开始后创建。</article>';return}
 const s=d.state,c=d.cfg,a=s.stats||{},eq=Number(s.equity),gross=Number(s.gross),size=Number(s.qty);
 const pos=size?esc(a.market?.[1])+' '+(size>0?'多':'空')+' '+f(Math.abs(size),6):'空仓';
 const rows=d.history.slice(tradePage*50,tradePage*50+50);
 const today=new Date();today.setHours(0,0,0,0);
 const base=d.points.filter(p=>p[0]<today.getTime()).at(-1)?.[1]??Number(c.initial);
 const h=metrics([['总资产',f(eq)],['今日盈亏 · 本地',id.includes(':')?'—':f(eq-base)],['累计收益率',pct(eq/c.initial-1)],['净收益',f(s.net)],['最大回撤',pct(s.max_dd)],['已平局数',a.n||0],['胜率',pct(d.win)],['盈亏比',f(d.ratio)],['原始平均 R',d.rvals.length?f(d.rvals.reduce((x,y)=>x+y,0)/d.rvals.length):'—']]);
 const b=metrics([['初始资金',f(c.initial)],['可用余额¹',f(eq-gross)],['虚拟持仓',pos],['仓位比例',eq>0?pct(gross/eq):'—'],['模拟杠杆', '1 ×'],['占用保证金¹',f(gross)],['已实现毛盈亏',f(s.realized)],['未实现盈亏',f(s.unrealized)],['手续费',f(s.fees,4)],['滑点成本',f(s.slippage,4)],['资金费支付',f(s.funding,4)],['资金费待核',a.missing||0]]);
 $('balance').innerHTML=h+(tab===0?b+'<p>¹ 按 1 倍名义价值计算保证金，可用余额为总资产减占用。滑点已计入成交价。每笔按可用模型的固定 10% 名义规则记账，无真实杠杆。</p>':'')+curve(d.points)+
 '<article><h2>完整交易与信号记录 · UTC</h2>'+table('时间|品种|局号|动作 / 结果|成交量 @ 价格|原 R|独立净损益|净值|数据',rows.map(r=>[date(r.at/1000),esc(r.market?.[1]),esc(r.episode),esc(actions[r.action]||r.note||'结算'),r.legs.filter(x=>x.leg).map(x=>f(x.qty,6)+' @ '+f(x.price,6)).join('<br>')||'—',f(r.R),f(r.legs.find(x=>'trade_net'in x)?.trade_net),f(r.equity),detail('展开',r)]))+
 '<div class="wrap">'+btn('prevTrade','上一页')+btn('nextTrade','下一页','',''+d.history.length)+' 共 '+d.history.length+' 条 · 第 '+(tradePage+1)+' 页</div></article>';
}
function libraryPage(){
 if(!state.libraries.some(x=>x.id===library))library=state.accounts.find(a=>a.id===state.active).library;
 const m=state.libraries.find(x=>x.id===library);
 return '<div class="wrap"><select id="lib">'+options(libs(),library)+'</select>'+btn('new','＋ 空库','primary')+btn('clone','复制为独立库')+btn('export','导出 JSON')+btn('backup','本地备份')+'</div>'+
 '<article><h2>'+esc(m.name)+'</h2><p>'+esc(m.origin)+' · '+esc(library)+' · '+(m.owner?'本库归属历史任务，标志已锁定。要在前瞻中启用，请先复制。':'前瞻可用，修改当前库时请先暂停 AI。')+'</p><div class="wrap">'+tick('seed','公开种子知识',m.seed)+tick('retrieve','经验检索',m.retrieve)+tick('learn','经验学习',m.learn)+tick('frozen','冻结内容',m.frozen)+
 (m.owner?'':btn('flags','保存开关','primary')+btn('use','绑定当前前瞻账户'))+'</div><small>冻结时不写卡、不压缩。检索关闭时不向模型提供案例。开关互相独立。</small></article>'+
 '<div class="cols"><div><article><h2>分类统计</h2><div id="counts"></div></article>'+
 '<article><h2>导入与恢复</h2><p>仅使用可信的 C2 导出文件。恢复和导入都会创建新库，不覆盖旧记录。</p><input id="load" type="file" accept=".json">'+btn('import','导入为新库')+
 (state.backups.length?'<div class="wrap"><select id="backupId">'+options(state.backups.map(x=>[x.id,x.name+' '+date(x.time)]))+'</select>'+btn('restore','恢复副本')+'</div>':'')+'</article></div>'+
 '<article><h2>经验卡浏览</h2><div class="fields">'+field('q','搜索理由、品种或编号')+select('cycle','市场周期',[['','全部'],...state.cycles.map(c=>[c,c])],'')+'</div><div class="wrap">'+tick('archive','查看归档',false)+btn('find','查询','primary')+'</div><div id="cardlist"></div></article></div><article><h2>检索、学习及压缩记录</h2><div id="events"></div></article>'
}
async function browse(){
 const id=library,r=await api('browse',{id,q:val('q'),cycle:val('cycle'),archive:$('archive').checked,page});
 if(!$('events')||library!==id)return;
 $('counts').innerHTML=table('周期|总数|正向|负向',r.counts.map(x=>[esc(x.cycle),x.total,x.wins,x.losses]));
 $('cardlist').innerHTML=r.cards.map(x=>detail(esc(x.symbol)+' · '+esc(x.cycle)+' · '+esc(x.origin)+' · '+f(x.result?.R)+' R　'+date(x.meta.end_time),x)).join('')+
 '<div class="wrap">'+btn('prev','上一页')+btn('next','下一页','',r.matches)+' 第 '+(page+1)+' 页 · 匹配 '+r.matches+' / '+r.count+'</div>';
 $('events').innerHTML=r.events.map(e=>detail(date(e.at)+'　'+esc(({retrieve:'检索',add:'学习',compress:'压缩',flags:'设置'})[e.action]||e.action)+'　'+esc(e.source)+'　'+(e.ids?.length??'')+' 张',e)).join('')+r.log.map(e=>detail('归档 · '+esc(e.cycle)+' · '+(e.dropped?.length||0)+' 张',e)).join('')||'<p>暂无记录</p>'
}
function training(){
 const cmp=tab===5,day=n=>new Date(Date.now()-n*86400000).toISOString().slice(0,10);
 const m=state.model;
 return '<div class="cols"><article><h2>'+(cmp?'共同条件':'历史任务')+'</h2><p>'+(cmp?'A 不检索也不学习，B 使用冻结库，C 持续学习。使用相同数据和起点，各组独立推进。':'通过历史模拟局生成经验卡，不训练模型权重。')+'</p><div class="fields">'+
 field('name','任务名',(cmp?'三组对照':'历史训练')+' '+day(0))+field('symbol','交易品种','BTCUSDT')+select('source','行情源',[['binance_spot','币安现货'],['binance','币安永续']])+
 select('interval','K 线周期',['1m','5m','15m','30m','1h','4h'].map(x=>[x,x]),'15m')+
 field('start','开始日 UTC',day(8),'date')+field('end','截至日 UTC（不含）',day(1),'date')+
 field('count','每组局数上限',3,'number')+select('initialLib','初始库快照',[['','空库'],...libs()])+
 (cmp?['A','B','C']:['T']).map(k=>field('model'+k,(cmp?k+' 组':'')+'模型名',m.model)).join('')+
 funds()+field('calls','任务总调用上限',100,'number')+field('money','任务估费上限 · 0 不限',0,'number')+
 '</div><div class="wrap">'+tick('trainSeed','使用公开种子',true)+(cmp?'':tick('trainRetrieve','检索',true)+tick('trainLearn','学习',true))+'</div>'+
 '<div id="estimate"></div><p>仅使用已保存的同一供应商。测试前检查单价、预算和模型权限。上限跨组共享，不能替代供应商硬限额。历史任务与前瞻调用分别计费。</p>'+
 btn('start',cmp?'启动三组历史对照':'启动历史训练','primary')+'</article><div><article><h2>任务进度与结果</h2><div id="jobs"></div></article></div></div>'
}
function estimate(){
 const n=+val('count')*(tab===5?3:1),m=state.model;
 const low=n*2,high=n*30;
 const price=(8000*m.input_price+500*m.output_price)/1e6;
 $('estimate').innerHTML='<p><b>规划估算</b>　'+low+'–'+high+' 次请求 · '+f(low*8500/1000,1)+'–'+f(high*8500/1000,1)+' 千 token<br>'+
 (m.input_price&&m.output_price?'费用约 '+f(low*price,4)+'–'+f(high*price,4)+'（按设置币种）':'尚无完整单价，无法估费')+
 '。示例按每局 2–30 次、每次 8000 入 / 500 出，未截断预算。实际可能超出，受上下文、重试与压缩影响。</p>'
}
function progress(){
 if(!$('jobs'))return;
 const opened=[...document.querySelectorAll('#jobs details[open]')].map(x=>x.id);
 $('jobs').innerHTML=jobs().map(j=>{
  const total=j.groups.reduce((a,g)=>a+g.n,0),max=j.count*j.groups.length;
  return '<div class="wrap"><b>'+esc(j.name)+'</b>'+esc(j.symbol)+' · '+esc(j.interval)+' · '+esc(j.status)+'</div>'+
   '<progress value="'+total+'" max="'+max+'"></progress><p>'+total+' / '+max+' 局 · 当前组 '+esc(j.group||'—')+' · 行情 UTC '+date(j.bar)+'<br>请求 '+j.calls+'/'+j.cap+' · '+j.tokens+' tokens · 估费 '+f(j.cost,5)+' · 未核预留 '+f(j.reserved,5)+'<br>'+esc(j.error)+'</p>'+
   table('组|模型|局数|已平|净收益|胜率|回撤|明细',j.groups.map(g=>[g.mode,esc(g.model),g.n,g.summary?.stats.n??'—',f(g.summary?.net),f(g.summary?.win_pct)+'%',pct(g.summary?.max_dd),btn('see','账本','',j.id+':'+g.mode)]))+
   '<div class="wrap">'+(j.active?btn('pause','暂停','',j.id):!['已完成','已中止','数据用尽'].includes(j.status)?btn('resume','继续','',j.id):'')+
   (!['已完成','已中止','数据用尽'].includes(j.status)?btn('abort','中止','danger',j.id):'')+'</div>'+
   '<details id="j'+j.id+'"><summary>展开各局结果及参数</summary>'+
   j.groups.map(g=>'<p>'+g.mode+' · '+esc(g.library)+' · 已推进至 '+date(g.cursor)+'</p>'+table('结束 UTC|结果|原 R|新增卡',g.results.map(r=>[date(r.end),esc(r.outcome),f(r.R),r.cards]))).join('')+
   '<pre>'+esc(JSON.stringify({id:j.id,start:date(j.start),end:date(j.end),source:j.source,hash:j.hash,params:j.params,rules:j.rules,initial:j.funds},null,2))+'</pre></details><br>'
 }).join('')||'<div class="empty2">暂无任务。设置模型后可开始。</div>';
 opened.forEach(id=>{if($(id))$(id).open=true})
}
async function act(a,id){
 if(a==='run'){status(await api('live',{cmd:id}));return}
 if(a==='tab')return go(id);
 if(a==='see'){account=id;tradePage=0;return go(4)}
 if(a==='refresh')return go(tab);
 if(['nextTrade','prevTrade'].includes(a)){tradePage=a==='prevTrade'?Math.max(0,tradePage-1):(tradePage+1)*50<+id?tradePage+1:tradePage;return balances()}
 if(a==='accountCreate'){const d=await api('new_account',{...getFunds(),name:val('accountName'),library:val('accountLib')});account=d.id}
 if(a==='activate'){await api('activate',{id});flash('停止并重启软件后生效')}
 if(['prev','next','find'].includes(a)){
    page=a==='find'?0:a==='prev'?Math.max(0,page-1):(page+1)*25<+id?page+1:page;
    return browse()
 }
 if(a==='export'){
   const data=await api('export',{id:library});
   const link=document.createElement('a');link.href=URL.createObjectURL(new Blob([JSON.stringify(data)],{type:'application/json'}));
   link.download='C2-'+library+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),10000);return
 }
 if(['new','clone','import','restore'].includes(a)){
   const name=prompt('新经验库名称');if(!name)return;
   const body={id:a==='restore'?val('backupId'):library,name};
   if(a==='import'){const file=$('load').files[0];if(!file)throw Error('请先选择 JSON 文件');body.data=JSON.parse(await file.text())}
   library=(await api(a,body)).id;page=0;
 }
 if(['flags','backup','use'].includes(a)){
   await api(a,{id:library,...Object.fromEntries(['learn','retrieve','frozen','seed'].map(k=>[k,$(k).checked]))});flash('已保存')
 }
 if(a==='start'){
   const cmp=tab===5;
   const b={...Object.fromEntries(['name','symbol','source','interval','start','end','calls','money','count'].map(k=>[k,val(k)])),
      ...getFunds(),compare:cmp,models:Object.fromEntries((cmp?['A','B','C']:['T']).map(k=>[k,val('model'+k)])),
      library:val('initialLib'),seed:$('trainSeed').checked,retrieve:cmp||$('trainRetrieve').checked,learn:cmp||$('trainLearn').checked};
   if(!confirm('将下载公开行情并调用所选模型，可能计费。确认启动？'))return;
   await api('start',b)
 }
 if(['resume','pause','abort'].includes(a)){
    if(a==='abort'&&!confirm('中止后不可继续，保留已完成记录。确认？'))return;
    await api('control',{id,cmd:{resume:'继续',pause:'暂停',abort:'中止'}[a]})
 }
 if([2,5].includes(tab)){state=await api('status');progress();return}
 return go(tab);
}
document.addEventListener('click',async e=>{
 const b=e.target.closest('button[data-action]');if(!b||!b.closest('#lab,#labnav,#liveOps'))return;
 b.disabled=true;try{await act(b.dataset.action,b.dataset.id)}catch(e){flash(e.message)}finally{b.disabled=false}
});
view.onchange=e=>{
 if(e.target.id==='lib'){library=val('lib');page=0;go(3).catch(e=>flash(e.message))}
 if(e.target.id==='acc'){tradePage=0;balances().catch(e=>flash(e.message))}
};
view.oninput=()=>{if($('estimate'))estimate()};
let polling=false,round=0;
async function poll(){
 if(polling)return;
 polling=true;
 try{
   status(await api('progress'));
   if([2,5].includes(tab)&&$('jobs')){state=await api('status');progress()}
   if(tab===0)await home();
   if(tab===0&&$('acc')&&++round%5===0&&!document.querySelector('#balance details[open]'))await balances()
 }catch(e){$('phasebar').textContent='等待服务连接 · '+e.message}finally{polling=false}
}
$('liveOps').innerHTML='<span>前瞻 AI</span>'+['开始','暂停','继续','停止'].map(x=>btn('run',x,'',x)).join('');
go(0).catch(e=>flash(e.message));poll();setInterval(poll,1800);
})();
