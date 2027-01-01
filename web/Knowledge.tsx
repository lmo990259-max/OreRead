import React,{useState} from "react"
import {ArrowUpRight, BookOpen, ChevronLeft, ChevronRight, Download, FileSpreadsheet, ListFilter, Search} from "lucide-react"

type Doc={id:string,name:string,total:number,title:string}
type Args={docs:Doc[],current?:Doc,open:(doc:Doc,page:number,row:string)=>void,call:(path:string,data:any)=>Promise<any>,download:(d:any,n:string)=>void}
const basis:Record<string,string>={unspecified:'未注明',stage:'作业',overall:'全流程'}
const metrics:Record<string,string>={recovery_pct:'回收率',grade:'品位',yield_pct:'产率'}
const empty={element:'',product:'',condition:'',metric:'',basis:''}

export function displayConditions(c:Record<string,string>){
 return Object.entries(c).map(([key,value])=>{
  if(/^(condition|conditions|条件|试验条件)$/i.test(key))return value
  const label=key.replace(/^(Rougher|Scavenger|Cleaner|Cleaning|Roughing|Scavenging)(?=[A-Z])/i,'$1 ')
   .replace(/([A-Z0-9])(dose|dosage)\b/g,'$1 $2').replace(/([A-Za-z])(\()/g,'$1 $2')
  return label+' = '+value
 }).join(' · ')||'未注明'
}

export function Workbook({id,headers}:{id:string,headers:Record<string,string>}){
 const [progress,set]=useState(false),[error,warn]=useState('')
 async function download(){
  set(true);warn('')
  try{
   const r=await fetch('/api/papers/'+id+'/workbook',{method:'POST',headers})
   if(!r.ok)throw Error((await r.json().catch(()=>null))?.detail||'生成失败，请检查文件是否完整。')
   const a=document.createElement('a')
   a.download='OreMind-'+id.slice(0,12)+'.xlsx'
   a.href=URL.createObjectURL(await r.blob());a.click()
   setTimeout(()=>URL.revokeObjectURL(a.href),3000)
  }catch(e:any){warn(e.message)}finally{set(false)}
 }
 return <div><button className="primary" disabled={progress} onClick={download}><FileSpreadsheet/>{progress?'整理全文…':'导出整篇 Excel'}</button>
 {error&&<small role="alert">{error}</small>}</div>
}

export function Knowledge({docs,current,open,call,download}:Args){
 const [ids,pick]=useState<string[]>(current?[current.id]:[])
 const [q,setQ]=useState(''),[form,edit]=useState(empty),[manual,mode]=useState(false)
 const [busy,spin]=useState(false),[error,warn]=useState(''),[result,show]=useState<any>()
 const clear=()=>{warn('');show(undefined)}
 function toggle(id:string){
  clear();pick(xs=>xs.includes(id)?xs.filter(v=>v!==id):[...xs,id])
 }
 function field(k:keyof typeof empty,value:string){
  clear();edit({...form,[k]:value})
 }
 async function run(offset=0,all=false){
  if(!ids.length||busy)return
  if(all){setQ('');edit(empty)}
  const params=all?{}:manual?form:{question:q}
  spin(true);clear()
  try{show(await call('knowledge',{docs:ids,offset,...params}))}
  catch(e:any){warn(e.message)}finally{spin(false)}
 }
 const labels=result&&[result.criteria.condition,result.criteria.element,result.criteria.product,metrics[result.criteria.metric],basis[result.criteria.basis]].filter(Boolean)
 return <div className="know">
 <section className="panel pad ks">
  <div className="row"><BookOpen/><b>检索范围</b><span className="pill">{ids.length} / 4 篇</span>
   <div className="spacer"/><button className="plain accent" disabled={busy||!current} onClick={()=>{clear();pick(current?[current.id]:[])}}>仅当前论文</button>
  </div>
  {!docs.length?<p>请先从右上角导入论文，或载入教学样例。</p>:
  <div className="ks-list">{docs.map(d=><label key={d.id} title={d.title}>
   <input type="checkbox" disabled={busy||ids.length>=4&&!ids.includes(d.id)} checked={ids.includes(d.id)} onChange={()=>toggle(d.id)}/>
   <span>{d.name}</span><small>{d.total} 页</small>
  </label>)}</div>}
  <div className="k-tabs"><button className={!manual?'on':''} disabled={busy} onClick={()=>{mode(false);clear()}}><Search/>指标问答</button>
  <button className={manual?'on':''} disabled={busy} onClick={()=>{mode(true);clear()}}><ListFilter/>按字段筛选</button></div>
  <form onSubmit={e=>{e.preventDefault();run()}}>
  {manual?<div className="k-fields">
   <label>元素或组分<input value={form.element} disabled={busy} onChange={e=>field('element',e.target.value)} placeholder="Cu、金、Zn…"/></label>
   <label>产品<input value={form.product} disabled={busy} onChange={e=>field('product',e.target.value)} placeholder="精矿、Tailings…"/></label>
   <label>组合条件<input value={form.condition} disabled={busy} onChange={e=>field('condition',e.target.value)} placeholder="pH=9; PAX 20 g/t"/></label>
   <label>指标<select value={form.metric} disabled={busy} onChange={e=>field('metric',e.target.value)}><option value="">全部指标</option>{Object.entries(metrics).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
   <label>回收率口径<select value={form.basis} disabled={busy} onChange={e=>field('basis',e.target.value)}><option value="">全部口径</option>{Object.entries(basis).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
  </div>:<>
   <input className="k-question" aria-label="指标问题" value={q} maxLength={100} disabled={busy} onChange={e=>{clear();setQ(e.target.value)}} placeholder="输入试验条件、组分、产品和指标"/>
   <small>提问示例　A组金精矿品位　·　40 g/t 铜精矿回收率　·　pH=9；粗选 PAX 20 g/t 锌精矿回收率</small>
  </>}
  <div className="row k-actions">
   <button type="submit" className="primary" disabled={busy||!ids.length}><Search/>{busy?'读取原表…':'查找证据'}</button>
   <button type="button" disabled={busy||!ids.length} onClick={()=>run(0,true)}>查看全部产品</button>
   <small>首次检索会逐页解析并保存本地索引。</small>
  </div>
  </form>
 </section>
 {error&&<div className="warn" role="alert">{error}</div>}
 {!result&&!error&&!busy&&<div className="panel pad k-guide"><b>从原表查找实验数据</b><p>先看全部产品，再按原表的条件栏缩小范围。多条件用分号分隔，必须在同一产品行匹配。每条记录都能回到原页检查。此处只查询已提取的完整产品行，正文和药剂段落请用「证据检索」。</p></div>}
 {result&&<section className="panel kr">
  <div className="k-summary">
   <div className="row"><span className="eyebrow">OreKnowledge</span><b>{result.total} 条产品记录</b><div className="spacer"/>
    <button className="plain accent" onClick={()=>download(result,'OreMind-evidence-'+result.offset+'.json')}><Download/>导出本页证据</button></div>
   <div className="k-labels">{labels.map((t:string,i:number)=><span key={i}>{t}</span>)}</div>
   {result.answer?<h2>{result.answer}</h2>:result.total===0?<h2>未找到符合条件的完整产品行</h2>:result.total>1?<h2>共找到 {result.total} 条记录，按原表分别展示</h2>:<h2>请对照原表核实以下记录</h2>}
   <small>{result.total===0?'请检查条件、单位和表头。未命中也可能是原文缺少文字层或未能可靠分列。':'数值均为原报候选。合并条件、作业范围和给矿依据须人工核实，不自动比较优劣。'}</small>
  </div>
  {(result.coverage_limited||result.pending_matches>0)&&<div className="k-caution" role="status">
   <b>还需核对原文，暂不提供单一答案。</b>
   {result.pending_matches>0&&<div>另有 {result.pending_matches} 条待核记录符合筛选条件，详见整篇 Excel 的「产品指标」。</div>}
   {result.papers.filter((p:any)=>p.unread_pages?.length).map((p:any)=><div key={p.id}>{p.name} 的第 {p.unread_pages.join('、')} 页未能完整核查。</div>)}
  </div>}
  <div className="k-source">{result.papers.map((p:any)=><details key={p.id}><summary>{p.name}　·　{p.pages} 页　·　完整产品 {p.products} 条　·　未完整 {p.incomplete} 条　·　{p.warnings.length} 页有提示</summary>
   <small>SHA-256　{p.id}</small>
   {p.warnings.map((v:any,i:number)=><small key={i}>第 {v.page} 页　{v.note}</small>)}</details>)}</div>
  {result.hits.map((h:any)=>{
   const loc=h.locator,v=h.values,d=docs.find(x=>x.id===h.source)!
   const flags:string[]=h.confidence.flags
   const notes=[flags.includes('missing_condition')&&'缺少试验条件，不能归入某个加药组',
    flags.includes('alignment')&&'按文字位置分列，请核对列界和单位',
    flags.includes('truncated_row')&&'原始行未完整显示，需查原页',
    flags.includes('no_printed_number')&&'表号为页内序号'].filter(Boolean)
   return <article className="k-hit" key={h.source+h.id}>
    <div className="row"><b>{v.element} · {v.product}</b><span className="pill">{basis[v.basis]||'未注明'}{v.basis==='unspecified'?'口径':'回收率'}</span><div className="spacer"/>
    {loc.header_page&&<button className="plain accent" onClick={()=>open(d,loc.header_page,'header:'+loc.header_table)}>表头 · 第 {loc.header_page} 页<ArrowUpRight/></button>}
    <button className="plain accent" onClick={()=>open(d,loc.page,h.id)}>定位原表<ArrowUpRight/></button></div>
    {notes.length>0&&<div className="k-caution">{notes.join('。')}。</div>}
    <div className="k-grid"><div><small>试验条件</small><b>{displayConditions(h.conditions)}</b></div>
     {['yield_pct','grade','recovery_pct'].map(k=><div key={k} className={k===result.criteria.metric?'emph':''}><small>{metrics[k]}</small><b>{v[k]}{h.units[k]==='%'?'%':' '+h.units[k]}</b></div>)}
    </div>
    <small>{d.name}　/　第 {loc.page} 页　/　{loc.printed_table?'表 '+loc.printed_table:'页内表 '+loc.table}　/　整理行 {loc.row}</small>
    <details><summary>查看原行与记录编号</summary><p>{loc.caption}</p><code>{loc.quote}</code><small>{h.id}</small></details>
   </article>})}
   {(result.offset>0||result.next_offset!==null)&&<div className="row k-page">
    <button disabled={!result.offset} onClick={()=>run(Math.max(0,result.offset-12))}><ChevronLeft/>上一批</button>
    <span>{result.offset+1}–{result.offset+result.hits.length} / {result.total}</span>
    <button disabled={result.next_offset===null} onClick={()=>run(result.next_offset)}>下一批<ChevronRight/></button>
   </div>}
 </section>}
 </div>
}
