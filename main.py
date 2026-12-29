"""Realme 5i Control Center — desktop UI for an authorized Android device."""
import os, sys, re, time, tempfile, posixpath, ipaddress
from pathlib import Path
from datetime import datetime
from threading import Event
from PySide6.QtCore import Qt, QSize, QThread, Signal, Slot, QProcess, QTimer, QSettings, QSortFilterProxyModel, QItemSelectionModel, QUrl
from PySide6.QtGui import QStandardItemModel, QStandardItem, QPixmap, QDesktopServices, QPalette, QColor
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QLineEdit,QListWidget,QListView,QTableView,QStackedWidget,QSplitter,QComboBox,QProgressBar,QFileDialog,QMessageBox,QStyle,QAbstractItemView,QHeaderView,QInputDialog,QFrame,QSizePolicy)
import backend as b

ROLE = int(Qt.ItemDataRole.UserRole)+1
SORT = ROLE+1
PROFILES = {'High Quality':('8M','20'), 'Maximum Performance':('12M','10')}

class Worker(QThread):
    success = Signal(object)
    failure = Signal(str)
    progress = Signal(int)
    message = Signal(str)
    def __init__(self, fn):
        super().__init__()
        self.fn=fn; self.stop=Event()
    def run(self):
        try: self.success.emit(self.fn(self.stop,self.progress.emit,self.message.emit))
        except Exception as exc: self.failure.emit(str(exc))

