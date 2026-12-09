"""KIRI INSV Combiner desktop application."""
import ctypes
from pathlib import Path
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinterdnd2 import TkinterDnD, DND_FILES
from combiner import pair, combine, inspect_pair

MAC = sys.platform == 'darwin'
ASSETS = Path(__file__).resolve().parent / 'assets'
BG, PANEL, FIELD = '#090b0e', '#121619', '#1b2023'
INK, SOFT, LIME, EDGE = '#f1eee3', '#adb4b1', '#c8e83e', '#606a66'


def reveal(path):
    if sys.platform == 'win32':
        subprocess.Popen(['explorer.exe', '/select,', str(path)])
    elif sys.platform == 'darwin':
        subprocess.Popen(['open', '-R', str(path)])
    else:
        subprocess.Popen(['xdg-open', str(path.parent)])


class App:
    def __init__(self, root, drag_enabled=True):
        self.root = root
        self.drag_enabled = drag_enabled
        self.paths = self.dest = self.result = None
        self.busy = self.closing = False
        self.events = queue.Queue()
        self.cancel = threading.Event()
        root.configure(bg=BG)
        root.title("KIRI INSV Combiner 0.2.1")
        if sys.platform == "win32":
            root.iconbitmap(str(ASSETS/'app.ico'))
            try:
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    ctypes.windll.user32.GetParent(root.winfo_id()),
                    20, ctypes.byref(ctypes.c_int(1)), 4)
            except OSError:
                pass
        scale = max(1,root.winfo_fpixels('1i')/96)
        self.px = p = lambda n: round(n*scale)
        root.minsize(p(640), p(584))
        root.geometry(f'{p(714)}x{p(636)}')
        self.normal = ('Helvetica Neue' if MAC else 'Outfit',-p(16))
        small = ('Helvetica Neue' if MAC else 'Outfit',-p(14))
        self.heading = ('Helvetica Neue' if MAC else 'Barlow Condensed ExtraBold',-p(32))
        self.strong = ('Helvetica Neue' if MAC else 'Outfit',-p(16),'bold')
        self.area = tk.Frame(root, bg=BG)
        self.area.pack(fill='both', expand=True, padx=p(28), pady=p(22))
        self.area.columnconfigure(0,weight=1)
        self.area.rowconfigure(1,weight=1)
        top = tk.Frame(self.area,bg=BG)
        top.grid(row=0,column=0,sticky='ew',pady=(0,p(18)))
        self.label(top,"INSV COMBINER",self.heading).pack(side='left')
        self.label(top,"KIRI   /   v0.2.1",('Helvetica Neue' if MAC else 'Outfit',-p(13),'bold'),LIME).pack(side='right')
        self.zone = tk.Frame(self.area,bg=PANEL,highlightbackground='#424c49',highlightthickness=1)
        self.zone.grid(row=1,column=0,sticky='nsew')
        self.empty = tk.Frame(self.zone,bg=PANEL)
        self.empty.place(relx=.5,rely=.5,anchor='center',relwidth=.96)
        icon = tk.Canvas(self.empty,width=p(88),height=p(45),bg=PANEL,highlightthickness=0)
        icon.pack()
        for x,c in [(24,SOFT),(61,LIME)]:
            for r in (20,12):
                icon.create_oval(p(x-r),p(22-r),p(x+r),p(22+r),outline=c,width=p(2))
            icon.create_oval(p(x-5),p(15),p(x-1),p(19),fill=c,outline='')
        self.label(self.empty,"Drop your INSV files here" if drag_enabled else "Choose an INSV file",('Helvetica Neue' if MAC else 'Outfit',-p(21),'bold')).pack(pady=(p(7),p(2)))
        self.label(self.empty,"Choose either lens file and we’ll find its match in the same folder.",small,SOFT).pack()
        self.browse = self.button(self.empty,'Choose files',self.choose,True)
        self.browse.pack(pady=(p(13),0))
        self.loaded = tk.Frame(self.zone,bg=PANEL)
        header = tk.Frame(self.loaded,bg=PANEL)
        header.pack(fill='x',pady=(0,p(10)))
        self.camera = self.label(header,"Lens pair",('Helvetica Neue' if MAC else 'Outfit',-p(20),'bold'))
        self.camera.pack(side='left')
        self.reset = self.button(header,'Clear',self.clear)
        self.reset.pack(side='right')
        self.rows = []
        for lens in ('00','10'):
            row=tk.Frame(self.loaded,bg=PANEL)
            row.pack(fill='x',pady=p(5))
            self.label(row,lens,('Menlo' if MAC else 'Consolas',-p(15),'bold'),LIME).pack(side='left',padx=(0,p(14)))
            size=self.label(row,'',small,SOFT)
            size.pack(side='right',padx=(p(12),0))
            self.rows.append((self.field(row),size))
        self.summary = self.label(self.loaded,'',small,SOFT)
        self.summary.pack(anchor='w',pady=(p(10),0))
        settings = tk.Frame(self.area,bg=BG)
        settings.grid(row=2,column=0,sticky='ew',pady=(p(14),0))
        self.label(settings,'Output mode',self.strong).pack(anchor='w')
        self.preferred_mode = 'studio'
        self.mode = tk.StringVar(value=self.preferred_mode)
        self.modes = []
        options = tk.Frame(settings,bg=BG)
        options.pack(fill='x',pady=(p(6),p(5)))
        options.columnconfigure((0,1),weight=1,uniform='mode')
        for i,(value,label) in enumerate((('original','Original camera metadata'),
                                         ('studio','Insta360 Studio  ·  X5 tag'))):
            if MAC:
                btn = ttk.Radiobutton(options,variable=self.mode,value=value,command=self.mode_changed)
            else:
                btn = tk.Radiobutton(options,variable=self.mode,value=value,indicatoron=False,
                    font=('Helvetica Neue' if MAC else 'Outfit',-p(15),'bold'),bg=FIELD,fg=INK,activebackground='#3b423c',
                    activeforeground=INK,selectcolor='#26301c',relief='flat',offrelief='flat',
                    disabledforeground=SOFT,bd=0,pady=p(8),takefocus=True,cursor='hand2',
                    highlightthickness=1,highlightcolor=LIME,highlightbackground=EDGE,
                    command=self.mode_changed)
            btn.caption = label
            btn.grid(row=0,column=i,sticky='ew',padx=(p(4) if i else 0,0 if i else p(4)))
            btn.bind('<Return>',lambda e,b=btn:b.invoke())
            self.modes.append(btn)
        self.hint=self.label(settings,'',small,SOFT)
        self.hint.pack(anchor='w')
        self.label(settings,'Save as',self.strong).pack(anchor='w',pady=(p(12),p(6)))
        save=tk.Frame(self.area,bg=FIELD)
        save.grid(row=3,column=0,sticky='ew')
        self.change=self.button(save,'Change…',self.pick_save)
        self.change.pack(side='right')
        self.location=self.field(save)
        self.bar=tk.Canvas(self.area,bg='#303638',height=p(4),highlightthickness=0)
        self.bar.grid(row=4,column=0,sticky='ew',pady=(p(17),p(9)))
        foot=tk.Frame(self.area,bg=BG,height=p(58))
        foot.grid(row=5,column=0,sticky='ew')
        foot.pack_propagate(False)
        self.action=self.button(foot,'Combine files',self.act,True)
        self.action.pack(side='right',padx=(p(14),0))
        self.status=self.label(foot,'',small,SOFT)
        self.status.configure(justify='left',anchor='w')
        self.status.pack(side='left',fill='both',expand=True)
        self.status.bind('<Configure>',lambda e:self.status.config(wraplength=e.width))
        self.bar.bind('<Configure>',lambda e:self.fill(self.fraction))
        self.clear()
        if drag_enabled:
            root.drop_target_register(DND_FILES)
            root.dnd_bind('<<Drop>>',self.drop)
            root.dnd_bind('<<DropEnter>>',lambda e:self.hover(LIME))
            root.dnd_bind('<<DropLeave>>',lambda e:self.hover('#424c49'))
        if MAC:
            root.createcommand('::tk::mac::Quit',self.close)
            root.bind('<Command-o>',lambda e:self.choose())
            root.bind('<Command-Return>',lambda e:self.act() if not self.busy else None)
            root.bind('<Command-Key-1>',lambda e:self.modes[0].invoke())
            root.bind('<Command-Key-2>',lambda e:self.modes[1].invoke())
        root.bind('<Control-o>',lambda e:self.choose())
        root.bind('<Alt-Key-1>',lambda e:self.modes[0].invoke())
        root.bind('<Alt-Key-2>',lambda e:self.modes[1].invoke())
        root.bind('<Escape>',lambda e:self.stop() if self.busy else None)
        root.bind('<Control-Return>',lambda e:self.act() if not self.busy else None)
        root.protocol('WM_DELETE_WINDOW',self.close)

    def hover(self,color):
        self.zone.config(highlightbackground=color)
        return 'copy'

    def drop(self,event):
        self.hover('#424c49')
        if not self.busy:
            self.load(self.root.tk.splitlist(event.data))
        return 'copy'

    def label(self,parent,text,face=None,fg=INK):
        return tk.Label(parent,text=text,font=face or self.normal,bg=parent['bg'],fg=fg,bd=0,padx=0,pady=0)

    def field(self,parent):
        entry=tk.Entry(parent,font=('Helvetica Neue' if MAC else 'Outfit',-self.px(15)),readonlybackground=parent['bg'],fg=INK,
                       relief='flat',borderwidth=0,highlightthickness=0,state='readonly',width=1,
                       selectbackground=LIME,selectforeground=BG)
        entry.pack(side='left',fill='x',expand=True,padx=self.px(10) if parent['bg']==FIELD else 0)
        return entry

    def show(self,field,value):
        field.configure(state='normal')
        field.delete(0,'end')
        field.insert(0,str(value))
        field.configure(state='readonly')
        field.xview_moveto(1)

    def button(self,parent,text,cmd,primary=False):
        if MAC:
            b=ttk.Button(parent,text=text,command=cmd,takefocus=True)
            b.bind('<Return>',lambda e:b.invoke())
            return b
        b=tk.Button(parent,text=text,command=cmd,font=('Helvetica Neue' if MAC else 'Outfit',-self.px(15),'bold'),
                    bg=LIME if primary else '#31383a',fg=BG if primary else INK,
                    activebackground='#e0fa77' if primary else '#495255',activeforeground=BG if primary else INK,
                    relief='flat',bd=0,padx=self.px(18),pady=self.px(9),cursor='hand2',
                    takefocus=True,highlightthickness=1,highlightcolor=INK,highlightbackground=EDGE)
        b.bind('<Return>',lambda e:b.invoke())
        return b

    def fill(self,fraction):
        self.fraction=fraction
        self.bar.delete('all')
        self.bar.create_rectangle(0,0,self.bar.winfo_width()*fraction,self.px(5),fill=LIME,outline='')

    def update_modes(self):
        studio=self.mode.get()=='studio'
        for i,btn in enumerate(self.modes):
            on = i==int(studio)
            btn.config(text=('✓  ' if on else '')+btn.caption,**({} if MAC else {'fg':LIME if on else INK}),
                       state='disabled' if self.busy or (i and not self.can_tag) else 'normal')
        if not self.can_tag:
            tip='Studio mode requires recognized X3 or ONE RS camera metadata.'
        elif studio:
            tip='Experimental X5 tag on the copy only. Calibration stays intact. Stitching may differ.'
        else:
            tip='Keeps the camera model and metadata unchanged. Studio may ask for a second file.'
        self.hint.config(text=tip,fg='#e8c496' if studio else SOFT)

    def mode_changed(self):
        if self.busy: return
        mode=self.mode.get()
        if mode==self.current_mode: return
        self.preferred_mode=self.current_mode=mode
        self.update_modes()
        if self.paths:
            self.set_dest(self.suggested())
        else:
            self.show(self.location,f'{self.folder_name()} folder beside the originals')

    def folder_name(self):
        return 'Combined - Studio' if self.mode.get()=='studio' else 'Combined'

    def suggested(self):
        orig=self.paths[0]
        dest=self.locations.get(self.mode.get(),orig.parent/self.folder_name()/orig.name)
        if dest.exists():
            base=dest.parent
            i=2
            while dest.exists():
                dest=base/f'{orig.stem} ({i}).insv'
                i+=1
        return dest

    def ready(self):
        self.update_modes()
        self.reset.config(state='normal')
        self.change.config(state='normal' if self.paths else 'disabled')
        self.action.config(text='Combine files',state='normal' if self.paths else 'disabled',
                           **({} if MAC else dict(bg=LIME if self.paths else '#262c2e',disabledforeground='#a2a8a4')))
        self.fill(0)

    def clear(self):
        if self.busy: return
        self.paths=self.dest=self.result=None
        self.locations={}
        self.can_tag=True
        self.preferred_mode=self.current_mode='studio'
        self.mode.set(self.preferred_mode)
        self.loaded.place_forget()
        self.empty.place(relx=.5,rely=.5,anchor='center',relwidth=.96)
        self.show(self.location,f'{self.folder_name()} folder beside the originals')
        self.status.config(text="Both videos keep their original quality. Your source files stay untouched.",fg=SOFT)
        self.ready()
        self.browse.focus_set()

    def choose(self):
        if self.busy: return
        paths=filedialog.askopenfilenames(title='Select either lens or both',filetypes=[('Insta360 video','*.insv')])
        if paths: self.load(paths)

    def load(self,paths):
        if self.busy: return
        try:
            files=pair([Path(f).absolute() for f in paths])
            sizes=[p.stat().st_size for p in files]
            camera,w,h,fps,duration,counts=inspect_pair(files)
        except (OSError,ValueError) as e:
            self.error(e)
            return
        self.locations={}
        self.can_tag=camera in ('Insta360 X3','Insta360 OneRS')
        self.mode.set(self.preferred_mode if self.can_tag else 'original')
        self.current_mode=self.mode.get()
        self.paths=files
        self.camera.config(text=camera.replace('OneRS','ONE RS')[:38] if camera!='Unknown' else 'Unrecognized camera')
        self.empty.place_forget()
        self.loaded.place(relx=.5,rely=.5,anchor='center',relwidth=.92)
        for (field,label),file,size,count in zip(self.rows,files,sizes,counts):
            self.show(field,file.name)
            label.config(text=f'{count:,} frames   /   {size/1e6:,.1f} MB')
        self.summary.config(text=f'{w} × {h} per lens    •    {fps:.2f} fps    •    {duration:.2f} s    •    ≈ {sum(sizes)/1e6:,.0f} MB')
        self.set_dest(self.suggested())
        self.action.focus_set()

    def set_dest(self,path):
        self.dest=path
        self.result=None
        local=path.parent == self.paths[0].parent / self.folder_name()
        self.show(self.location,Path(self.folder_name())/path.name if local else path)
        self.ready()
        self.status.config(text='A new folder will keep the result beside your originals.' if local else 'Ready to combine and verify both lenses.',fg=SOFT)

    def pick_save(self):
        if not self.paths or self.busy: return
        p=filedialog.asksaveasfilename(title='Save a new combined file',initialfile=self.dest.name,
            initialdir=self.dest.parent if self.dest.parent.exists() else self.paths[0].parent,
            defaultextension='.insv',filetypes=[('Insta360 video','*.insv')],confirmoverwrite=False)
        if p:
            if Path(p).exists():
                self.error("That name is already taken. Choose a new file name.")
            else:
                self.locations[self.mode.get()]=Path(p)
                self.set_dest(Path(p))

    def error(self,e):
        messagebox.showerror('Check your files',str(e),parent=self.root)

    def act(self):
        if self.busy: return self.stop()
        if self.result:
            try: reveal(self.result)
            except OSError as e: self.error(e)
            return
        if not self.paths: return
        self.studio=self.mode.get()=='studio'
        self.busy=True
        self.update_modes()
        self.cancel.clear()
        self.reset.config(state='disabled')
        self.change.config(state='disabled')
        self.action.config(text='Cancel',**({} if MAC else {'bg':'#e7e3d6'}))
        self.status.config(text='Checking files…',fg=INK)
        threading.Thread(target=self.worker,daemon=True).start()
        self.root.after(30,self.poll)

    def worker(self):
        try:
            path=combine(self.paths,self.dest,lambda f,m:self.events.put(('progress',f,m)),self.cancel.is_set,studio=self.studio)
            self.events.put(('done',path,''))
        except InterruptedError:
            self.events.put(('cancel',None,''))
        except PermissionError:
            self.events.put(('error',None,'Access denied. Close any apps using the file and choose a writable output folder.'))
        except Exception as e:
            self.events.put(('error',None,str(e)))

    def poll(self):
        latest=None
        while True:
            try: latest=self.events.get_nowait()
            except queue.Empty: break
        if latest:
            kind,value,msg=latest
            if kind=='progress':
                self.fill(value)
                if not self.cancel.is_set():
                    self.status.config(text=f'{msg}   {int(value*100)}%')
            else:
                self.busy=False
                if self.closing: return self.root.destroy()
                self.ready()
                if kind=='done':
                    self.result=value
                    self.fill(1)
                    self.status.config(text='All streams verified. Saved with the X5 tag.' if self.studio else 'All streams verified. Original metadata preserved.',fg=LIME)
                    self.action.config(text='Show in folder')
                elif kind=='cancel':
                    self.status.config(text='Cancelled. No file was saved.',fg=SOFT)
                else:
                    self.status.config(text='Couldn’t combine these files. Check the pair or save location.',fg='#ffbc98')
                    self.error(msg)
                return
        self.root.after(40,self.poll)

    def stop(self):
        self.cancel.set()
        self.action.config(state='disabled')
        self.status.config(text='Cancelling…')

    def close(self):
        if self.busy:
            self.closing=True
            self.stop()
        else:
            self.root.destroy()


