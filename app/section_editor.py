from app.dialog_layout import dialog_layout
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt,QPointF,QProcess
from PySide6.QtGui import QUndoStack,QUndoCommand,QPainter,QPainterPath,QColor,QPen
from app.icons import icon
from application.section218 import EXE,inputs,geometry,prepare,parse,commit
import numpy as np,h5py

class Move(QUndoCommand):
    def __init__(self,canvas,index,z):
        super().__init__('修改测点高程')
        self.canvas=canvas;self.index=index;self.z=z;self.old=canvas.points[index,1]
    def redo(self):self.canvas.set_z(self.index,self.z)
    def undo(self):self.canvas.set_z(self.index,self.old)

class Survey(QWidget):
    def __init__(self,editor,points):
        super().__init__();self.editor=editor;self.points=points;self.index=len(points)//2;self.drag=False
        self.setMinimumHeight(145);self.setMouseTracking(True)
        self.low=points[:,1].min()-1;self.high=points[:,1].max()+1
    def pos(self,x,y):
        return QPointF(55+(self.width()-78)*(x-self.points[0,0])/np.ptp(self.points[:,0]),12+(self.height()-42)*(self.high-y)/(self.high-self.low))
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing);p.fillRect(self.rect(),QColor('#f8fbfd'))
        for z in np.linspace(self.low,self.high,5):
            a,b=[self.pos(x,z) for x in self.points[[0,-1],0]]
            p.setPen(QColor('#d7e3eb'));p.drawLine(a,b);p.setPen(QColor('#446581'));p.drawText(3,int(a.y()+4),f'{z:.1f}')
        for x in self.editor.banks[1:]:
            p.setPen(QPen(QColor('#0d9a89'),1,Qt.DashLine));p.drawLine(self.pos(x,self.low),self.pos(x,self.high))
        pts=[self.pos(*a) for a in self.points]
        path=QPainterPath(pts[0])
        for a in pts[1:]:path.lineTo(a)
        p.setPen(QPen(QColor('#215980'),2));p.drawPath(path)
        for j,a in enumerate(pts):
            p.setBrush(QColor('#ff9626' if j==self.index else 'white'));r=5 if j==self.index else 3;p.drawEllipse(a,r,r)
        p.drawText(55,self.height()-8,'横距 (m)     ·     高程 (m)     │     绿色虚线为分区边界')
        p.end()
    def mousePressEvent(self,e):
        self.index=min(range(len(self.points)),key=lambda j:(self.pos(*self.points[j])-e.position()).manhattanLength())
        self.drag=True;self.sync()
    def mouseReleaseEvent(self,e):
        if not self.drag:return
        self.drag=False
        if abs(e.position().y()-self.pos(*self.points[self.index]).y())>3:
            z=self.high-(e.position().y()-12)*(self.high-self.low)/(self.height()-42)
            self.editor.undo.push(Move(self,self.index,round(float(np.clip(z,self.low,self.high)),4)))
    def sync(self):
        x,z=self.points[self.index];self.editor.point.setText(f'测点 {self.index+1}    横距 {x:.2f} m    高程')
        self.editor.z.setValue(z);self.update()
    def set_z(self,i,z):
        self.points[i,1]=z;self.index=i;self.sync();self.editor.invalidate()

