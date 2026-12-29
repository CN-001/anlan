from pathlib import Path
import sys
from PySide6.QtWidgets import *
from PySide6.QtCore import *
from PySide6.QtGui import *
from app.icons import icon
from app.views import Map,Chart
from application.studio_store import open_studio
from app.history import History
from app.section_editor import Editor
from app.reach import Reach
from app.quality import report
from domain.project import ROOT,Project

def panel(horizontal=False,gap=0,pad=0):
    w=QWidget()
    l=(QHBoxLayout if horizontal else QVBoxLayout)(w)
    l.setSpacing(gap);l.setContentsMargins(*([pad]*4))
    return w,l

def label(s,style='',height=0):
    w=QLabel(s);w.setStyleSheet(style)
    if height:w.setFixedHeight(height)
    return w

head='background:#edf2f7;color:#284864;font-weight:600;padding-left:12px;border-bottom:1px solid #d7e0ea'
dark='background:#153650;color:white;padding:0 12px'
blue='background:#096eae;color:white;border:none;padding:8px 16px;font-weight:600'
class Studio(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('水利工程工作台   ·   M2.22')
        self.setWindowIcon(icon('logo'))

        self.data,self.project=open_studio(ROOT);m=self.data;self.idx=30;rgb=m.rgb;self.relief=QImage(rgb.data,rgb.shape[1],rgb.shape[0],rgb.strides[0],QImage.Format_RGB888).copy()
        root,v=panel();self.setCentralWidget(root)
        title,t=panel(True);title.setStyleSheet(dark);title.setFixedHeight(38)
        logo=QLabel();logo.setPixmap(icon('logo').pixmap(28,28));t.addWidget(logo)
        t.addWidget(label('水利工程工作台','font-size:15px;font-weight:600;padding:0'))
        t.addWidget(label('   /    Muncie     ·     White River    /    方案  P01','color:#d9ebfa'))
        t.addStretch();t.addWidget(label('工程版本管理     M2.22     │     本地工作空间','color:#b4d8ed'));v.addWidget(title)
        self.tabs=QTabBar();self.tabs.setExpanding(False)
        for name in ['工程','地图','断面建模','成果分析','数据表','交付检查']:self.tabs.addTab(name)
        v.addWidget(self.tabs)
        ribbon,r=panel(True);ribbon.setFixedHeight(97)
        self.ribbonPages=QStackedWidget()
        compact,small=panel(True,4,4)
        self.ribbonPages.addWidget(ribbon);self.ribbonPages.addWidget(compact)
        self.ribbonPages.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        self.ribbonPages.setMinimumWidth(0)
        v.addWidget(self.ribbonPages)
        self.tabs.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        self.map=Map(self)
        go=self.tabs.setCurrentIndex
        def group(name,items):
            specs=[entry for item in items for entry in (item if isinstance(item,list) else [item])]
            popup=QToolButton()
            popup.setText(name);popup.setIcon(icon(specs[0][0]))
            popup.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            popup.setPopupMode(QToolButton.InstantPopup)
            menu=QMenu(popup)
            for key,title,callback in specs:
                menu.addAction(icon(key),title).triggered.connect(lambda checked=False,fn=callback:fn())
            popup.setMenu(menu);popup.setMinimumHeight(38);small.addWidget(popup)
            block,b=panel(False,0,3);row,h=panel(True,2)
            for spec in items:
                if isinstance(spec,list):
                    stack,l=panel()
                    for sub in spec:l.addWidget(self.tool(sub,True))
                    h.addWidget(stack)
                else:h.addWidget(self.tool(spec))
            b.addWidget(row,1);cap=label(name,'color:#5a7085;font-size:11px',18);cap.setAlignment(Qt.AlignCenter);b.addWidget(cap)
            r.addWidget(block);r.addWidget(label('','background:#dae1e9;max-width:1px',78))
        group('模型与计算',[[('map','河网测量',self.survey),('folder','导入河网',self.import_network)],('edit','断面建模',self.editor),('run','全河道',self.reach)])
        group('工作空间',[[('folder','归档工程',lambda:self.tree_io(True)),('db','导出工程',lambda:self.tree_io(False))],('folder','工程版本',lambda:go(0)),('db','数据表',lambda:go(4))])
        group('地图导航',[('home','全图',self.home),('zoom','定位断面',self.locate),[('map','放大一级',lambda:self.zoom(.7)),('map','缩小一级',lambda:self.zoom(1.43))]])
        group('图层可见性',[('layers','全部显示',self.allLayers),[('river','河道中心线',lambda:self.toggle(1)),('line','河道断面线',lambda:self.toggle(2))]])
        group('几何与属性',[('cross','原始断面',lambda:go(2)),('edit','编辑糙率',lambda:self.boxes[0].setFocus()),[('select','上一断面',lambda:self.select(self.idx-1)),('select','下一断面',lambda:self.select(self.idx+1))]])
        group('计算与分析',[('run','精度回归',self.run),('chart','水位过程',lambda:go(3)),('check','交付检查',lambda:go(5))])
        r.addStretch();small.addStretch()
        frame=self.frame=QMainWindow();v.addWidget(frame,1)
        def dock(title,widget,area,width):
            d=QDockWidget(title,frame);d.setObjectName(title)
            d.setAllowedAreas(Qt.LeftDockWidgetArea|Qt.RightDockWidgetArea)
            scroll=QScrollArea();scroll.setFrameShape(QFrame.NoFrame);scroll.setWidgetResizable(True);scroll.setWidget(widget)
            d.setWidget(scroll);d.setMinimumWidth(width)
            frame.addDockWidget(area,d)
            return d
        left,l=panel();left.setMinimumWidth(184)

        self.tree=tree=QTreeWidget();tree.setHeaderHidden(True);tree.setIndentation(16)
        l.addWidget(tree);self.nodes=[]
        def node(parent,k,s):
            a=QTreeWidgetItem(parent,[s]);a.setIcon(0,icon(k));a.setExpanded(True);return a
        fixed=QTreeWidget();fixed.setHeaderHidden(True);fixed.setIndentation(15);fixed.setFixedHeight(154);l.insertWidget(0,fixed)
        project=node(fixed,'folder','Muncie  /  P01')
        layers=node(project,'layers','地图图层')
        for k,s in [('map','地形晕渲  ·  DEM'),('river','White River'),('line','横断面  (61)')]:
            a=node(layers,k,s);a.setCheckState(0,Qt.Checked);self.nodes.append(a)
        xs=node(tree,'cross','断面索引')
        self.rows=[node(xs,'cross','RS  '+str(x)) for x in m.rs]
        fixed.itemChanged.connect(self.layers)
        tree.itemClicked.connect(lambda a,c:self.select(self.rows.index(a)) if a in self.rows else None)
        self.stack=QStackedWidget();frame.setCentralWidget(self.stack);self.stack.setMinimumSize(300,220);self.stack.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        self.info=History(self);self.stack.addWidget(self.info)

        self.profile=Chart(self,True);self.series=Chart(self)
        for i,widget in enumerate([self.map,Chart(self,True),self.series]):
            page,p=panel();self.stack.addWidget(page)
            p.addWidget(label(['  地图   /   White River      ·      Muncie 地形与河道','  横断面    /    高程 (m)   ·   水平距离 (m)','  水位过程    /    水位 (m)   ·   模拟历时 (h)'][i],head,34))
            p.addWidget(widget,3)
            if i==0:
                self.caption=label('',head,32);p.addWidget(self.caption);p.addWidget(self.profile,1)
            else:
                table=QTableWidget();table.setEditTriggers(QAbstractItemView.NoEditTriggers);table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
                p.addWidget(table,2)
                if i==1:self.xy=table
                else:self.hq=table
        self.table=QTableWidget();self.table.setEditTriggers(QAbstractItemView.NoEditTriggers);self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.stack.addWidget(self.table)
        self.fill(self.table,['河站 RS','最低高程 (m)','最高水位 (m)','最大流量 (m³/s)'],[(rs,min(m.profiles[j][:,1]),max(m.h[:,j]),max(m.q[:,j])) for j,rs in enumerate(m.rs)])
        self.table.cellClicked.connect(lambda j,c:self.select(j))
        self.log=QTextBrowser();self.stack.addWidget(self.log)
        self.log.setHtml(report(ROOT))
        right,d=panel();right.setMinimumWidth(278)
        self.name=label('','color:#125986;font-size:19px;font-weight:bold;padding-left:14px',44);d.addWidget(self.name)
        d.addWidget(label('    White River    /    P01       ·       RAS','color:#64798b',27))
        d.addWidget(label('分区曼宁糙率     n',head,32))
        grid=QGridLayout();grid.setContentsMargins(14,8,14,12);grid.setVerticalSpacing(10);d.addLayout(grid)
        self.boxes=[];self.orig=[]
        for j,s in enumerate(['分区','原值','草案']):grid.addWidget(label(s,'color:#5d7389'),0,j)
        for j,s in enumerate(['左滩地','主河槽','右滩地'],1):
            grid.addWidget(label(s),j,0);a=label('');self.orig.append(a);grid.addWidget(a,j,1)
            x=QDoubleSpinBox();x.setDecimals(5);x.setRange(.00001,10);x.setSingleStep(.001);self.boxes.append(x);grid.addWidget(x,j,2)
        buttons,f=panel(True,6,10);d.addWidget(buttons)
        for s,fn in [('恢复原值',self.reset),('保存草案',self.save)]:
            btn=QPushButton(s);btn.clicked.connect(fn);f.addWidget(btn)
            if s=='保存草案':btn.setStyleSheet(blue)
        self.msg=label('','color:#936119;background:#fff6e1;padding:10px',44);d.addWidget(self.msg)
        d.addWidget(label('原版参考结果     /     24 h',head,34))
        self.stats=label('','padding:12px;line-height:2');d.addWidget(self.stats)
        d.addWidget(Chart(self),1)
        d.addWidget(label('    水位 (m)    ·    原版过程线','color:#57748e',32))
        self.ld=dock('工程内容',left,Qt.LeftDockWidgetArea,210)
        self.rd=dock('断面属性',right,Qt.RightDockWidgetArea,300)
        frame.resizeDocks([self.ld,self.rd],[224,300],Qt.Horizontal)
        for docked,shortcut in [(self.ld,'F7'),(self.rd,'F8')]:
            action=docked.toggleViewAction();action.setShortcut(shortcut);self.addAction(action)
        menu=QToolButton();menu.setText('面板 ▾');menu.setStyleSheet('color:white;padding:5px');menu.setPopupMode(QToolButton.InstantPopup)
        options=QMenu(menu);options.setStyleSheet('QMenu{background:white;color:#20394f;padding:6px}')
        for docked in (self.ld,self.rd):options.addAction(docked.toggleViewAction())
        options.addSeparator()
        options.addAction('还原默认布局',self.reset_panels)
        menu.setMenu(options);t.addWidget(menu)
        QShortcut(QKeySequence('Ctrl+G'),self,activated=self.survey)
        QShortcut(QKeySequence('Ctrl+R'),self,activated=self.reach)
        QShortcut(QKeySequence('Ctrl+E'),self,activated=self.editor)
        QShortcut(QKeySequence('Ctrl+S'),self,activated=self.save)
        status,s=panel(True);status.setStyleSheet(dark);status.setFixedHeight(26);v.addWidget(status)
        self.coord=label('地图坐标    /    ftUS');s.addWidget(self.coord);s.addStretch();s.addWidget(label('NAD83   /   Indiana East (ftUS)       │       HDF 只读      ●    SQLite 本地草案'))
        self.tabs.currentChanged.connect(self.stack.setCurrentIndex);go(0 if '自动恢复' in self.info.detail.text() else 1);self.select(30)
    def tree_io(self,importing):
        from application.bundle220 import capture,restore
        import uuid
        home=ROOT/'archives'
        try:
            if importing:
                src=QFileDialog.getOpenFileName(self,'选择独立工程目录内的入口文件','','HEC (*.hms *.prj)')[0]
                if not src:return
                if QMessageBox.question(self,'归档范围','将复制入口所在目录及所有子目录。外部引用不会打包。继续？')!=QMessageBox.Yes:return
                store=home/(Path(src).stem+'-'+uuid.uuid4().hex[:10])
                _,meta=capture(src,store)
                msg=f"已校验 {len(meta['files'])} 个文件，归档于 {store}"
            else:
                store=QFileDialog.getExistingDirectory(self,'选择归档版本目录',str(home))
                if not store:return
                dest=QFileDialog.getExistingDirectory(self,'选择导出父目录')
                if not dest:return
                msg=str(restore(store,Path(dest)/Path(store).name))
            QMessageBox.information(self,'工程文件交换',msg)
        except Exception as exc:QMessageBox.warning(self,'工程交换失败',str(exc))

    def import_network(self):
        from app.gis220 import SurveyGIS
        SurveyGIS.open_data(self)
    def survey(self):
        from app.gis220 import SurveyGIS
        try:SurveyGIS(self).exec()
        except Exception as exc:QMessageBox.critical(self,'空间工程',str(exc))
    def reach(self):
        if self.changed():
            if QMessageBox.question(self,'未保存草案','保存当前糙率后进入全河道工作区？')!=QMessageBox.Yes:return
            self.save()
            if self.changed():return
        try:Reach(self).exec()
        except Exception as exc:QMessageBox.critical(self,'无法打开计算工作区',str(exc))
    def editor(self):Editor(self).exec()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'ribbonPages'):
            pages=self.ribbonPages
            wide=pages.widget(0)
            full=event.size().width()>=wide.minimumSizeHint().width()+12
            pages.setCurrentIndex(0 if full else 1)
            pages.setFixedHeight(97 if full else 50)
            for b in pages.widget(1).findChildren(QToolButton):
                b.setToolButtonStyle(Qt.ToolButtonTextOnly if event.size().width()<1080 else Qt.ToolButtonTextBesideIcon)
    def tool(self,spec,small=False):
        k,name,fn=spec;btn=QToolButton();btn.setIcon(icon(k));btn.setText(name);btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon if small else Qt.ToolButtonTextUnderIcon)
        n=18 if small else 32;btn.setIconSize(QSize(n,n));btn.setMinimumSize(96 if small else 72,32 if small else 66);btn.clicked.connect(lambda:fn());return btn
    def fill(self,t,headers,rows):
        t.setColumnCount(len(headers));t.setHorizontalHeaderLabels(headers);t.setRowCount(len(rows))
        for i,row in enumerate(rows):
            for j,x in enumerate(row):t.setItem(i,j,QTableWidgetItem(x if isinstance(x,str) else f'{x:.3f}'))
    def select(self,i):
        m=self.data;i=max(0,min(i,len(m.rs)-1))
        if hasattr(self,'saved') and self.changed() and i!=self.idx:
            if QMessageBox.question(self,'未保存的草案','放弃未保存的糙率修改并切换断面？')!=QMessageBox.Yes:
                self.tree.setCurrentItem(self.rows[self.idx]);self.table.selectRow(self.idx);return
        elif hasattr(self,'saved') and i==self.idx:return
        self.idx=i;self.tree.setCurrentItem(self.rows[i]);self.table.selectRow(i)
        self.name.setText('RS   '+str(m.rs[i]));self.caption.setText(f'原始断面   RS {m.rs[i]}    /    原版最高水位  {max(m.h[:,i]):.3f} m')
        vals=self.project.load(m.uid(i),None)
        for a,x,n,value in zip(self.orig,self.boxes,m.rough[i],m.rough[i] if vals is None else vals):a.setText(f'{n:.4f}');x.setValue(value)
        self.saved=[x.value() for x in self.boxes]
        self.msg.setText('已载入草案   ·   尚未重算' if vals else '草案与原版结果独立保存')
        self.stats.setText(f'最高水位　　　 <b>{max(m.h[:,i]):.3f}</b>  m<br><br>最大流量　　　 <b>{max(m.q[:,i]):.2f}</b>  m³/s')
        self.fill(self.xy,['水平距离 (m)','高程 (m)'],m.profiles[i]);self.fill(self.hq,['历时 (h)','水位 (m)','流量 (m³/s)'],list(zip(m.times,m.h[:,i],m.q[:,i])))
        for w in self.findChildren(Chart)+[self.map]:w.update()
    def changed(self):return self.saved!=[x.value() for x in self.boxes]
    def reset_panels(self):
        for d,side in [(self.ld,Qt.LeftDockWidgetArea),(self.rd,Qt.RightDockWidgetArea)]:
            d.setFloating(False);self.frame.addDockWidget(side,d);d.show()
        self.frame.resizeDocks([self.ld,self.rd],[224,300],Qt.Horizontal)
    def closeEvent(self,e):
        if self.changed() and QMessageBox.question(self,'草案','放弃未保存的修改？')!=QMessageBox.Yes:e.ignore();return
        if hasattr(self,'layout_settings'):
            self.layout_settings.setValue('dock218',self.frame.saveState())
    def reset(self):
        for x,n in zip(self.boxes,self.data.rough[self.idx]):x.setValue(n)
        self.msg.setText('已恢复原值   ·   请保存草案')
    def save(self):
        values=[x.value() for x in self.boxes]
        try:rev=self.project.save(self.data.uid(self.idx),values)
        except Exception as exc:return QMessageBox.critical(self,'保存失败',str(exc))
        self.info.refresh();self.saved=values;self.msg.setText(f'已保存修订  {rev}   ·   尚未重算')
    def home(self):self.map.center[:]=[409312,1803600];self.map.extent=7900;self.zoom(1)
    def locate(self):self.map.center[:]=self.data.lines[self.idx].mean(axis=0);self.map.extent=3700;self.zoom(1)
    def zoom(self,k):self.map.extent=max(100,min(40000,self.map.extent*k));self.tabs.setCurrentIndex(1);self.map.update()
    def layers(self):
        self.map.layers=[a.checkState(0)==Qt.Checked for a in self.nodes];self.map.update()
    def allLayers(self):
        for a in self.nodes:a.setCheckState(0,Qt.Checked)
    def toggle(self,i):self.nodes[i].setCheckState(0,Qt.Unchecked if self.map.layers[i] else Qt.Checked)
    def run(self):
        self.tabs.setCurrentIndex(5)
        if hasattr(self,'proc') and self.proc.state()!=QProcess.NotRunning:return
        self.log.append('正在运行 Mixed Flow 回归…');p=self.proc=QProcess(self);p.setWorkingDirectory(str(ROOT));p.setProcessChannelMode(QProcess.MergedChannels)
        p.readyReadStandardOutput.connect(lambda:self.log.insertPlainText(bytes(p.readAllStandardOutput()).decode('utf8','replace')))
        p.finished.connect(lambda code,status:self.log.setHtml(report(ROOT)) if code in (0,2) else None)
        p.finished.connect(lambda code,status:self.log.append({0:'等待人工复核',2:'拒绝候选结果，保留原基线'}.get(code,'运行异常，请检查日志')))
        p.start(sys.executable,[str(ROOT/'verify.py')])

