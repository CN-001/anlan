"""Read-only archive inspection independent of the active calculation session."""
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,
    QGraphicsScene,QGraphicsView,QTableWidget,QTableWidgetItem,QHeaderView,
    QAbstractItemView,QPushButton,QFileDialog,QMessageBox,QTabWidget)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor,QPen,QPainterPath,QPainter
from application.studio_store import readonly
from application.vault import Vault
from application.legacy import restore
from application.legacy218 import modify,export,portable
from PySide6.QtWidgets import QInputDialog
from contextlib import closing
from app.icons import icon
from pathlib import Path
import json

class Archive(QDialog):
    def __init__(self,parent,root,preferred=None):
        super().__init__(parent)
        self.setWindowTitle('迁移工程库   /   版本化参数编辑')
        self.resize(940,620)
        main=QVBoxLayout(self);main.setSpacing(10);main.setContentsMargins(20,18,20,18)
        top=QHBoxLayout();main.addLayout(top)
        top.addWidget(QLabel('已迁移工程'))
        self.port=QPushButton('便携副本');self.port.clicked.connect(self.portable_copy);top.addWidget(self.port)
        self.projects=QComboBox();top.addWidget(self.projects,1)
        self.button=QPushButton(icon('out'),'还原原始 .hcamp');top.addWidget(self.button)
        self.button.clicked.connect(self.export)
        self.copy=QPushButton(icon('out'),'导出当前版本');top.addWidget(self.copy);self.copy.clicked.connect(self.export_current)
        self.status=QLabel();self.status.setTextFormat(Qt.PlainText);self.status.setWordWrap(True)
        self.status.setStyleSheet('color:#116269;background:#edf7f6;padding:12px')
        main.addWidget(self.status)
        row=QHBoxLayout();main.addLayout(row,1)
        left=QVBoxLayout();row.addLayout(left,3)
        self.layers=QComboBox();left.addWidget(self.layers)
        self.scene=QGraphicsScene(self);self.view=QGraphicsView(self.scene);self.view.setRenderHint(QPainter.Antialiasing)
        self.view.setBackgroundBrush(QColor('#eff4f6'));left.addWidget(self.view)
        self.note=QLabel();self.note.setTextFormat(Qt.PlainText);self.note.setWordWrap(True);left.addWidget(self.note)
        tabs=QTabWidget();row.addWidget(tabs,2)
        self.params=self.table(tabs,'工程参数');self.attrs=self.table(tabs,'图层属性')
        self.params.cellDoubleClicked.connect(self.edit)
        main.addWidget(QLabel('双击参数可修改 cn、ratio、area、tc、k、x、decay。改参导出时旧成果单独归档，需回到计算模块重算。'))
        for path in sorted(root.iterdir()):
            if path.name=='Muncie' or path.is_symlink() or path.is_junction() or not (path/'catalog.sqlite').is_file():continue
            self.projects.addItem(path.name,str(path))
        if preferred:self.projects.setCurrentIndex(self.projects.findData(str(preferred)))
        self.projects.currentIndexChanged.connect(self.load)
        self.layers.currentIndexChanged.connect(self.draw)
        self.load()
    def table(self,tabs,title):
        t=QTableWidget(0,2);t.setHorizontalHeaderLabels(['字段','原值']);t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        t.verticalHeader().hide();t.setEditTriggers(QAbstractItemView.NoEditTriggers);tabs.addTab(t,title)
        return t
    def fill(self,t,rows):
        t.setRowCount(len(rows))
        for i,row in enumerate(rows):
            for j,s in enumerate(row):
                cell=QTableWidgetItem(str(s));cell.setToolTip(str(s));t.setItem(i,j,cell)
    def load(self):
        self.layers.clear();self.params.setRowCount(0);self.button.setEnabled(False);self.copy.setEnabled(False)
        self.status.setText('暂无已迁移工程。请先在工程页选择“迁移旧工程”。')
        if not self.projects.currentData():return
        try:
            self.vault=Vault(self.projects.currentData())
            v,m=self.vault.current()
            if not m or m.get('kind')!='hcamp':raise ValueError('非旧工程或未完成发布')
            self.db=self.vault.path(m['files']['project.sqlite'])
            with closing(readonly(self.db)) as c:
                params=json.loads(c.execute("select value from metadata where key='params'").fetchone()[0])
                self.fill(self.params,list(params.items()))
                layers=c.execute('select uid,properties from layers order by ordinal').fetchall()
            self.status.setText(f"{m['name']}    /    V{v}     ·     {len(layers)} 个图层     ·     {m['spatial_features']} 个空间要素   "+'  '.join(m['warnings']))
            for uid,raw in layers:
                l=json.loads(raw);self.layers.addItem(str(l.get('name',uid)),(uid,l))
            self.button.setEnabled(True);self.copy.setEnabled(True);self.version=v
        except Exception as exc:self.status.setText('无法读取工程    '+str(exc))
    def draw(self):
        self.scene.clear();self.attrs.setRowCount(0);self.note.clear()
        if not self.layers.currentData():return
        uid,layer=self.layers.currentData()
        with closing(readonly(self.db)) as c:
            rows=c.execute('select ordinal,geometry,attributes from features where layer=? order by ordinal limit 2001',(uid,)).fetchall()
        self.fill(self.attrs,[(i+1,a) for i,_,a in rows[:2000]])
        if layer.get('kind')!=3:
            self.note.setText('此类型仅归档，尚未提供绘图。');return
        for i,g,_ in rows[:2000]:
            path=QPainterPath()
            for part in json.loads(g):
                if not part:continue
                path.moveTo(part[0][0],-part[0][1])
                for x,y in part[1:]:path.lineTo(x,-y)
            pen=QPen(QColor(['#1676b5','#148d81','#8152a1'][i%3]),3);pen.setCosmetic(True)
            self.scene.addPath(path,pen)
        self.note.setText(('仅显示前 2000 条   ' if len(rows)>2000 else f'{len(rows)} 条线   ')+str(layer.get('crs') or '坐标系未知').split(',')[0][:72])
        self.fit()
    def fit(self):
        rect=self.scene.itemsBoundingRect()
        if not self.scene.items():return
        pad=max(rect.width(),rect.height(),1)*.1
        rect=rect.adjusted(-pad,-pad,pad,pad)
        self.scene.setSceneRect(rect);self.view.fitInView(rect,Qt.KeepAspectRatio)
    def resizeEvent(self,event):
        super().resizeEvent(event);self.fit()
    def export(self):
        name,_=QFileDialog.getSaveFileName(self,'还原到新文件','','工程 (*.hcamp)')
        if name:
            try:restore(self.vault.root,name)
            except Exception as exc:return QMessageBox.critical(self,'还原失败',str(exc))
            QMessageBox.information(self,'还原完成','已写入原始工程文件。外部引用需要单独核对。')


    def edit(self,i,j):
        if not self.copy.isEnabled():return
        name=self.params.item(i,0).text()
        value,ok=QInputDialog.getText(self,'新建参数修订',name,text=self.params.item(i,1).text())
        if ok:
            try:modify(self.vault,self.version,name,value);self.load()
            except Exception as exc:QMessageBox.warning(self,'未修改',str(exc))
    def portable_copy(self):
        if not self.copy.isEnabled():return
        name,ok=QInputDialog.getText(self,'便携副本','新文件夹名称')
        if not ok or not name or not name.isalnum():return
        root=QFileDialog.getExistingDirectory(self,'选择父目录')
        if root:
            try:portable(self.vault,self.version,Path(root)/name)
            except Exception as exc:return QMessageBox.warning(self,'无法发布',str(exc))
            QMessageBox.information(self,'已生成',str(Path(root)/name))
    def export_current(self):
        name,_=QFileDialog.getSaveFileName(self,'导出当前版本','','工程 (*.hcamp)')
        if name:
            try:export(self.vault,self.version,name)
            except Exception as exc:return QMessageBox.critical(self,'导出失败',str(exc))
            QMessageBox.information(self,'已导出','请核对外部文件路径并重新计算。')
