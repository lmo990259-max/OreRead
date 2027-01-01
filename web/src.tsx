import React,{useState as state,useEffect as effect,useRef} from "react"
import {createRoot} from "react-dom/client"
import {Library,PanelLeft,FileText,ScanLine,Search,Calculator,ChartSpline,FlaskConical,Layers3,BookOpen,Plus,FolderOpen,Download,ArrowLeft,ArrowRight,ChevronLeft,ChevronRight,ChevronDown,Check,CheckCircle2,ShieldCheck,ArrowUpRight,Maximize2,Minus,RefreshCw,Table2,Scale,Target,FileSearch,Info,Database,Upload,LineChart,X,ClipboardList,Activity,Crosshair,FileDown,ArrowRightLeft,BookMarked,ZoomIn,ZoomOut,Microscope} from "lucide-react"
import "./style.css"
import {Knowledge,Workbook,displayConditions} from "./Knowledge"

type Obj=Record<string,any>
const hdr={"X-OreMind":"local"}
async function call(path:string, data?:any, png=false){
 const form=data instanceof FormData
 const r=await fetch('/api/'+path,{method:data===undefined?'GET':'POST',headers:form||!data?hdr:{...hdr,"Content-Type":"application/json"},body:form?data:JSON.stringify(data)})
 if(!r.ok){const d=await r.json().catch(()=>({}));throw Error(typeof d.detail=='string'?d.detail:'输入不完整或无法解析，请核实文件和数值。')}
 return png?URL.createObjectURL(await r.blob()):r.json()
}
function download(value:any,name='OreMind-review.json'){
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([typeof value=='string'?value:JSON.stringify(value,null,2)],{type:'application/octet-stream'}))
 a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2500)
}
const F=(v:any,d=2)=>v==null?'—':Number(v).toFixed(d)
const condition=(v:Obj)=>displayConditions(Object.fromEntries(Object.entries(v).filter(([k])=>k.startsWith('condition.')).map(([k,x])=>[k.slice(10),x])))
const tabs:any[]=[['文献复核',BookOpen],['证据检索',Search],['专业计算',Calculator],['图谱估读',ChartSpline],['公开评测',FlaskConical],['实验问答',BookMarked]]
const comments=['查阅原文、筛选同一条件下的产品，并独立核算回收率。','按原文关键词定位到具体文献和物理页。','使用明确单位和来源的实验数值，结果保留公式与适用条件。','用原图上的刻度、色值或标尺还原科研读数。','用随包的合成数据检查完整关系匹配，不读取私人评测样本。','从产品表中查找原报数值，并逐条核实来源与实验条件。']
function App(){
 const [docs,set]=state<any[]>([]),[doc,choose]=state<any>(null),[page,go]=state(1),[tab,nav]=state(0),[err,warn]=state(''),[busy,spin]=state(false),[collapsed,fold]=state(false)
 const ref=useRef<HTMLInputElement>(null)
 const [pinned,pin]=state(''),[seen,remember]=state(false)
 function open(d:any,p=1,row=''){if(!row)remember(false);choose(d);go(p);pin(row);nav(0);warn('');window.scrollTo(0,0)}
 function navigate(i:number){if(i===5)remember(true);nav(i);warn('');window.scrollTo(0,0)}
 async function reload(key=''){const a=await call('papers');set(a);if(a.length){if(key)open(a.find((v:any)=>v.id==key)||a[0]);else choose(a[0])}}
 effect(()=>{reload().catch(e=>warn(e.message))},[])
 async function upload(file?:File){
   spin(true);warn('')
   try{const f=new FormData();if(file)f.append('file',file)
   const r=await call(file?'papers':'sample',f);await reload(r.id)}
   catch(e:any){warn(e.message)}finally{spin(false)}
 }
 return <div className={'shell '+(collapsed?'collapse':'')}>
 <aside>
 <div className="brand"><div className="logo"><Layers3 size={28}/></div>OreMind</div>
 <label className="sideLabel">研究工具</label>
 {tabs.map(([s,I],i)=><button disabled={busy} className={'nav '+(tab===i?'selected':'')} key={i} onClick={()=>navigate(i)}><I/>{s}</button>)}
 <div className="line"/><label className="sideLabel">本地文献 <span>{docs.length}</span></label>
 <div className="doclist">{docs.map(d=><button disabled={busy} title={d.title} className={'doc '+(doc?.id==d.id&&tab===0?'now':'')} key={d.id} onClick={()=>open(d)}><FileText/><span>{d.name}</span></button>)}</div>
 <button className="loadsample" disabled={busy} onClick={()=>upload()}><FlaskConical/> 载入教学样例</button>
 <div className="local"><ShieldCheck/><div>本地工作区<small>OreMind 0.6.0 Beta 5</small></div></div>
 </aside>
 <main>
 <header><button className="plain" aria-label="侧栏" onClick={()=>fold(!collapsed)}><PanelLeft/></button><span>工作台</span><ChevronRight className="sep"/><b>{tabs[tab][0]}</b>
 <div className="spacer"/><span className="status"><i/> 本地运行</span>
 <button className="primary" disabled={busy} onClick={()=>ref.current?.click()}><Plus/>{busy?'建立索引…':'导入论文'}</button>
 <input ref={ref} type="file" hidden accept=".pdf" onChange={e=>{const file=e.target.files?.[0];if(file)upload(file);e.target.value=''}}/></header>
 <div className="main">
 {err&&<div className="warn">{err}<button className="plain" onClick={()=>warn('')}><X/></button></div>}
 {tab!==0&&<div className="titleBlock"><h1>{tabs[tab][0]}</h1><span>{comments[tab]}</span></div>}
 {tab===0&&(!doc?<div className="panel blank"><div className="emptyIcon"><BookMarked size={36}/></div><h1>从一篇论文开始</h1><p>导入文本型 PDF，在本机核对原表、实验条件和金属回收率。</p>
 <div className="row"><button className="primary" onClick={()=>ref.current?.click()}><Upload/>选择 PDF</button><button onClick={()=>upload()}>试用合成案例</button></div><small>文件和检索索引保存在本机资料目录。最多 40 MiB、400 页。</small></div>:
 <>
 {pinned&&<button className="plain accent back-to-query" onClick={()=>navigate(5)}><ArrowLeft/>返回实验问答</button>}
 <Reader key={doc.id+'-'+page+pinned} doc={doc} page={page} go={(n:number,target='')=>{pin(target);go(n)}} pinned={pinned}/>
 </>)}
 {tab===1&&<Find {...{docs,open}}/>}{tab===2&&<Calc/>}{tab===3&&<Vision/>}{tab===4&&<Bench/>}
 {seen&&<div hidden={tab!==5}><Knowledge docs={docs} current={doc} {...{open,call,download}}/></div>}
 </div></main></div>
}
function Reader({doc,page,go,pinned}:any){
 const [data,load]=state<any>(),[image,show]=state(''),[err,warn]=state(''),[kind,mode]=state(0),[picked,pick]=state(''),[highlight,light]=state(true),[zoom,scale]=state(100),[focus,focusOn]=state(!!pinned)
 const path='papers/'+doc.id+'/'+page
 effect(()=>{let active=true,img=''
  call(path).then(d=>active&&load(d)).catch(e=>active&&warn(e.message))
  call(path+'/preview',undefined,true).then(v=>{img=v;if(active)show(v);else URL.revokeObjectURL(v)}).catch(e=>active&&warn('原页预览不可用，仍可查看已提取的记录。'))
  return()=>{active=false;if(img)URL.revokeObjectURL(img)}
 },[])
 const groups:Obj={}
 for(const r of data?.records||[]){
   if(r.kind!=='product')continue
   const p=data.provenance[r.id],v=r.values,label=JSON.stringify([p.table,p.header?.row,v.element,Object.entries(v).filter(([k])=>k.startsWith('condition.')),v.basis,r.units.grade])
   if(!groups[label])groups[label]={items:[],label,element:v.element,group:condition(v),table:p.table,printed:p.printed_table,box:p.bbox}
   groups[label].items.push(r)
 }
 const gs=Object.values(groups)
 const headerTarget=pinned?.startsWith('header:')?Number(pinned.slice(7)):0
 const linked=headerTarget?gs.find(h=>h.table===headerTarget):pinned?gs.find(h=>h.items.some((item:Obj)=>item.id===pinned)):undefined
 const g=groups[picked]||linked||(pinned?undefined:gs[0])
 const tbl=data?.tables?.find((t:Obj)=>t.index===g?.table)||data?.tables?.[0]
 const box=g?.box||tbl?.bbox
 const selected=g&&!headerTarget&&Object.entries(data?.provenance[g.items[0].id]?.fields||{})
   .find(([k,v]:[string,any])=>k.startsWith("condition.")&&v?.bbox)?.[1] as any
 const band=selected?.bbox
 const first=g?.items[0].values
 const peers=g?gs.filter(h=>h.element===g.element&&h.table===g.table&&h.items[0].values.basis===first.basis&&h.items[0].values.product===first.product&&h.items[0].units.grade===g.items[0].units.grade):[]
 const [a,b,c,d]=box||[0,0,0,0]
 const pct=(x:number)=>x*100+'%'
 const stamp=doc.author.split(/,| and /)[0]
 const [target,to]=state(String(page))
 return <>
 <div className="paperhead"><div><h1 title={doc.title}>{doc.title}</h1>
 <div className="meta"><FileText/> {doc.name}<em/> {doc.total} 页 {stamp&&<><em/> {stamp} 等</>}<em/> <span className="mono">SHA256　{doc.id.slice(0,10)}</span></div></div>
 <div className="paper-actions"><button disabled={!data} onClick={()=>download(data,'evidence-p'+page+'.json')}><Download/>导出证据</button><Workbook id={doc.id} headers={hdr}/></div></div>
 {err&&<p className="warn">{err}</p>}
 <div className="split">
 <section className="panel preview"><div className="panelHead"><BookOpen/><b>原文</b>
 <div className="row paged"><button aria-label="上一页" className="plain" disabled={page<=1} onClick={()=>go(page-1)}><ChevronLeft/></button>
 <input aria-label="物理页码" value={target} onChange={e=>to(e.target.value)} onKeyDown={e=>{if(e.key=='Enter'&&+target>=1&&+target<=doc.total&&Number.isInteger(+target))go(+target)}}/> / {doc.total}
 <button aria-label="下一页" className="plain" disabled={page>=doc.total} onClick={()=>go(page+1)}><ChevronRight/></button></div>
 <div className="spacer"/><button aria-label="缩小" className="plain" onClick={()=>scale(Math.max(70,zoom-15))}><ZoomOut/></button><button className="plain" onClick={()=>{scale(100);focusOn(false)}}>{zoom}%</button>
 <button aria-label="放大" className="plain" onClick={()=>{focusOn(false);scale(Math.min(240,zoom+15))}}><ZoomIn/></button></div>
 <div className={'sheet '+(focus?'focused':'')}>
 {image&&data?<div className="page" style={{width:focus?'100%':zoom+'%',aspectRatio:focus?((c-a+18)/(d-b+20)).toString():'auto',overflow:focus?'hidden':'visible'}}>
 <img alt="PDF 原页预览" src={image} style={focus?{width:pct(data.width/(c-a+18)),left:pct(-(a-9)/(c-a+18)),top:pct(-(b-10)/(d-b+20)),position:'absolute'}:{}}/>
 {focus&&highlight&&band&&<div className="groupMark" style={{top:pct((band[1]-b+10)/(d-b+20)),height:pct((band[3]-band[1])/(d-b+20))}}/>}
 {box&&highlight&&!focus&&<div className="mark" style={{left:pct(a/data.width),top:pct(b/data.height),width:pct((c-a)/data.width),height:pct((d-b)/data.height)}}><span>表 {tbl?.printed_table||tbl?.index}</span></div>}</div>:<div className="hint">{err||'正在渲染原页…'}</div>}
 {focus&&tbl&&<div className="focusInfo"><div className="eyebrow">SOURCE　/　P. {page}</div><h3>{tbl.caption||'原表局部'}</h3>
 <p>图中为原页局部。复核时请同时核对表头单位、条件栏与给矿行。</p></div>}
 {focus&&peers.length>1&&<div className="trends"><b>{first.product} · {g.element} 原报回收率</b><small>点击试验组可切换</small>
 {peers.map(h=><button key={h.label} className={'trend '+(h===g?'cur':'')} onClick={()=>pick(h.label)}>
 <span>{h.group}</span><i><i style={{width:Math.min(100,Number(h.items[0].values.recovery_pct))+'%'}}/></i>
 <b>{h.items[0].values.recovery_pct}%</b></button>)}</div>}
 </div>
 <footer><span className="row"><span className="dotbox"/> {box?'原文定位 · 表 '+(tbl?.printed_table||tbl?.index):'PDF 物理页'}</span><div className="spacer"/>
 {box&&<><button className="plain" onClick={()=>light(!highlight)}>{highlight?'隐藏框选':'显示框选'}</button><button className="plain accent" onClick={()=>focusOn(!focus)}><ScanLine/>{focus?'显示整页':'聚焦原表'}</button></>}</footer>
 </section>
 <div className="right">
 <section className="panel evidence"><div className="tabrow">{['产品指标','其他证据','原始表格','正文'].map((v,i)=><button key={i} className={kind===i?'chosen':''} onClick={()=>mode(i)}>{v}</button>)}</div>
 {!data?<div className="hint">正在解析本页…</div>:kind===0?(!g?<div className="hint"><FileSearch/> 本页没有完整产品行。可切换其他证据、查看原表或翻页。{data.warnings.join(' ')}</div>:
 <><div className="picker"><span>表 {g.printed||g.table}</span>
 <select aria-label="试验组" value={g.label} onChange={e=>pick(e.target.value)}>{gs.filter(h=>h.element==g.element).map(h=><option key={h.label} value={h.label}>{h.group} {h.table!=g.table?' · 表 '+(h.printed||h.table):''}</option>)}</select>
 <div className="spacer"/><div className="elements">{Array.from(new Set(gs.map(h=>h.element))).map(el=><button key={el} className={g.element===el?'active':''} onClick={()=>pick((gs.find(h=>h.element===el&&g.group===h.group&&h.table===g.table)||gs.find(h=>h.element===el)).label)}>{el}</button>)}</div></div>
 <div className="scroll"><table><thead><tr><th>产品</th><th>产率 (%)</th><th>品位 ({g.items[0].units.grade})</th><th>回收率 (%)</th></tr></thead>
 <tbody>{g.items.map((r:Obj)=><tr className={r.id===pinned?"is-source":""} key={r.id} title={data.provenance[r.id].quote}><td>{r.values.product}<small>整理行 {data.provenance[r.id].row}</small></td><td>{r.values.yield_pct}</td><td>{r.values.grade}</td><td>{r.values.recovery_pct}</td></tr>)}</tbody></table></div>
 {tbl?.header_source&&<div className="note"><Info/> 这是续表，请核对上一页的表头和单位。
 <button className="plain accent" onClick={()=>go(tbl.header_source.page,'header:'+tbl.header_source.table)}>查看第 {tbl.header_source.page} 页表头</button></div>}
 <div className="note"><Info/> {g.items[0].values.basis==='unspecified'?'原文未明确回收率基准，请核实作业范围。':'请人工核对同组产品及给矿边界。'}</div></>):kind===1?<Other data={data}/>:kind===2?<Raw data={data}/>:<pre className="fulltext">{data.text||'本页无可读取文字。'}</pre>}
 </section>
 {kind===0&&g&&<Verify key={g.label} {...{g,path,page,tbl}}/>}
 </div></div></>
}
function Other({data}:any){
 const rows=data.records.filter((r:Obj)=>r.kind!=='product')
 return <div className="results">{rows.map((r:Obj)=><details key={r.id}><summary>{r.kind} · {data.provenance[r.id].quote||r.id}</summary><pre>{JSON.stringify({values:r.values,units:r.units,source:data.provenance[r.id],confidence:data.confidence[r.id]},null,2)}</pre></details>)}{!rows.length&&'本页无其他候选证据。'}{data.issues.map((i:Obj,k:number)=><p key={k}>{i.reason}</p>)}</div>
}
function Raw({data}:any){return <div className="results">{!data.tables.length&&'本页没有定位到表格。'}{data.tables.map((t:Obj)=><div key={t.index}><b>{t.caption||'表格 '+t.index}</b><div className="scroll"><table><tbody>{t.rows.map((r:any[],j:number)=><tr key={j}>{r.map((v,i)=><td key={i}>{v??'—'}</td>)}</tr>)}</tbody></table></div></div>)}</div>}
function Verify({g,path,page}:any){
 const [value,num]=state(''),[source,src]=state(''),[complete,tick]=state(false),[out,report]=state<any>(),[err,warn]=state(''),[pending,wait]=state(false)
 const unit=g.items[0].units.grade
 async function run(){
   report(null);warn('');wait(true)
   try{report(await call(path+'/verify',{ids:g.items.map((i:Obj)=>i.id),stage:g.group,analyte:g.element,value:Number(value),feed_text:value,unit,source,complete}))}
   catch(e:any){warn(e.message)}finally{wait(false)}
 }
 return <section className="panel check"><div className="panelHead"><Scale/><b>金属平衡复算</b><span className="pill">OreCalc</span><div className="spacer"/>{out&&<button className="plain accent" onClick={()=>download(out,'balance.json')}><Download/>导出</button>}</div>
 <div className="pad">
 <div className="formline"><label>给矿品位 ({unit})<input disabled={pending} aria-label="给矿品位" type="number" step="any" title="请保留原文小数位和末尾的零" placeholder="填写原值" value={value} onChange={e=>{num(e.target.value);report(null)}}/></label>
 <label>给矿依据<input disabled={pending} aria-label="给矿依据" placeholder={'第 '+page+' 页 · 表 '+(g.printed||g.table)+' 给矿行'} value={source} onChange={e=>{src(e.target.value);report(null)}}/></label>
 <button className="primary" onClick={run} disabled={pending||+value<=0||!source.trim()}><Calculator/>{pending?'复算中…':'复算'}</button></div>
 <label className="tick"><input type="checkbox" disabled={pending||g.items.length<2} checked={complete} onChange={e=>{tick(e.target.checked);report(null)}}/>已核对以上为全部互斥产品</label>
 {err&&<div className="warn">{err}</div>}
 {out?<div className="verifyout"><div className="compareHead"><b>{g.element} 回收率对比</b><span><i/>原报 <i/>复算</span></div>
 {out.result.products.map((p:Obj,i:number)=>{const v=+g.items[i].values.recovery_pct;return <div key={i} className="barrow"><b>{p.name}</b>
 <div className="bars"><i style={{width:Math.min(100,v)+'%'}}/><i style={{width:Math.min(100,p.recovery_pct)+'%'}}/></div>
 <div>{F(v)} <span>→</span> <b>{F(p.recovery_pct)}%</b></div>
 <span className="diff">{p.difference_pp>0?'+':''}{F(p.difference_pp)} pp</span></div>})}
 <div className="metricline">产率合计 <b>{F(out.result.sum_yield_pct)}%</b><em/> 金属闭合差 <b>{F(out.result.metal_gap_pp)} pp</b></div>
 {out.result.products.slice(0,1).map((p:Obj)=>p.rounding&&<div key={p.name} className={'bounds '+(p.rounding.compatible?'':'outside')}>
 {p.name} 舍入范围 {F(p.rounding.low_pct)}–{F(p.rounding.high_pct)}% · {p.rounding.compatible?'与原报相容':'超出范围，需复核'}</div>)}
 <details><summary>公式、代入与复核说明</summary><p>{out.formula}</p><p>舍入筛查按输入值显示末位各放宽半个单位，无法判断原始测量是否准确。请保留末尾的零。</p>{out.substitution.map((v:string,i:number)=><p key={i}>{v}</p>)}{out.warnings.map((v:string,i:number)=><p key={i}>{v}</p>)}</details></div>:<p className="subtle">复算会重新读取该页，仅核算上方当前组分与试验组。pp 表示百分点。</p>}
 </div></section>
}
function Find({docs,open}:any){
 const [q,query]=state(''),[hits,list]=state<any[]>([]),[did,done]=state(false),[err,warn]=state('')
 const [batch,select]=state<Obj[]>([]),[out,set]=state<Obj>(),[busy,spin]=state(false),[el,filter]=state('')
 const doc=(id:string)=>docs.find((d:Obj)=>d.id===id)
 const match=(h:Obj)=>(v:Obj)=>v.id===h.id&&v.page===h.page
 function toggle(h:Obj){set(undefined);select(batch.some(match(h))?batch.filter(v=>!match(h)(v)):[...batch,{id:h.id,page:h.page}])}
 async function run(){if(busy)return;spin(true);warn('');try{list(await call('search?q='+encodeURIComponent(q)));done(true)}catch(e:any){warn(e.message)}finally{spin(false)}}
 async function compare(){
  spin(true);warn('');filter('')
  try{set(await call('compare',batch))}catch(e:any){set(undefined);warn(e.message)}finally{spin(false)}
 }
 const elements=Array.from(new Set<string>(out?.pages.flatMap((p:Obj)=>p.products.map((r:Obj)=>r.values.element))))
 return <section className="panel pad wide"><div className="row"><Search/><input className="spacer" value={q} onChange={e=>{query(e.target.value);done(false)}} placeholder="输入文献中的原词，例如 Concentrate" onKeyDown={e=>e.key==='Enter'&&run()}/><button className="primary" disabled={busy} onClick={run}>检索</button></div>
 <p className="subtle">已索引 {docs.length} 篇文献 · 每次最多显示 80 页 · 可分次检索并勾选 2 至 4 页</p>{err&&<p className="warn">{err}</p>}
 {batch.length>0&&<><div className="row pool"><b>已选 {batch.length} 页</b><div className="spacer"/><button disabled={busy} onClick={()=>{select([]);set(undefined)}}>清空选择</button>
 <button disabled={busy||batch.length<2} onClick={compare} className="primary"><ArrowRightLeft/>对照产品</button></div>
 {batch.map((p,i)=><button disabled={busy} key={i} className="plain removePage" onClick={()=>toggle(p)}><X/>{doc(p.id)?.name} · 第 {p.page} 页</button>)}</>}
 {out&&<div className="compareSet">
 <div className="row"><select aria-label="对照组分" value={el} onChange={e=>filter(e.target.value)}><option value="">所有组分</option>{elements.map(v=><option key={v}>{v}</option>)}</select>
 <div className="spacer"/><button onClick={()=>download(out,'evidence-comparison.json')}><Download/>导出全部对照</button></div>
 <p className="note"><Info/>各页独立展示原报值。请先核对矿样、流程、试验条件和回收率基准，再判断可比性。</p>
 {out.pages.map((p:Obj,i:number)=>{
  const rows=p.products.filter((r:Obj)=>!el||r.values.element===el)
  return <article key={i}><button className="plain accent jump" onClick={()=>open(doc(p.id),p.page)}>{p.title} · 第 {p.page} 页 ↗</button>
   {!!p.warnings.length&&<p>{p.warnings.join(' ')}</p>}
   {!rows.length?<p className="subtle">{p.products.length?'该页没有所选组分。':'未识别完整产品，请打开原文核对。'}</p>:<div className="scroll"><table><thead><tr>{['表','条件','产品','组分','产率','品位','回收率','基准'].map(t=><th key={t}>{t}</th>)}</tr></thead>
   <tbody>{rows.map((r:Obj)=>{const v=r.values;return <tr key={r.id} title={r.locator.quote}><td>{r.locator.printed_table||'#'+r.locator.table}</td><td>{condition(v)}</td><td>{v.product}</td><td>{v.element}</td><td>{v.yield_pct}%</td><td>{v.grade} {r.units.grade}</td><td>{v.recovery_pct}%</td><td>{v.basis==='overall'?'全流程':v.basis==='stage'?'作业':'未注明'}</td></tr>})}</tbody></table></div>}
  </article>})}</div>}
 {did&&(!hits.length?'未找到匹配的页面。':hits.map(h=><div className="row" key={h.id+h.page}><input type="checkbox" aria-label={'选择 '+h.title+' 第 '+h.page+' 页'} checked={batch.some(match(h))} disabled={busy||(batch.length>=4&&!batch.some(match(h)))} onChange={()=>toggle(h)}/>
 <button className="hit" onClick={()=>open(doc(h.id),h.page)}><b>{h.title}</b>　<span>第 {h.page} 页 ↗</span><small>{h.excerpt}</small></button></div>))}</section>
}
const names:Obj={metal_balance:'多产品金属平衡',residue_leaching:'浸渣法浸出率',solution_decrease:'液相金属减少比例',cathode_recovery:'阴极实际回收率',current_efficiency:'法拉第电流效率',specific_energy:'单位金属电耗',check_oreread_row:'选矿记录复算'}
function Calc(){
 const [cases,set]=state<Obj>({}),[op,select]=state('metal_balance'),[input,edit]=state(''),[out,result]=state<any>(),[err,warn]=state('')
 effect(()=>{call('cases').then(x=>{set(x);edit(JSON.stringify(x.metal_balance,null,2))}).catch(e=>warn(e.message))},[])
 async function run(){try{warn('');const d=JSON.parse(input);result(await call('calc/'+op,d))}catch(e:any){warn(e.message)}}
 return <div className="split"><div className="panel pad"><div className="row"><select value={op} onChange={e=>{select(e.target.value);edit(JSON.stringify(cases[e.target.value],null,2));result(null)}}>{Object.keys(cases).map(k=><option value={k} key={k}>{names[k]}</option>)}</select><div className="spacer"/><button className="primary" onClick={run}>开始核算</button></div>
 <p className="subtle">可编辑的合成输入 · 请同时更新数值、单位和来源。</p><textarea spellCheck={false} value={input} onChange={e=>{edit(e.target.value);result(null)}}/></div>
 <section className="panel pad"><h2>核算记录</h2>{err&&<p className="warn">{err}</p>}{out?<><p>{out.formula}</p><pre>{JSON.stringify(out.result,null,2)}</pre><pre>{JSON.stringify(out.substitution,null,2)}</pre><p>{out.scope}</p>{out.warnings.join(' ')}<button onClick={()=>download(out)}>保存完整记录</button></>:<p className="hint">核算后将显示结果、依据与适用范围。</p>}</section></div>
}
function Bench(){
 const [data,set]=state<any>(),[err,warn]=state('')
 async function run(){try{set(await call("bench"))}catch(e:any){warn(e.message)}}
 effect(()=>{run()},[])
 return <div className="panel pad wide"><div className="row"><FlaskConical/><h2>OreBench · 产品关系精确匹配</h2><div className="spacer"/><button onClick={run}><RefreshCw/>再次评测</button></div>
 <p>仅计算公开教学样例。元素、产品、品位、产率、回收率、条件、单位与基准均一致才算命中。</p>{err}
 {data&&<><div className="stats">{['expected','predicted','hits','precision','recall','f1'].map((k,i)=><div key={k}>{['参考关系','提取关系','逐项命中','精确率','召回率','F1'][i]}<b>{i<3?data[k]:data[k]==null?'—':F(data[k]*100)+'%'}</b></div>)}</div>
 <p className="note"><Info/>合成回归结果不能用于估计真实论文准确率。此入口不接受外部路径、盲测答案或密钥。</p>
 <button onClick={()=>download(data,'synthetic-benchmark.json')}>下载汇总报告</button></>}</div>
}
const methodNames:Obj={digitize_curve:'曲线自动估读',calibrated_points:'手动点选',nyquist_trace:'Nyquist 阻抗',xrd_peaks:'XRD 候选峰',sem_lengths:'SEM 标尺测长'}
function Vision(){
 const [op,choose]=state('digitize_curve'),[file,select]=state<File>(),[url,show]=state(''),[pts,mark]=state<number[][]>([]),[color,pick]=state(''),[v,input]=state<Obj>({x0:0,x1:10,xu:'min',y0:0,y1:100,yu:'%',scale:10,unit:'um',n:21,tol:30,peak:10,sign:'-Im',ref:'',log:'线性'}),[err,warn]=state(''),[out,set]=state<any>(),[size,dims]=state([1,1])
 const sem=op==='sem_lengths',manual=op==='calibrated_points'
 function update(key:string,val:any){input({...v,[key]:val});set(null)}
 function field(key:string,label:string,options?:string[]){return <label>{label}{options?<select value={v[key]} onChange={e=>update(key,e.target.value)}>{options.map(o=><option key={o}>{o}</option>)}</select>:<input value={v[key]} onChange={e=>update(key,e.target.value)}/>}</label>}
 function click(e:React.MouseEvent<HTMLImageElement>){
  const im=e.currentTarget,rect=im.getBoundingClientRect()
  const pt=[Math.floor((e.clientX-rect.left)/rect.width*im.naturalWidth),Math.floor((e.clientY-rect.top)/rect.height*im.naturalHeight)]
  if(!sem&&!manual&&pts.length>=2){
    const c=document.createElement('canvas');c.width=c.height=1;const ctx=c.getContext('2d')!
    ctx.drawImage(im,pt[0],pt[1],1,1,0,0,1,1)
    pick('#'+Array.from(ctx.getImageData(0,0,1,1).data.slice(0,3)).map(n=>n.toString(16).padStart(2,'0')).join(''))
    mark([...pts.slice(0,2),pt])
  }else mark([...pts,pt])
  set(null)
 }
 async function run(){
   if(!file||pts.length<3){warn('请先打开图像并点选。');return}
   let a:Obj={source:file.name}
   if(sem){a.scale=pts.slice(0,2);a.segments=pts.slice(2).filter((_,i)=>i%2==0).map((p,i)=>pts.slice(2+i*2,4+i*2));a.unit=v.unit;a.length=+v.scale}
   else{
    const axis=(k:string)=>({start:+v[k+'0'],end:+v[k+'1'],unit:v[k+'u'],log:v.log==='双对数'||v.log===(k=='x'?'横轴对数':'纵轴对数')})
    Object.assign(a,{left:pts[0][0],bottom:pts[0][1],right:pts[1][0],top:pts[1][1],x:axis('x'),y:axis('y'),reference:v.ref||null})
    if(manual)a.points=pts.slice(2)
    else Object.assign(a,{color,tolerance:+v.tol,samples:+v.n})
    if(op==='nyquist_trace')a.ordinate=v.sign
    if(op==='xrd_peaks')a.min_prominence=+v.peak
   }
   const body=new FormData();body.set('file',file);body.set('params',JSON.stringify(a))
   try{warn('');set(await call('vision/'+op,body))}catch(e:any){warn(e.message)}
 }
 const rows=out?.result?.points||out?.result?.peaks||out?.result?.segments||[]
 return <div className="split"><div className="panel pad">
 <input type="file" accept=".png,.jpg,.jpeg" onChange={e=>{const f=e.target.files?.[0];if(f){URL.revokeObjectURL(url);show(URL.createObjectURL(f));select(f);mark([]);set(null)}}}/>
 <p className="subtle">{sem?'先点标尺两端，再依次点测量线段的两个端点。':'先点坐标框左下、右上。'+(manual?'再按顺序点选数据。':'再点目标曲线，避开交叉点。')}</p>
 {url?<div className="imgBox"><img src={url} onClick={click} onLoad={e=>dims([e.currentTarget.naturalWidth,e.currentTarget.naturalHeight])}/>
 {pts.map(([x,y],i)=><i key={i} style={{left:x/size[0]*100+'%',top:y/size[1]*100+'%'}}/>)}{rows.map((p:Obj,i:number)=>p.py!=null&&<i className="readDot" key={'r'+i} style={{left:p.px/size[0]*100+'%',top:p.py/size[1]*100+'%'}}/>)}</div>:<div className="hint"><Microscope/> 请选择单帧 PNG 或 JPEG 图像。</div>}
 <div className="row"><small>已选 {pts.length} 点 {color}</small><button onClick={()=>{mark(pts.slice(0,-1));set(null)}}>撤销一点</button><button onClick={()=>{mark([]);set(null)}}>清空</button></div>
 </div><div className="panel pad"><select value={op} onChange={e=>{const k=e.target.value;choose(k);set(null);mark([]);input({...v,...(k=='nyquist_trace'?{xu:'ohm',yu:'ohm'}:k=='xrd_peaks'?{xu:'2theta_deg',yu:'a.u.'}:{xu:'min',yu:'%'})})}}>{Object.keys(methodNames).map(k=><option key={k} value={k}>{methodNames[k]}</option>)}</select>
 <div className="fields">{sem?<>{field('scale','标尺长度')}{field('unit','单位',['um','nm','mm'])}</>:<>
 {field('x0','横轴左值')}{field('x1','横轴右值')}{field('xu','横轴单位')}{field('y0','纵轴底值')}{field('y1','纵轴顶值')}{field('yu','纵轴单位')}{field('log','刻度',['线性','横轴对数','纵轴对数','双对数'])}{field('ref','参比（如有）')}
 {!manual&&<>{field('n','采样列数')}{field('tol','颜色容差')}</>}{op==='nyquist_trace'&&field('sign','虚部符号',['-Im','Im'])}{op==='xrd_peaks'&&field('peak','峰最小落差')}</>}</div>
 <button className="primary" onClick={run}>开始估读</button>
 {err&&<p className="warn">{err}</p>}{out&&<><p>{out.warnings.join(' ')}</p><button onClick={()=>download(out,'readings.json')}>导出读数 · {rows.length} 条</button><pre>{JSON.stringify(rows,null,2)}</pre></>}</div></div>
}
createRoot(document.getElementById("root")!).render(<App/>)