if __name__=='__main__':
    app=QApplication(sys.argv);app.setStyle('Fusion')
    app.setStyleSheet("""
    QWidget{font:13px 'Microsoft YaHei UI';color:#20394f;background:white}
    QDockWidget::title{background:#eaf1f7;color:#24435d;padding:6px;font-weight:600} QMainWindow::separator{background:#d6e2eb;width:3px}
    QTabBar::tab{padding:6px 22px;background:#f2f5f9;border-bottom:2px solid #d1dce5}
    QTabBar::tab:selected{background:white;color:#006bad;border-bottom:3px solid #0877bc;font-weight:bold}
    QToolButton{border:1px solid transparent;border-radius:3px} QPushButton:hover{background:#e9f4fc;border-color:#559dc5} QToolButton:hover{background:#e4f3ff;border-color:#9ac6e5}
    QTreeWidget,QTableWidget,QTextBrowser{border:1px solid #d4dfe9;gridline-color:#e1e8ee;selection-background-color:#d4ebff;selection-color:#075893}
    QTreeWidget::item{height:28px} QHeaderView::section{background:#edf3f8;border:1px solid #dae3ec;padding:5px}
    QDoubleSpinBox,QPushButton{border:1px solid #bccedd;padding:6px;border-radius:3px}
    QDoubleSpinBox:focus{border-color:#0477c3;background:#eff9ff}
    """)
    try:w=Studio()
    except Exception as exc:
        QMessageBox.critical(None,'工程加载失败',str(exc));sys.exit(1)
    w.resize(1600,980)
    if '--review' in sys.argv:
        w.setAttribute(Qt.WA_DontShowOnScreen);w.show()
        for i in [1,2,3,4,0,5]:
            w.tabs.setCurrentIndex(i);app.processEvents();w.grab().save(str(ROOT/f'design/222-{i}.png'))
        e=Editor(w);e.setAttribute(Qt.WA_DontShowOnScreen);e.show();app.processEvents();e.grab().save(str(ROOT/'design/222-editor.png'));e.close()
        for x,y in [(1366,768),(1093,614)]:
            w.resize(x,y)
            for i in range(6):
                w.tabs.setCurrentIndex(i);app.processEvents()
                assert w.width()<=x and w.height()<=y
                w.grab().save(str(ROOT/f'design/222-{x}-{i}.png'))
    else:
        w.layout_settings=QSettings(str(ROOT/'workspace218.ini'),QSettings.IniFormat)
        saved=w.layout_settings.value('dock218')
        if isinstance(saved,QByteArray):w.frame.restoreState(saved)
        w.showMaximized();sys.exit(app.exec())








