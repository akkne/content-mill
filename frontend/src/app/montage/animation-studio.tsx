"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState, useTransition } from "react";
import { useTranslator } from "@/app/interface-language";
import { field, fieldLabel, primaryButton, secondaryButton, workPanel } from "@/app/ui-styles";
import { StyleReference, type Reference } from "./style-reference";
import { animationRequest } from "./animation-actions";

type Config = { description: string; category: "insert" | "chart"; frames: number; result_frame: number; params: Record<string,unknown> };
type Source = { name: string; english: string; code: string; config: Config; preview?: string; versions?: Record<string,string> };
export type Preset = Source & {slug: string};
type Named = {id: string; name: string};
export type Library = {items: (Named & {public_id:string; english:string; preview: string; styles: string[]})[]; styles: (Named & {english:string; all_animations:boolean})[]; references: Named[]};
type Draft = {id?:string; name:string; english:string; code:string; description:string; category:Config["category"]; seconds:number; arrival:number; params:string; versions:Record<string,string>; preview?:string};

export function AnimationStudio({project, projectCode, projects, presets, library}: {project:string;projectCode:string;projects:(Named & {public_id:string})[];presets:Preset[];library:Library}) {
  const t=useTranslator();
  const router=useRouter();
  const [prompt,setPrompt]=useState("");
  const [reference,setReference]=useState<Reference>();
  const [referenceWorking,setReferenceWorking]=useState(false);
  const [draft,setDraft]=useState<Draft>();
  const [busy,start]=useTransition();
  const [error,setError]=useState("");
  const [status,setStatus]=useState("");
  const editor=useRef<HTMLElement>(null);

  function open(source:Source,id?:string) {
    setDraft({id,name:source.name,english:source.english ?? "",code:source.code,description:source.config.description,category:source.config.category,
      seconds:source.config.frames/30,arrival:source.config.result_frame/30,params:JSON.stringify(source.config.params,null,2),
      versions:source.versions ?? {},preview:source.preview});
    requestAnimationFrame(()=>editor.current?.scrollIntoView({block:"start"}));
  }
  function change(values: Partial<Draft>) { if (draft) {setDraft({...draft,...values,preview:undefined});setStatus("");} }
  function run(message:string,fn:()=>Promise<void>) {
    setError("");setStatus(message);
    start(async()=>{try {await fn();} catch(e){setStatus("");setError(e instanceof Error?e.message:t("Не удалось выполнить операцию.","Operation failed."));}});
  }
  async function request(action:Parameters<typeof animationRequest>[1],body:object,id?:string) {
    const result=await animationRequest(project,action,body,id);
    if(result.error || !result.data) throw new Error(result.error);
    return result.data;
  }
  function render(save:boolean) {
    if(!draft) return;
    run(save?t("Сохраняем в проект…","Saving to project…"):t("Рендерим превью…","Rendering preview…"),async()=>{
      let params:unknown;
      try {params=JSON.parse(draft.params);} catch {throw new Error(t("Параметры должны быть корректным JSON.","Enter valid JSON parameters."));}
      const frames=Math.round(draft.seconds*30),result_frame=Math.round(draft.arrival*30);
      if(!Number.isFinite(frames)||frames<2||frames>360||!Number.isFinite(result_frame)||result_frame<0||result_frame>=frames)
        throw new Error(t("Задайте 2–360 кадров и момент результата внутри сцены.","Use 2–360 frames and place the result inside the scene."));
      const source={code:draft.code,config:{description:draft.description,category:draft.category,frames,result_frame,params}};
      if(save) {
        const data=await request("save",{...source,name:draft.name,english:draft.english,identifier:draft.id,versions:draft.versions});
        const saved=await request("detail",{},data.id);
        open(saved,data.id);
        setStatus(t("Сохранено в базе знаний проекта.","Saved to the project's knowledge base."));
        router.refresh();
      } else {
        const data=await request("preview",source);
        setDraft({...draft,preview:data.preview});setStatus("");
      }
    });
  }
  return <div className="grid gap-6" aria-busy={busy}>
    {projects.length>0 && <label className={fieldLabel+" max-w-sm"}>{t("Проект","Project")}
      <select className={field} disabled={busy} value={projectCode} onChange={e=>router.push("/montage?tab=animations&project="+e.target.value)}>
        {projects.map(p=><option key={p.id} value={p.public_id}>{p.name}</option>)}
      </select></label>}
    {project ? <form className={workPanel+" grid gap-3"} onSubmit={e=>{e.preventDefault();if(referenceWorking||busy||(reference?.reference&&!reference.analysis))return;run(t("Codex готовит код и превью…","Codex is creating the code and preview…"),async()=>{
      const source=await request("generate",{prompt,reference:reference?.reference,preset:reference?.preset,analysis:reference?.analysis});open(source);setStatus("");
    });}}>
      <h2 className="text-xl font-bold">{t("Создать анимацию","Create animation")}</h2>
      <label className={fieldLabel}>{t("Описание движения","Motion brief")}<textarea className={field} value={prompt} onChange={e=>setPrompt(e.target.value)} required minLength={3} maxLength={3000} rows={2} placeholder={t("Кольцо постепенно заполняется до 75% и удерживает число в центре.","A ring fills to 75% and holds the number in the center.")}/></label>
      <StyleReference project={project} projectName={projects.find(p=>p.id===project)?.name??""} presets={presets} value={reference} onChange={setReference} busy={busy||referenceWorking} onWorking={setReferenceWorking}/>
      <button className={primaryButton+" justify-self-start"} disabled={busy||referenceWorking||Boolean(reference?.reference&&!reference.analysis)}>{t("Сгенерировать с Codex","Generate with Codex")}</button>
    </form>:<Link href="/projects" className={secondaryButton}>{t("Создать проект","Create a project")}</Link>}
    {status&&<p role="status">{status}</p>}{error&&<p role="alert">{error}</p>}
    {draft && <section ref={editor} className={workPanel+" grid gap-4"}>
      <h2 className="text-xl font-bold">{t("Редактор анимации","Animation editor")}</h2>
      <div className="grid gap-5 md:grid-cols-[180px_1fr]">
        {draft.preview?<video className="w-full max-w-48 rounded-lg bg-black" src={draft.preview} muted loop controls playsInline aria-label={t("Превью анимации","Animation preview")}/>:<div className="self-start rounded-lg bg-control p-3 text-muted">{t("Пересоберите превью, чтобы увидеть изменения.","Render the preview to see your changes.")}</div>}
        <fieldset className="grid min-w-0 gap-3" disabled={busy}>
          <label className={fieldLabel}>{t("Название на русском","Russian title")}<input className={field} lang="ru" value={draft.name} maxLength={120} onChange={e=>change({name:e.target.value})}/></label>
          <label className={fieldLabel}>{t("Название на английском","English title")}<input className={field} lang="en" value={draft.english} maxLength={120} onChange={e=>change({english:e.target.value})}/></label>
          <label className={fieldLabel}>{t("Когда использовать","When to use")}<textarea className={field} value={draft.description} onChange={e=>change({description:e.target.value})}/></label>
          <div className="grid gap-3 sm:grid-cols-3">
            <label className={fieldLabel}>{t("Тип","Type")}<select className={field} value={draft.category} onChange={e=>change({category:e.target.value as Config["category"]})}><option value="insert">{t("Вставка","Insert")}</option><option value="chart">{t("Диаграмма","Chart")}</option></select></label>
            <label className={fieldLabel}>{t("Длительность, с","Duration, s")}<input className={field} type="number" step="any" value={draft.seconds} onChange={e=>{const seconds=Number(e.target.value);change({seconds,arrival:Math.max(0,Math.round(30*seconds*draft.arrival/(draft.seconds||1))/30)});}}/></label>
            <label className={fieldLabel}>{t("Момент результата, с","Result cue, s")}<input className={field} type="number" step="any" value={draft.arrival} onChange={e=>change({arrival:Number(e.target.value)})}/></label>
          </div>
          <label className={fieldLabel}>params.json<textarea spellCheck={false} className={field+" font-mono"} rows={6} value={draft.params} onChange={e=>change({params:e.target.value})}/></label>
          <label className={fieldLabel}>animation.py<textarea spellCheck={false} className={field+" font-mono"} rows={10} value={draft.code} onChange={e=>change({code:e.target.value})}/></label>
          <div className="flex flex-wrap gap-3"><button className={secondaryButton} onClick={()=>render(false)}>{t("Пересобрать превью","Render preview")}</button>
          <button className={primaryButton} disabled={!draft.name.trim()||!draft.english.trim()||!project} onClick={()=>render(true)}>{t("Сохранить в проект","Save to project")}</button>
          <button className={secondaryButton} onClick={()=>setDraft(undefined)}>{t("Закрыть","Close")}</button></div>
        </fieldset>
      </div>
    </section>}
    {library.items.length>0 && <section><h2 className="mb-3 text-xl font-bold">{t("Анимации проекта","Project animations")}</h2>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{library.items.map(item=><article key={item.id} className={workPanel+" grid content-start gap-3"}>
        {item.preview&&<video className="aspect-[9/16] max-h-56 w-full rounded-lg bg-black" src={item.preview} muted controls loop playsInline preload="metadata" aria-label={t(item.name,item.english || item.name)}/>}
        <h3 className="font-bold">{t(item.name,item.english || item.name)}</h3>
        <button className={secondaryButton} disabled={busy} onClick={()=>run("",async()=>open({...await request("detail",{},item.id),preview:item.preview},item.id))}>{t("Редактировать","Edit")}</button>
        <Link className="text-accent underline" href={`/projects/${projectCode}/knowledge?folder=${item.public_id}`}>{t("Файлы в базе знаний","Knowledge base files")}</Link>
        <fieldset disabled={busy} className="grid gap-2"><legend className="mb-1 font-bold">{t("Использовать в стиле","Use in editing style")}</legend>
          {library.styles.map(style=><label key={style.id} className="flex items-center gap-2"><input type="checkbox" disabled={style.all_animations} checked={style.all_animations || item.styles.includes(style.id)} onChange={e=>{const enabled=e.target.checked;run("",async()=>{await request("style",{style:style.id,enabled},item.id);router.refresh();});}}/>{t(style.name,style.english || style.name)}</label>)}
          {!library.styles.length&&<Link href={`/montage?project=${projectCode}`}>{t("Добавить стиль монтажа","Add an editing style")}</Link>}
        </fieldset>
      </article>)}</div></section>}
    <section><h2 className="mb-3 text-xl font-bold">{t("Готовые шаблоны","Starter animations")}</h2>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">{presets.map(p=><article className={workPanel+" grid content-start gap-3"} key={p.slug}>
        <video className="aspect-[9/16] max-h-52 w-full rounded-lg bg-black" src={`/montage/animations/${p.slug}/preview`} controls muted loop playsInline preload="metadata" aria-label={t(p.name,p.english)}/>
        <h3 className="font-bold">{t(p.name,p.english)}</h3><button className={secondaryButton} disabled={busy||!project} onClick={()=>{setError("");setStatus("");open({...p,preview:`/montage/animations/${p.slug}/preview`});}}>{t("Взять за основу","Use template")}</button>
      </article>)}</div>
    </section>
  </div>;
}