def create():
    if sys.platform=='win32':
        ctypes.windll.user32.SetProcessDPIAware()
        for path in ASSETS.rglob('*.ttf'):
            ctypes.windll.gdi32.AddFontResourceExW(str(path),16,0)
    if MAC:
        class MacRoot(tk.Tk, TkinterDnD.DnDWrapper):
            pass
        root=MacRoot()
        style=ttk.Style(root)
        style.theme_use('clam')
        style.configure('TButton',background=FIELD,foreground=INK,padding=(12,8),font=('Helvetica Neue',-15,'bold'))
        style.map('TButton',background=[('active','#353e42')],foreground=[('disabled',SOFT)])
        style.configure('TRadiobutton',background=FIELD,foreground=INK,padding=(6,8),font=('Helvetica Neue',-14,'bold'))
        style.map('TRadiobutton',background=[('selected','#26301c'),('active','#353e42')],
                  foreground=[('disabled',SOFT),('selected',LIME)])
        try:
            TkinterDnD.require(root)
        except (RuntimeError, tk.TclError):
            return App(root, drag_enabled=False)
        return App(root)
    return App(TkinterDnD.Tk())


if __name__=='__main__':
    app=create()
    if len(sys.argv)>1:
        app.root.after(100,lambda:app.load(sys.argv[1:]))
    app.root.mainloop()
