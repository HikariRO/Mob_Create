# -*- coding: utf-8 -*-
"""HikariRO Automatic Mob Creator 6.9"""
from __future__ import annotations
import sys, threading, queue, subprocess, re
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from PIL import Image
from hikariro_toolkit import process_pair
from creator import fetch_pokemon, search_web_references, search_all_mob_references
from mob_builder import create_from_pngs
from animation_validator import analyze_pair
from bulk_processor import process_all_mobs

ROOT=Path(__file__).resolve().parent.parent
IN_DIR=ROOT/'ENTRADA'; OUT_DIR=ROOT/'RESULTADOS'; PROJECT_DIR=ROOT/'PROYECTOS'; REF_DIR=ROOT/'REFERENCIAS'
BG='#0c1520'; PANEL='#152536'; PANEL2='#1c3043'; TEAL='#168b91'; TEXT='#edf5fa'; MUTED='#9bb0bf'; GREEN='#27835f'; GOLD='#c49a46'
class App:
 def __init__(self,root):
  self.root=root; root.title('HikariRO | Automatic Mob Creator 6.9'); root.geometry('1040x760'); root.minsize(900,680); root.configure(bg=BG)
  self.q=queue.Queue(); self.items=[]; self.frames_dir=None; self.last_reference_folder=None; self.busy=False; self.style(); self.ui(); self.refresh(); root.after(120,self.poll)
 def style(self):
  s=ttk.Style(); s.theme_use('clam'); s.configure('Treeview',background=PANEL,foreground=TEXT,fieldbackground=PANEL,rowheight=29,borderwidth=0,font=('Segoe UI',10)); s.configure('Treeview.Heading',background=PANEL2,foreground=TEXT,font=('Segoe UI',9,'bold'),relief='flat'); s.map('Treeview',background=[('selected',TEAL)],foreground=[('selected','white')]); s.configure('Horizontal.TProgressbar',troughcolor=PANEL2,background=TEAL,bordercolor=PANEL2)
 def btn(self,p,t,fn,color=TEAL): return tk.Button(p,text=t,command=fn,bg=color,fg='white',activebackground='#249da2',activeforeground='white',relief='flat',bd=0,cursor='hand2',font=('Segoe UI',10,'bold'),padx=14,pady=10)
 def lab(self,p,t,size=10,color=TEXT,bold=False): return tk.Label(p,text=t,bg=p.cget('bg'),fg=color,font=('Segoe UI',size,'bold' if bold else 'normal'))
 def ui(self):
  h=tk.Frame(self.root,bg='#123d52',height=104); h.pack(fill='x'); h.pack_propagate(False); self.lab(h,'HIKARIRO',24,'white',True).pack(anchor='w',padx=26,pady=(15,0)); self.lab(h,'AUTOMATIC MOB CREATOR 6.9  •  CREACIÓN SPR/ACT SIN PLANTILLA',10,'#b9dce4',True).pack(anchor='w',padx=29)
  body=tk.Frame(self.root,bg=BG); body.pack(fill='both',expand=True,padx=22,pady=18)
  tabs=ttk.Notebook(body); tabs.pack(fill='both',expand=True); self.tab_existing=tk.Frame(tabs,bg=BG); self.tab_new=tk.Frame(tabs,bg=BG); tabs.add(self.tab_existing,text='  MOB EXISTENTE  '); tabs.add(self.tab_new,text='  CREAR DESDE CERO  ')
  self.existing_ui(); self.new_ui()
  foot=tk.Frame(body,bg=BG); foot.pack(fill='x',pady=(12,0)); self.status=self.lab(foot,'Preparado. Selecciona un mob o crea uno nuevo.',9,'#b9dce4'); self.status.pack(anchor='w'); self.progress=ttk.Progressbar(foot,mode='indeterminate'); self.progress.pack(fill='x',pady=6); self.log=tk.Text(foot,height=5,bg='#081019',fg='#b8cbd8',insertbackground='white',relief='flat',font=('Consolas',9),wrap='word'); self.log.pack(fill='x'); self.log.insert('end','Las búsquedas online requieren conexión a Internet. Los archivos originales nunca se modifican.\n'); self.log.configure(state='disabled')
 def existing_ui(self):
  p=self.tab_existing; top=tk.Frame(p,bg=BG); top.pack(fill='x',pady=(15,10)); self.lab(top,'Sprites SPR + ACT detectados en ENTRADA',16,'white',True).pack(side='left'); self.btn(top,'↻ ACTUALIZAR',self.refresh,'#30495d').pack(side='right')
  box=tk.Frame(p,bg=PANEL); box.pack(fill='both',expand=True); self.tree=ttk.Treeview(box,columns=('name','spr','act','state'),show='headings');
  for c,t,w in [('name','MOB / ARCHIVO',410),('spr','SPR',190),('act','ACT',190),('state','ESTADO',120)]: self.tree.heading(c,text=t); self.tree.column(c,width=w,anchor='w')
  self.tree.pack(fill='both',expand=True,padx=8,pady=8)
  row=tk.Frame(p,bg=BG); row.pack(fill='x',pady=(12,4)); self.btn(row,'PROCESAR MOB SELECCIONADO',self.one).pack(side='left',padx=(0,8)); self.btn(row,'PROCESAR TODOS LOS MOBS',self.all,GREEN).pack(side='left',padx=(0,8)); self.btn(row,'ANALIZAR ANIMACIÓN',self.analyze_selected,'#52657a').pack(side='left')
  row2=tk.Frame(p,bg=BG); row2.pack(fill='x',pady=(4,8)); self.btn(row2,'BUSCAR REFERENCIAS ONLINE',self.search_selected_refs,'#725b36').pack(side='left',padx=(0,8)); self.btn(row2,'BUSCAR REFERENCIAS DE TODOS',self.search_all_refs,'#725b36').pack(side='left',padx=(0,8)); self.btn(row2,'GENERAR NUEVO SPR/ACT DESDE PNG',self.rebuild_existing_from_png,'#725b36').pack(side='left'); self.lab(p,'Busca referencias del mob seleccionado o de todos los mobs detectados. Los originales no se modifican.',9,MUTED).pack(anchor='w')
 def new_ui(self):
  p=self.tab_new
  self.lab(p,'Crear personaje automáticamente',20,'white',True).pack(anchor='w',padx=28,pady=(42,8))
  self.lab(p,'Crea cualquier mob o personaje. Puedes descargar un Pokémon o importar secuencias PNG propias organizadas por acción y dirección.',10,MUTED).pack(anchor='w',padx=28,pady=(0,22))
  panel=tk.Frame(p,bg=PANEL); panel.pack(fill='x',padx=28,pady=8)
  self.lab(panel,'NOMBRE DEL PERSONAJE',10,'#75cbd0',True).pack(anchor='w',padx=18,pady=(18,7))
  row=tk.Frame(panel,bg=PANEL); row.pack(fill='x',padx=18,pady=(0,18))
  self.name=tk.Entry(row,bg='#0c1520',fg=TEXT,insertbackground='white',relief='flat',font=('Segoe UI',12),width=30)
  self.name.pack(side='left',ipady=10,padx=(0,12)); self.name.insert(0,'bulbasaur')
  self.create_button=self.btn(row,'CREAR DESDE POKÉAPI',self.create_new,GREEN)
  self.create_button.pack(side='left',padx=(0,8))
  self.frames_button=self.btn(row,'ELEGIR CARPETA DE ANIMACIONES PNG',self.create_from_folder,'#52657a')
  self.frames_button.pack(side='left')
  warn=tk.Frame(p,bg='#302a1c'); warn.pack(fill='x',padx=28,pady=14)
  self.lab(warn,'Organiza PNG en carpetas idle, walk, attack, damage y death; opcionalmente usa subcarpetas 0–7 para direcciones. Si faltan secuencias, se indicará y se usará reposo como fallback. No se inventan movimientos desde una imagen estática.',9,'#f1d59a').pack(anchor='w',padx=14,pady=12)
 def create_from_folder(self):
  name=self.name.get().strip()
  if not name:
   messagebox.showinfo('Nombre necesario','Escribe el nombre del mob o personaje.'); return
  folder=filedialog.askdirectory(title='Selecciona la carpeta con las secuencias PNG')
  if not folder: return
  self.start(f'Generando {name} desde secuencias PNG...',lambda:create_from_pngs(folder,ROOT,name,progress=lambda m:self.q.put(('progress',m))))
 def create_new(self):
  name=self.name.get().strip()
  if not name:
   messagebox.showinfo('Nombre necesario','Escribe el nombre del personaje.'); return
  self.start(f'Creando {name}: descargando referencias, frames y generando SPR + ACT...',lambda:self.create_complete(name))
 def create_complete(self,name):
  folder,meta=fetch_pokemon(name,ROOT)
  frames=Path(folder)/'FRAMES_AUTO'
  if not frames.is_dir() or not any(frames.glob('*.png')):
   raise RuntimeError('La descarga terminó, pero no se encontraron frames PNG para generar el sprite.')
  output_name=meta['name'].upper().replace('-','_')
  self.q.put(('progress',f"Referencias descargadas. Generando sprite desde {meta['automatic_frames']} frame(s) PNG..."))
  result=create_from_pngs(frames,ROOT,output_name,progress=lambda m:self.q.put(('progress',m)))
  result['reference_folder']=str(folder)
  result['automatic_frames']=meta['automatic_frames']
  result['pokemon_name']=meta['name']
  return result
 def refresh(self):
  IN_DIR.mkdir(exist_ok=True); OUT_DIR.mkdir(exist_ok=True); PROJECT_DIR.mkdir(exist_ok=True); REF_DIR.mkdir(exist_ok=True)
  if not hasattr(self,'tree'): return
  self.tree.delete(*self.tree.get_children()); acts={x.stem.casefold():x for x in IN_DIR.glob('*') if x.suffix.lower()=='.act'}; self.items=[]
  for spr in sorted(IN_DIR.glob('*'),key=lambda x:x.name.lower()):
   if spr.suffix.lower()!='.spr': continue
   act=acts.get(spr.stem.casefold()); iid=self.tree.insert('','end',values=(spr.stem,spr.name,act.name if act else '—','LISTO' if act else 'FALTA ACT')); self.items.append((iid,spr,act))
  self._log(f'Escaneo: {len(self.items)} SPR detectados.')
 def rebuild_existing_from_png(self):
  sel=self.tree.selection()
  if not sel: messagebox.showinfo('Selecciona un mob','Selecciona el mob que quieres rehacer desde secuencias PNG.'); return
  item=next((x for x in self.items if x[0]==sel[0]),None)
  if not item: return
  folder=filedialog.askdirectory(title='Selecciona las secuencias PNG organizadas por acción y dirección')
  if not folder: return
  output_name=re.sub(r'[^A-Za-z0-9_-]+','_',item[1].stem).strip('_')+'_ANIMADO'
  self.start(f'Generando {output_name} desde secuencias PNG, sin usar el SPR/ACT como plantilla...',
    lambda:create_from_pngs(folder,ROOT,output_name,progress=lambda m:self.q.put(('progress',m))))
 def analyze_selected(self):
  sel=self.tree.selection()
  if not sel: messagebox.showinfo('Selecciona un mob','Selecciona un mob para analizar sus animaciones.'); return
  item=next((x for x in self.items if x[0]==sel[0]),None)
  if not item or not item[2]: messagebox.showerror('Falta ACT','No se encontró el ACT correspondiente.'); return
  self.start(f'Analizando animaciones de {item[1].stem}...',lambda:{'animation_analysis':True,'report':analyze_pair(item[1],item[2])})
 def process_with_diagnostics(self,spr,act):
  result=process_pair(spr,act,ROOT,progress=lambda m:self.q.put(('progress',m)))
  result['animation_validation']=analyze_pair(spr,act)
  return result
 def search_selected_refs(self):
  sel=self.tree.selection()
  if not sel:
   messagebox.showinfo('Selecciona un mob','Selecciona un mob para buscar referencias por su nombre.')
   return
  item=next((x for x in self.items if x[0]==sel[0]),None)
  if not item:
   messagebox.showerror('Selección no válida','Actualiza la lista e inténtalo de nuevo.')
   return
  name=item[1].stem
  self.start(f'Buscando referencias online de {name}...',lambda:search_web_references(name,ROOT,progress=lambda m:self.q.put(('progress',m))))
 def search_all_refs(self):
  names=[spr.stem for _,spr,_ in self.items]
  if not names:
   messagebox.showinfo('Sin mobs','No se han detectado archivos SPR en ENTRADA.')
   return
  if not messagebox.askyesno('Buscar todos los mobs',f'¿Buscar referencias online para los {len(names)} mobs detectados? El proceso puede tardar y guardará cada resultado en su propia carpeta.'):
   return
  self.start(f'Buscando referencias online para {len(names)} mobs...',lambda:search_all_mob_references(names,ROOT,progress=lambda m:self.q.put(('progress',m))))
 def one(self):
  sel=self.tree.selection()
  if not sel: messagebox.showinfo('Selecciona un mob','Selecciona un mob de la lista.'); return
  item=next(x for x in self.items if x[0]==sel[0]);
  if not item[2]: messagebox.showerror('Falta ACT','No se encontró el ACT correspondiente.'); return
  self.start(f'Procesando {item[1].stem} con escalado automático 2x...',lambda:self.process_with_diagnostics(item[1],item[2]))
 def all(self):
  mobs=[(spr,act) for _,spr,act in self.items]
  if not mobs: messagebox.showinfo('Sin mobs','No se han detectado archivos SPR en ENTRADA.'); return
  missing=[spr.name for spr,act in mobs if not act]
  details=(f'\\n\\n{len(missing)} mob(s) no tienen ACT y quedarán registrados como error.' if missing else '')
  if not messagebox.askyesno('Reconstruir todos los mobs',
      f'¿Buscar referencias online y reconstruir desde cero los {len(mobs)} mobs?\\n\\n'
      'Se extraerán los fotogramas reales de los ACT originales y se compondrán de nuevo los SPR/ACT. '
      'Los originales no se modifican. Las acciones ausentes se marcarán como fallback; no se inventarán movimientos falsos.'
      + details):
   return
  valid=[(spr,act) for spr,act in mobs if act]
  def job():
   missing_errors=[{'mob':spr.stem,'error':'Falta ACT correspondiente en ENTRADA.'} for spr,act in mobs if not act]
   result=process_all_mobs(valid,ROOT,progress=lambda m:self.q.put(('progress',m)))
   result['errors']=missing_errors+result.get('errors',[])
   result['total']=len(mobs)
   return result
  self.start(f'Buscando referencias y reconstruyendo {len(mobs)} mobs sin IA...',job)
 def start(self,msg,fn):
  if self.busy:return
  self.busy=True; self.status.configure(text=msg); self.progress.start(12); self._log(msg)
  def work():
   try:self.q.put(('ok',fn()))
   except Exception as e:self.q.put(('error',str(e)))
  threading.Thread(target=work,daemon=True).start()
 def poll(self):
  try:
   typ,res=self.q.get_nowait()
   if typ=='progress':
    self.status.configure(text=res); self._log(res)
   elif typ=='error':
    self.busy=False; self.progress.stop(); self.status.configure(text='Proceso finalizado con error.'); self._log('ERROR: '+res); messagebox.showerror('Error',res)
   elif typ=='ok':
    self.busy=False; self.progress.stop()
    if isinstance(res,dict) and res.get('new_mob'):
     missing=res.get('missing_action_groups',[])
     fallback_count=len(res.get('direction_fallbacks',[]))
     validation=res.get('animation_validation',{})
     static_count=len(validation.get('static_actions',[]))
     repeated_count=len(validation.get('repeated_action_sequences',[]))
     animation_msg=('Animaciones configuradas y con movimiento detectado.' if res.get('animation_complete') else f"ANIMACIÓN INCOMPLETA · faltan acciones: {', '.join(missing) or 'ninguna'} · direcciones con fallback: {fallback_count} · acciones estáticas: {static_count} · secuencias repetidas: {repeated_count}.")
     msg=f"Personaje {res['new_mob']} creado. Frames: {res.get('automatic_frames', res.get('source_pngs', 0))}.\n{animation_msg}\nSPR: {res['output_spr']}\nACT: {res['output_act']}\nReferencias: {res.get('reference_folder', '—')}"
     self.status.configure(text='SPR + ACT generados; revisa el estado de animación indicado.'); self._log(msg)
     messagebox.showinfo('Personaje creado',msg+'\n\nEl SPR contiene frames indexados con imágenes y transparencia. La validación es estructural; comprueba el resultado en el cliente Ragnarok Online antes de distribuirlo.')
    elif isinstance(res,dict) and res.get('animation_analysis'):
     report=res['report']
     msg=f"Estado: {report['animation_status']}\\nAcciones: {report['action_count']} · estáticas: {len(report['static_actions'])} · vacías: {len(report['empty_actions'])} · referencias SPR inválidas: {len(report['invalid_sprite_references'])}."
     self.status.configure(text=f"Análisis terminado: {report['animation_status']}."); self._log(msg)
     for action in report['actions']:
      self._log(f"  Acción {action['action']:02d}: {action['frames']} frames, {action['unique_visual_frames']} visuales distintos" + (" · ESTÁTICA" if action['visually_static'] else "") + (" · VACÍA" if action['empty'] else ""))
     messagebox.showinfo('Diagnóstico de animación',msg+'\\n\\nNo se han modificado los archivos.')
    elif isinstance(res,dict) and res.get('total') is not None and res.get('results') is not None:
     msg=(f"Reconstrucción masiva terminada: {res['processed']}/{res['total']} mobs; "
          f"{res.get('animation_complete',0)} completos; {res.get('incomplete',0)} incompletos; "
          f"{len(res.get('errors',[]))} errores.")
     self.status.configure(text=msg); self._log(msg)
     for item in res.get('results',[]):
      ex=item.get('extraction',{})
      self._log(f"  {item['mob']}: {ex.get('extracted_frames',0)} frames reales · "
                f"{item.get('reference_count',0)} referencias · "
                f"{item.get('procedural_action_count',0)} acciones procedurales · "
                f"{item.get('animation_quality','?')} · "
                f"{'COMPLETO' if item.get('animation_complete') else 'INCOMPLETO'} · {item.get('new_spr','')}")
      missing=', '.join(item.get('missing_action_groups',[]))
      if missing: self._log(f"    Acciones ausentes: {missing}")
      if item.get('direction_fallbacks'): self._log(f"    Direcciones con fallback: {len(item['direction_fallbacks'])}")
     for err in res.get('errors',[]): self._log(f"  ERROR {err.get('mob',err.get('file','?'))}: {err['error']}")
     messagebox.showinfo('Reconstrucción masiva',msg+'\\n\\nConsulta PROYECTOS/<mob>/RECONSTRUCCION_LOCAL/PROCESAMIENTO_MASIVO.json para el detalle.')
     self.refresh()
    elif isinstance(res,dict) and res.get('searched') is not None:
     msg=(f"Lote terminado: {res['searched']} mobs revisados; {res['successful']} con referencias; "
          f"{res['empty']} sin resultados; {res['references']} imágenes descargadas; "
          f"{len(res['errors'])} errores.")
     self.status.configure(text=msg); self._log(msg)
     for error in res.get('errors',[]): self._log(f"  {error['name']}: {error['error']}")
     messagebox.showinfo('Búsqueda de todos los mobs',msg)
    elif isinstance(res,dict) and res.get('reference_count') is not None:
     msg=f"Referencias encontradas para {res['name']}: {res['reference_count']} imagen(es).\\nCarpeta: {res['reference_folder']}\\nÍndice: {res['manifest']}\\n\\nSon referencias visuales; no se han sustituido los sprites ni modificado los archivos originales."
     self.status.configure(text=f"Referencias online descargadas: {res['reference_count']}."); self._log(msg)
     for ref in res.get('references',[]):
      self._log(f"  {ref['file']} · {ref.get('license') or 'licencia no indicada'} · {ref.get('source_url') or ''}")
     messagebox.showinfo('Búsqueda completada',msg)
    else:
     msg=f"Lote: {res['processed']} procesados, {len(res['errors'])} errores." if isinstance(res,dict) and 'processed' in res else 'Mob procesado.'
     self.status.configure(text=msg); self._log(msg)
     if isinstance(res,dict) and res.get('errors'):
      for err in res['errors']: self._log(f"ERROR {err['file']}: {err['error']}")
     for report in res.get('animation_reports',[]) if isinstance(res,dict) else []:
      self._log(f"ANIMACIÓN {report['file']}: {report['status']} · estáticas {report['static_actions']} · vacías {report['empty_actions']} · refs inválidas {report['invalid_references']}")
     if isinstance(res,dict) and res.get('factor'):
      self._log(f"Resultado guardado en RESULTADOS · escalado {res['factor']}x.")
      av=res.get('animation_validation',{})
      if av:
       self._log(f"Animación de origen: {av.get('animation_status')} · {len(av.get('static_actions',[]))} acciones estáticas · {len(av.get('empty_actions',[]))} vacías.")
     self.refresh()
  except queue.Empty: pass
  self.root.after(120,self.poll)
 def _log(self,msg):
  if not hasattr(self,'log'): return
  self.log.configure(state='normal'); self.log.insert('end',msg+'\n'); self.log.see('end'); self.log.configure(state='disabled')
def main():
 root=tk.Tk(); App(root); root.mainloop()
if __name__=='__main__':main()
