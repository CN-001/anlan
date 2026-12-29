from app.archive import Archive
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QTableWidget,QHeaderView,QTableWidgetItem,QMessageBox,QFileDialog,QAbstractItemView)
from app.icons import icon
from application.legacy import migrate
from pathlib import Path

class History(QWidget):
    def __init__(self,host):
        super().__init__()
        self.host=host
        layout=QVBoxLayout(self);layout.setContentsMargins(24,20,24,20);layout.setSpacing(14)
        top=QVBoxLayout()
        title=QLabel('工程版本    /    Muncie');title.setStyleSheet('font-size:20px;font-weight:bold;color:#153952')
        top.addWidget(title);controls=QHBoxLayout();top.addLayout(controls)
        for k,name,fn in [('db','迁移工程库',self.library),('folder','迁移旧工程',self.import_old),('home','恢复所选版本',self.revert)]:
            b=QPushButton(icon(k),name);b.clicked.connect(fn);controls.addWidget(b)
        layout.addLayout(top)
        self.detail=QLabel();self.detail.setWordWrap(True);self.detail.setStyleSheet('background:#eaf5f6;color:#116269;padding:14px')
        layout.addWidget(self.detail)
        self.table=t=QTableWidget(0,4);t.setHorizontalHeaderLabels(['版本','操作','记录时间  UTC','清单指纹'])
        t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch);t.verticalHeader().hide()
        t.setSelectionBehavior(QAbstractItemView.SelectRows);t.setSelectionMode(QAbstractItemView.SingleSelection)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers);t.verticalHeader().setDefaultSectionSize(36)
        layout.addWidget(t)
        foot=QLabel('恢复仅切换已发布版本，历史记录保留。旧工程迁移到独立目录，当前地图仍显示 Muncie。')
        foot.setWordWrap(True);layout.addWidget(foot);self.refresh()
    def refresh(self):
        p=self.host.project
        self.detail.setText(f'当前版本   V{p.version}      │      61 个断面      │      289 个时刻      │      参考结果只读')
        with p.vault.connect() as c:
            rows=c.execute('select version,action,e.created,substr(checksum,1,16) from events e join versions v on v.id=e.version order by e.id desc').fetchall()
        if rows and rows[0][1]=='recover':self.detail.setText(f'最近版本损坏，已自动恢复至 V{p.version}。请核对修改记录。')
        self.table.setRowCount(len(rows))
        for i,row in enumerate(rows):
            for j,val in enumerate(row):self.table.setItem(i,j,QTableWidgetItem(dict(publish='发布',recover='自动恢复',rollback='手动恢复').get(val,str(val))))
        self.table.selectRow(0)
    def revert(self):
        w=self.host;p=w.project;i=self.table.currentRow()
        if i<0:return
        target=int(self.table.item(i,0).text())
        if target==p.version:return
        if w.changed():return QMessageBox.warning(self,'草案','请先保存当前修改。')
        if QMessageBox.question(self,'工程恢复',f'切换至版本 V{target}？')!=QMessageBox.Yes:return
        try:
            p.vault.rollback(p.version,target)
            v,meta=p.vault.current()
            w.project=type(p)(p.vault,v,meta)
            del w.saved
            w.select(w.idx);self.refresh()
        except Exception as exc:QMessageBox.critical(self,'恢复失败',str(exc))
    def library(self):
        Archive(self,self.host.project.vault.root.parent).exec()
    def import_old(self):
        path,_=QFileDialog.getOpenFileName(self,'选择旧工程','','旧工程 (*.hcamp)')
        if not path:return
        dest=self.host.project.vault.root.parent/('导入-'+Path(path).stem)
        try:
            _,m=migrate(path,dest)
            Archive(self,dest.parent,dest).exec()
        except Exception as exc:QMessageBox.critical(self,'迁移失败',str(exc))