class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings=QSettings('RealmeTools','ControlCenter')
        self.host=self.settings.value('host','192.168.43.1:5555')
        self.dest=Path(self.settings.value('destination',str(Path.home()/'Downloads'/'Realme 5i')))
        self.path='/sdcard/Download'; self.history=[]; self.entries=[]
        self.worker=None; self.refresh_after_job=False; self.preview_dir=tempfile.TemporaryDirectory(prefix='realme-preview-')
        self.mirror=None; self.mirror_wanted=False; self.retries=0; self.mirror_log=''
        self.setWindowTitle('Realme 5i Control Center'); self.resize(1200,740)
        self.setMinimumSize(850,560)
        central=QWidget(); self.setCentralWidget(central)
        root=QVBoxLayout(central); root.setContentsMargins(18,16,18,12); root.setSpacing(12)
        top=QHBoxLayout(); root.addLayout(top)
        brand=QVBoxLayout(); title=QLabel('Realme 5i'); title.setObjectName('title'); brand.addWidget(title)
        sub=QLabel('Control Center  /  Wireless Android companion'); sub.setObjectName('muted'); brand.addWidget(sub)
        top.addLayout(brand); top.addStretch()
        self.status=QLabel('Not connected'); self.status.setObjectName('tag'); top.addWidget(self.status)
        self.host_label=QLabel(self.host); top.addWidget(self.host_label)
        self.host_button=self.button('Address…',self.change_host,top)
        self.connect_button=self.button('Connect',self.refresh,top,True)
        self.theme=QComboBox(); self.theme.addItems(['System','Light','Dark']); self.theme.setCurrentText(self.settings.value('theme','System')); top.addWidget(self.theme)
        self.theme.currentTextChanged.connect(self.apply_theme)
        strip=QHBoxLayout(); root.addLayout(strip)
        label=QLabel('Screen mirroring'); label.setObjectName('section'); strip.addWidget(label)
        self.profile=QComboBox(); self.profile.addItems(list(PROFILES)); strip.addWidget(self.profile)
        self.mirror_button=self.button('Start mirroring',self.toggle_mirror,strip,True)
        self.mirror_state=QLabel('60 FPS · native resolution'); self.mirror_state.setObjectName('muted'); strip.addWidget(self.mirror_state)
        strip.addStretch()
        self.auto_button=self.button('Auto Detect Hotspot IP',self.auto_detect,strip)
        self.auto_button.setToolTip('Use only when the Mac is connected to the Realme 5i personal hotspot.')
        self.button('Help',self.help,strip)
        split=QSplitter(); root.addWidget(split,1)
        sidebar=QWidget(); side=QVBoxLayout(sidebar); side.setContentsMargins(10,12,10,10)
        heading=QLabel('PHONE STORAGE'); heading.setObjectName('section'); side.addWidget(heading)
        self.locations=QListWidget(); self.locations.setObjectName('locations')
        self.location_paths=['/sdcard','/sdcard/Download','/sdcard/Documents','/sdcard/DCIM/Camera','/sdcard/Pictures','/sdcard/Movies','/sdcard/Music']
        for label in ['Internal storage','Downloads','Documents','Camera','Pictures','Videos','Music']:
            self.locations.addItem(label)
        self.locations.setCurrentRow(1)
        self.locations.itemClicked.connect(lambda _:self.navigate(self.location_paths[self.locations.currentRow()]))
        side.addWidget(self.locations); side.addStretch()
        self.button('Local downloads…',self.open_dest,side)
        self.button('Change destination…',self.change_dest,side)
        sidebar.setMaximumWidth(220); sidebar.setMinimumWidth(165); split.addWidget(sidebar)
        main=QWidget(); content=QVBoxLayout(main); content.setContentsMargins(8,0,8,0)
        nav=QHBoxLayout(); content.addLayout(nav)
        self.back_button=self.button('←',self.go_back,nav); self.up_button=self.button('↑',self.go_up,nav)
        self.refresh_button=self.button('Refresh',self.refresh,nav)
        self.breadcrumb=QLabel(self.path); self.breadcrumb.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse); nav.addWidget(self.breadcrumb,1)
        self.view_button=self.button('Grid',self.switch_view,nav)
        self.search=QLineEdit(); self.search.setPlaceholderText('Search current folder'); self.search.setClearButtonEnabled(True); content.addWidget(self.search)
        self.model=QStandardItemModel(0,3); self.model.setHorizontalHeaderLabels(['Name','Size','Modified'])
        self.proxy=QSortFilterProxyModel(); self.proxy.setSourceModel(self.model); self.proxy.setFilterKeyColumn(0); self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive); self.proxy.setSortRole(SORT)
        self.search.textChanged.connect(self.proxy.setFilterFixedString)
        self.stack=QStackedWidget(); content.addWidget(self.stack,1)
        self.table=QTableView(); self.table.setModel(self.proxy); self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows); self.table.setSortingEnabled(True)
        self.table.verticalHeader().hide(); self.table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch); self.table.setColumnWidth(1,90); self.table.setColumnWidth(2,145)
        self.table.setAlternatingRowColors(True); self.table.setShowGrid(False); self.table.sortByColumn(0,Qt.SortOrder.AscendingOrder); self.stack.addWidget(self.table)
        self.grid=QListView(); self.grid.setModel(self.proxy); self.grid.setViewMode(QListView.ViewMode.IconMode); self.grid.setIconSize(QSize(48,48)); self.grid.setGridSize(QSize(140,100)); self.grid.setResizeMode(QListView.ResizeMode.Adjust); self.grid.setMovement(QListView.Movement.Static); self.grid.setWordWrap(True); self.stack.addWidget(self.grid)
        self.selection=QItemSelectionModel(self.proxy,self)
        for view in (self.table,self.grid):
            view.setSelectionModel(self.selection); view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection); view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            view.doubleClicked.connect(self.activate_entry)
        self.selection.selectionChanged.connect(self.update_selection)
        self.count=QLabel('Connect to browse phone files.'); self.count.setObjectName('muted'); content.addWidget(self.count)
        actions=QHBoxLayout(); content.addLayout(actions)
        self.download_button=self.button('Download selected',self.download,actions,True)
        self.upload_button=self.button('Upload files…',self.upload,actions)
        actions.addStretch()
        split.addWidget(main)
        preview=QWidget(); p=QVBoxLayout(preview); p.setContentsMargins(10,12,10,10)
        h=QLabel('DETAILS'); h.setObjectName('section'); p.addWidget(h)
        self.thumb=QLabel('Select a file'); self.thumb.setAlignment(Qt.AlignmentFlag.AlignCenter); self.thumb.setMinimumHeight(190); self.thumb.setWordWrap(True); self.thumb.setObjectName('preview')
        p.addWidget(self.thumb)
        self.details=QLabel('Select a file to see its size and modified date.'); self.details.setWordWrap(True); p.addWidget(self.details)
        self.preview_button=self.button('Preview / Open',self.preview,p)
        p.addStretch(); preview.setMinimumWidth(190); preview.setMaximumWidth(265); split.addWidget(preview)
        split.setSizes([190,720,230]); split.setStretchFactor(1,1)
        bottom=QHBoxLayout(); root.addLayout(bottom)
        self.activity=QLabel('Ready'); bottom.addWidget(self.activity,1)
        self.progress=QProgressBar(); self.progress.setMaximumWidth(200); self.progress.hide(); bottom.addWidget(self.progress)
        self.cancel_button=self.button('Cancel transfer',self.cancel,bottom); self.cancel_button.hide()
        self.apply_theme(self.theme.currentText()); self.update_selection()
        QTimer.singleShot(100,self.refresh)

    def button(self,text,callback,layout,primary=False):
        x=QPushButton(text); x.clicked.connect(callback)
        if primary: x.setObjectName('primary')
        layout.addWidget(x); return x

    def apply_theme(self,mode):
        self.settings.setValue('theme',mode)
        app=QApplication.instance()
        if mode=='System':
            app.setPalette(self.system_palette)
            dark=self.system_palette.color(QPalette.ColorRole.Window).lightness()<128
        else:
            dark=mode=='Dark'; palette=QPalette()
            colors={'Window':'#181e28','WindowText':'#edf2f8','Base':'#222a37','AlternateBase':'#27313f','Text':'#edf2f8','Button':'#293545','ButtonText':'#edf2f8','Highlight':'#297bde','HighlightedText':'#ffffff','PlaceholderText':'#a2afc2'} if dark else {'Window':'#f1f4f8','WindowText':'#202a38','Base':'#ffffff','AlternateBase':'#f7f9fc','Text':'#202a38','Button':'#ffffff','ButtonText':'#202a38','Highlight':'#236cce','HighlightedText':'#ffffff','PlaceholderText':'#67778b'}
            for role,c in colors.items(): palette.setColor(getattr(QPalette.ColorRole,role),QColor(c))
            app.setPalette(palette)
        bg='#181e28' if dark else '#f1f4f8'; panel='#222a37' if dark else '#ffffff'; border='#3b495c' if dark else '#d8e0eb'; muted='#a2afc2' if dark else '#67778b'; text='#edf2f8' if dark else '#202a38'
        self.setStyleSheet(f"""
        QMainWindow {{background:{bg};}} QWidget {{color:{text}; font-size:13px;}}
        QLabel#title {{font-size:26px; font-weight:750;}}
        QLabel#muted {{color:{muted};}} QLabel#section {{font-size:11px; font-weight:700; color:{muted};}}
        QLabel#tag {{background:{panel}; border:1px solid {border}; border-radius:10px; padding:6px 10px;}}
        QPushButton, QComboBox, QLineEdit {{background:{panel};border:1px solid {border};border-radius:8px;padding:7px 10px;}}
        QPushButton:hover {{border-color:#3986df;}} QPushButton:disabled {{color:{muted};}}
        QPushButton#primary {{background:#246ac3;color:white;font-weight:600;border-color:#246ac3;}}
        QPushButton#primary:disabled {{background:{border};color:{muted};}}
        QListWidget,QListView,QTableView {{background:{panel};border:1px solid {border};border-radius:8px;}}
        QListWidget::item {{padding:9px;border-radius:5px;}} QTableView::item {{padding:4px;}}
        QHeaderView::section {{background:{panel};padding:7px;border:0;border-bottom:1px solid {border};font-weight:600;}}
        QLabel#preview {{background:{panel};border:1px solid {border};border-radius:10px;color:{muted};}}
        QProgressBar {{background:{panel};border:1px solid {border};border-radius:6px;text-align:center;}} QProgressBar::chunk {{background:#3986df;border-radius:5px;}}
        """)

    def help(self):
        QMessageBox.information(self,'Connection help','Keep your phone on a trusted hotspot/network. On your Realme hotspot, press Auto Detect Hotspot IP. If both devices are on another Wi-Fi, use Address… to enter the new phone Wi-Fi IP:5555. After phone restart, connect USB once and run scrcpy --tcpip in Terminal. Closing this app does not disable wireless ADB. Android 10 does not support scrcpy audio forwarding. Both physical screens remain usable.')

    def auto_detect(self):
        if self.worker or self.mirror_wanted: return
        if QMessageBox.question(self,'Auto Detect Hotspot IP','Is your MacBook connected directly to your Realme 5i personal hotspot? This will check only the default gateway on port 5555.') != QMessageBox.StandardButton.Yes: return
        def work(stop,progress,message):
            return b.detect_hotspot()
        def done(host):
            self.host=host; self.settings.setValue('host',host); self.host_label.setText(host)
            self.path='/sdcard/Download'; self.history=[]; self.search.clear(); self.locations.setCurrentRow(1)
            self.status.setText('Connected'); self.activity.setText(f'Detected Realme 5i at {host}')
            self.refresh_after_job=True
        self.start_job(work,done,'Detecting Realme hotspot and verifying ADB…')

    def change_host(self):
        if self.worker or self.mirror_wanted: return
        val,ok=QInputDialog.getText(self,'Phone connection','Phone IPv4 address, optionally with :port',text=self.host)
        if not ok:return
        val=val.strip()
        try:
            ip,_,port=val.partition(':'); ipaddress.IPv4Address(ip); port=int(port or 5555)
            if not 1<=port<=65535:raise ValueError()
        except ValueError:
            QMessageBox.warning(self,'Invalid address','Enter an IPv4 address such as 192.168.43.1:5555.'); return
        self.host=f'{ip}:{port}';self.settings.setValue('host',self.host);self.host_label.setText(self.host)
        self.path='/sdcard/Download';self.history=[];self.refresh()

    def open_dest(self):
        self.dest.mkdir(parents=True,exist_ok=True); QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.dest)))
    def change_dest(self):
        folder=QFileDialog.getExistingDirectory(self,'Choose download destination',str(self.dest))
        if folder:self.dest=Path(folder);self.settings.setValue('destination',folder)
    def navigate(self,path):
        if self.worker:return
        if path!=self.path:self.history.append(self.path);self.path=path
        self.search.clear();self.refresh()
    def go_back(self):
        if not self.worker and self.history:self.path=self.history.pop();self.search.clear();self.refresh()
    def go_up(self):
        if self.path!='/sdcard':self.navigate(posixpath.dirname(self.path))
    def switch_view(self):
        self.stack.setCurrentIndex(1-self.stack.currentIndex()); self.view_button.setText('List' if self.stack.currentIndex() else 'Grid')

    def start_job(self,fn,done,label,transfer=False,failed=None):
        if self.worker:return
        self.activity.setText(label);self.progress.setRange(0,0);self.progress.show()
        self.cancel_button.setVisible(transfer)
        self.worker=Worker(fn);w=self.worker
        self.job_done=done; self.job_failed=failed; self.job_preview=None
        w.success.connect(self.job_succeeded,Qt.ConnectionType.QueuedConnection);w.failure.connect(self.job_failed_slot,Qt.ConnectionType.QueuedConnection)
        w.progress.connect(self.set_progress);w.message.connect(self.activity.setText)
        w.finished.connect(self.finish_job);self.set_busy(True);w.start()

    @Slot(object)
    def job_succeeded(self,value):
        if self.job_done:self.job_done(value)
    @Slot(str)
    def job_failed_slot(self,err):
        self.activity.setText('Action failed')
        if self.job_failed:self.job_failed(err)
        QMessageBox.warning(self,'Realme 5i',err)
    @Slot(int)
    def set_progress(self,v):
        self.progress.setRange(0,100) if v>=0 else self.progress.setRange(0,0)
        if v>=0:self.progress.setValue(v)
    @Slot()
    def finish_job(self):
        w=self.worker;self.worker=None
        if w:w.deleteLater()
        self.progress.hide();self.cancel_button.hide();self.set_busy(False)
        if self.refresh_after_job:
            self.refresh_after_job=False; QTimer.singleShot(0,self.refresh)
        if self.job_preview is not None:
            self.thumb.setPixmap(self.job_preview.scaled(self.thumb.size()-QSize(12,12),Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
            self.job_preview=None
    def set_busy(self,yes):
        for item in (self.host_button,self.connect_button,self.locations,self.back_button,self.up_button,self.refresh_button):item.setEnabled(not yes)
        self.host_button.setEnabled(not yes and not self.mirror_wanted)
        self.auto_button.setEnabled(not yes and not self.mirror_wanted)
        self.mirror_button.setEnabled(not yes or self.mirror_wanted)
        self.upload_button.setEnabled(not yes and self.status.text()=='Connected')
        self.table.setEnabled(not yes); self.grid.setEnabled(not yes)
        self.update_selection()
    def cancel(self):
        if self.worker:self.worker.stop.set();self.activity.setText('Cancelling…')

    def refresh(self):
        if self.worker:return
        path=self.path;host=self.host;self.status.setText('Connecting…');self.breadcrumb.setText(path)
        self.model.removeRows(0,self.model.rowCount());self.entries=[]
        def work(stop,progress,message):
            b.connect(host);return b.list_dir(host,path)
        def done(entries):
            self.status.setText('Connected');self.entries=entries;self.fill(entries);self.activity.setText('Folder loaded')
        def failed(err):
            self.status.setText('Unavailable');self.count.setText('Could not load this folder. Try another location or reconnect.')
        self.start_job(work,done,'Connecting and loading folder…',failed=failed)

    def icon(self,e):
        st=QApplication.style()
        return st.standardIcon(QStyle.StandardPixmap.SP_DirIcon if e.folder else QStyle.StandardPixmap.SP_FileIcon)
    def fill(self,entries):
        self.model.removeRows(0,self.model.rowCount())
        for e in sorted(entries,key=lambda x:(not x.folder,x.name.casefold())):
            try: date=datetime.fromtimestamp(e.modified).strftime('%d %b %Y %H:%M')
            except (ValueError,OSError,OverflowError):date='—'
            items=[QStandardItem(self.icon(e),e.name),QStandardItem('—' if e.folder else b.size_text(e.size)),QStandardItem(date)]
            for item,sort in zip(items,[('0' if e.folder else '1')+e.name.casefold(),e.size,e.modified]):
                item.setData(e,ROLE);item.setData(sort,SORT);item.setEditable(False)
            self.model.appendRow(items)
        self.count.setText(f'{len(entries)} items');self.update_selection()

    def selected(self):
        # Icon-view selections may select only column 0; deduplicate rows.
        rows={i.row() for i in self.selection.selectedIndexes()}
        return [self.proxy.index(row,0).data(ROLE) for row in sorted(rows)]
    def update_selection(self,*_):
        es=self.selected(); files=[e for e in es if not e.folder]
        self.download_button.setEnabled(bool(files) and not self.worker)
        self.preview_button.setEnabled(len(es)==1 and bool(files) and not self.worker)
        self.thumb.clear()
        if len(es)==1:
            e=es[0];self.thumb.setPixmap(self.icon(e).pixmap(66,66)); self.details.setText(e.name+'\n\n'+('Folder' if e.folder else b.size_text(e.size)))
        else:
            self.thumb.setText(f'{len(es)} selected' if es else 'Select a file');self.details.setText('Only selected files are transferred. Open folders to browse their contents.')
        if hasattr(self,'count'):self.count.setText(f'{self.proxy.rowCount()} items · {len(es)} selected')
    def activate_entry(self,index):
        e=index.data(ROLE)
        if e and e.folder:self.navigate(b.remote_join(self.path,e.name))
        elif e:self.preview()

    def download(self):
        es=[e for e in self.selected() if not e.folder]
        if not es:return
        host=self.host;path=self.path;dest=self.dest
        def work(stop,progress,message):
            b.connect(host);done=[]
            for i,e in enumerate(es,1):
                if stop.is_set():raise RuntimeError('Transfer cancelled. Completed files remain in Downloads.')
                message(f'Downloading {i}/{len(es)}: {e.name}');progress(-1)
                done.append(b.pull_file(host,b.remote_join(path,e.name),dest,stop,progress,message))
            return done
        def done(paths):
            self.activity.setText(f'{len(paths)} file(s) downloaded');self.open_dest()
        self.start_job(work,done,'Starting download…',True)

    def upload(self):
        files,_=QFileDialog.getOpenFileNames(self,'Select files to send')
        if not files:return
        host=self.host;path=self.path
        def work(stop,progress,message):
            b.connect(host);out=[]
            for i,f in enumerate(files,1):
                if stop.is_set():raise RuntimeError('Transfer cancelled. Completed files remain on your phone.')
                message(f'Uploading {i}/{len(files)}: {Path(f).name}');progress(-1)
                out.append(b.push_file(host,f,path,stop,progress,message))
            return out
        def done(out):
            self.activity.setText(f'{len(out)} file(s) uploaded');QTimer.singleShot(200,self.refresh)
        self.start_job(work,done,'Starting upload…',True)

    def preview(self):
        es=self.selected()
        if len(es)!=1 or es[0].folder:return
        e=es[0]
        if e.size>30*1024*1024:
            if QMessageBox.question(self,'Large preview','This file exceeds 30 MB. Download a temporary copy to open it?')!=QMessageBox.StandardButton.Yes:return
        host=self.host;remote=b.remote_join(self.path,e.name);dest=self.preview_dir.name
        def work(stop,progress,message):
            b.connect(host);return b.pull_file(host,remote,dest,stop,progress,message)
        def done(path):
            ext=path.suffix.lower(); pix=QPixmap()
            if ext in ('.png','.jpg','.jpeg','.webp','.bmp','.gif'):pix.load(str(path))
            elif ext=='.pdf':
                try:
                    from PySide6.QtPdf import QPdfDocument
                    doc=QPdfDocument(self)
                    doc.load(str(path))
                    if doc.pageCount():
                        size=doc.pagePointSize(0);pix=QPixmap.fromImage(doc.render(0,QSize(400,max(1,int(400*size.height()/size.width())))))
                    doc.close();doc.deleteLater()
                except Exception:pass
            self.activity.setText('Preview ready')
            # QtPdf renders first page when supported. Otherwise use the system viewer.
            if not pix.isNull():
                self.job_preview=pix
                if ext=='.pdf': QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
            elif ext in ('.apk','.app','.command','.sh','.exe','.dmg','.pkg','.jar','.bat','.py'):
                QMessageBox.information(self,'Preview unavailable','Executable files are not opened automatically. Use Download selected if you trust the file.')
            elif ext in ('.pdf','.txt','.csv','.docx','.xlsx','.pptx','.mp4','.mp3','.m4a','.mov','.wav'):
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
            else: QMessageBox.information(self,'Preview unavailable','No preview for this format. Use Download selected.')
        self.start_job(work,done,'Fetching temporary preview…',True)

    def toggle_mirror(self):
        if self.mirror_wanted:
            self.mirror_wanted=False;self.mirror_button.setText('Start mirroring');self.profile.setEnabled(True);self.host_button.setEnabled(not self.worker);self.auto_button.setEnabled(not self.worker)
            if self.mirror and self.mirror.state()!=QProcess.ProcessState.NotRunning:self.mirror.terminate()
            self.mirror_state.setText('Stopped');return
        self.mirror_wanted=True;self.retries=0;self.mirror_button.setText('Stop mirroring');self.profile.setEnabled(False);self.host_button.setEnabled(False);self.auto_button.setEnabled(False)
        self.launch_mirror()
    def launch_mirror(self):
        if not self.mirror_wanted:return
        rate,buffer=PROFILES[self.profile.currentText()]
        p=QProcess(self);self.mirror=p;self.mirror_log=''
        env=p.processEnvironment()
        from PySide6.QtCore import QProcessEnvironment
        env=QProcessEnvironment.systemEnvironment();env.insert('PATH','/opt/homebrew/bin:/usr/local/bin:'+os.environ.get('PATH',''));p.setProcessEnvironment(env)
        p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        p.readyReadStandardOutput.connect(lambda:self.read_mirror(p))
        p.finished.connect(lambda code,status:self.mirror_finished(p,code))
        p.errorOccurred.connect(lambda err:self.mirror_error(p,err))
        self.mirror_state.setText('Connecting…' if not self.retries else f'Reconnecting ({self.retries}/5)…')
        p.started.connect(lambda:self.mirror_state.setText('Mirroring · 60 FPS max'))
        p.start(b.SCRCPY,[f'--tcpip={self.host}','--no-audio','--max-size=1600','--max-fps=60',f'--video-bit-rate={rate}',f'--video-buffer={buffer}','--video-codec=h264','--window-title=Realme 5i','--always-on-top'])
    def read_mirror(self,p):
        if self.mirror is p:self.mirror_log=(self.mirror_log+bytes(p.readAllStandardOutput()).decode(errors='replace'))[-4000:]
    def mirror_error(self,p,err):
        if p is self.mirror and err==QProcess.ProcessError.FailedToStart:
            self.mirror_finished(p,1)
    def mirror_finished(self,p,code):
        if p is not self.mirror:return
        self.read_mirror(p);self.mirror=None;p.deleteLater()
        if not self.mirror_wanted or code==0:
            self.mirror_wanted=False;self.mirror_button.setText('Start mirroring');self.profile.setEnabled(True);self.host_button.setEnabled(not self.worker);self.auto_button.setEnabled(not self.worker);self.mirror_state.setText('Stopped');return
        self.retries+=1
        if self.retries<=5:
            self.mirror_state.setText(f'Reconnecting ({self.retries}/5)…');QTimer.singleShot(300,self.launch_mirror)
        else:
            self.mirror_wanted=False;self.mirror_button.setText('Start mirroring');self.profile.setEnabled(True);self.host_button.setEnabled(not self.worker);self.auto_button.setEnabled(not self.worker);self.mirror_state.setText('Disconnected')
            QMessageBox.warning(self,'Mirroring ended',self.mirror_log[-1500:] or 'Check wireless ADB and your network.')
    def closeEvent(self,event):
        if self.worker:
            self.cancel();event.ignore();QTimer.singleShot(300,self.close);return
        self.mirror_wanted=False
        if self.mirror and self.mirror.state()!=QProcess.ProcessState.NotRunning:
            self.mirror.terminate()
            if not self.mirror.waitForFinished(1000):self.mirror.kill();self.mirror.waitForFinished(1000)
        self.preview_dir.cleanup();event.accept()

def main():
    app=QApplication(sys.argv);app.setApplicationName('Realme 5i Control Center'); app.setStyle('Fusion')
    Window.system_palette=QPalette(app.palette())
    window=Window();window.show();sys.exit(app.exec())

if __name__=='__main__':main()