class Editor(QDialog):
    def __init__(self,host):
        super().__init__(host);self.host=host;self.i=i=host.idx;self.v=host.project.version
        self.setWindowTitle('断面设计    /    RS '+host.data.rs[i]);self.resize(980,690)
        self.banks,self.ref,self.limits=inputs(host.data,i);self.undo=QUndoStack(self)
        main=dialog_layout(self);main.setContentsMargins(15,12,15,12);main.setSpacing(8)
        top=QHBoxLayout();main.addLayout(top)
        self.point=QLabel();top.addWidget(self.point);self.z=QDoubleSpinBox();self.z.setRange(-9999,9999);self.z.setDecimals(4);self.z.setSuffix(' m');top.addWidget(self.z)
        self.z.editingFinished.connect(self.adjust)
        for name,fn,key in [('撤销',self.undo.undo,'Ctrl+Z'),('重做',self.undo.redo,'Ctrl+Y')]:
            b=QPushButton(name);b.setShortcut(key);b.clicked.connect(fn);top.addWidget(b)
        top.addStretch()
        self.setStyleSheet('QTableWidget{alternate-background-color:#f4f8fb} QPushButton#primary{background:#076da6;color:white;padding:7px 12px;border:0;border-radius:3px}')
        self.solve=QPushButton('重算并保存版本');self.solve.setObjectName('primary');self.solve.clicked.connect(self.start);top.addWidget(self.solve)
        self.cancel=QPushButton('取消计算');self.cancel.clicked.connect(self.stop);top.addWidget(self.cancel);self.cancel.setEnabled(False)
        self.canvas=Survey(self,geometry(host.project,host.data,i));main.addWidget(self.canvas,3);self.canvas.sync()
        grid=QHBoxLayout();main.addLayout(grid);self.boxes=[]
        for name,old in zip(['左滩地 n','主河槽 n','右滩地 n'],host.boxes):
            x=QDoubleSpinBox();x.setRange(.00001,10);x.setDecimals(5);x.setSingleStep(.001);x.setValue(old.value());grid.addWidget(QLabel(name));grid.addWidget(x);self.boxes.append(x);x.valueChanged.connect(self.invalidate)
        self.msg=QLabel();self.msg.setStyleSheet('background:#e6f2f8;color:#164e72;padding:7px');main.addWidget(self.msg)
        t=self.table=QTableWidget(0,7);t.setAlternatingRowColors(True);t.setHorizontalHeaderLabels(['水位 m','面积 m²','原版面积','湿周 m','原版湿周','输水能力 K','原版 K'])
        t.setEditTriggers(QAbstractItemView.NoEditTriggers);t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch);main.addWidget(t,3)
        self.proc=QProcess(self);self.proc.finished.connect(self.on_result);self.proc.errorOccurred.connect(self.failed)
        self.invalidate()
        for j,r in enumerate(self.ref):
            self.table.insertRow(j)
            for col,value in zip((0,2,4,6),r):self.table.setItem(j,col,QTableWidgetItem(f'{value:.4f}'))
        key=host.project.meta['files'].get('calc-'+host.project.aliases[host.data.uid(i)]+'.h5')
        if key:
            with h5py.File(host.project.vault.path(key)) as f:
                if f.attrs.get('mode')=='htab219' and np.array_equal(f['roughness'][:],[x.value() for x in self.boxes]) and np.array_equal(f['points'][:],self.canvas.points):self.display(f['computed'][:])
    def adjust(self):
        j=self.canvas.index
        if self.z.value()!=round(float(self.canvas.points[j,1]),4):self.undo.push(Move(self.canvas,j,self.z.value()))
    def invalidate(self):
        self.table.setRowCount(0);self.msg.setText('选择测点后输入高程或上下拖动。按原版水位逐级计算断面属性，未执行非恒定流模拟。')
    def busy(self,b):
        for w in [self.solve,self.canvas,self.z,*self.boxes]:w.setEnabled(not b)
        self.cancel.setEnabled(b)
    def start(self):
        self.adjust();self.rough=[x.value() for x in self.boxes];self.points=self.canvas.points.copy()
        try:data=prepare(self.points,self.banks,self.rough,self.ref[:,0],self.limits)
        except Exception as exc:self.msg.setText(str(exc));return
        self.cancelled=False;self.busy(True);self.msg.setText('正在计算断面水力属性…')
        self.proc.start(str(EXE),['htab219']);self.proc.write(data);self.proc.closeWriteChannel()
    def stop(self):
        self.cancelled=True;self.proc.kill()
    def failed(self,error):
        if error==QProcess.FailedToStart:self.busy(False);self.msg.setText('计算核心未启动')
    def on_result(self,code,status):
        self.busy(False)
        if self.cancelled:self.msg.setText('已取消，未发布');return
        try:
            if code or status!=QProcess.NormalExit:raise ValueError(bytes(self.proc.readAllStandardError()).decode(errors='replace'))
            if not np.array_equal(self.points,self.canvas.points):raise ValueError('测点发生变化，请重新计算')
            a=parse(bytes(self.proc.readAllStandardOutput()),self.ref)
            w=self.host
            commit(w.project,w.data,self.i,self.rough,self.points,self.v,a,self.ref,int(bool(self.limits)))
            self.v=w.project.version;self.undo.setClean()
            del w.saved
            w.select(self.i);w.info.refresh();w.msg.setText(f'V{self.v}  断面已重算 · 过程线仍为原版')
            self.display(a)
        except Exception as exc:self.msg.setText('计算或保存失败  '+str(exc))
    def display(self,a):
        self.table.setRowCount(len(a))
        for j,(r,s) in enumerate(zip(a,self.ref)):
            for k,v in enumerate((r[0],r[1],s[1],r[2],s[2],r[3],s[3])):self.table.setItem(j,k,QTableWidgetItem(f'{v:.4f}'))
        self.msg.setText(f'V{self.v}  ·  {len(a)} 级水位  /  断面属性已计算     最大面积差 {max(abs(a[:,1]-self.ref[:,1])):.5f} m²     最大 K 差 {max(abs(a[:,3]-self.ref[:,3])):.3f}    原版过程线不变')
    def reject(self):
        if self.proc.state()!=QProcess.NotRunning:self.stop();return
        if (not self.undo.isClean() or any(x.value()!=y.value() for x,y in zip(self.boxes,self.host.boxes))) and QMessageBox.question(self,'未发布修改','放弃本窗口尚未发布的修改？')!=QMessageBox.Yes:return
        super().reject()


