from app.dialog_layout import dialog_layout
from PySide6.QtWidgets import *
from PySide6.QtGui import QPainter,QPainterPath,QPen,QColor
from PySide6.QtCore import QProcess,Qt,QPointF
from application import corridor as solver
from domain.project import ROOT
import sys
from application.native_results import results
import numpy as np

class Plot(QWidget):
    def __init__(self):
        super().__init__();self.lines=[];self.setMinimumHeight(160)
    def paintEvent(self,event):
        if not self.lines:return
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing);p.fillRect(self.rect(),QColor('#f7fafc'))
        low=min(min(a) for a,_ in self.lines);high=max(max(a) for a,_ in self.lines)
        h=self.height()-48;w=self.width()-98
        for i in range(5):
            y=int(18+h*i/4);p.setPen(QColor('#d7e2ec'));p.drawLine(68,y,68+w,y)
            p.setPen(QColor('#455e74'));p.drawText(5,y+4,f'{high-(high-low)*i/4:.2f}')
        for i in range(7):
            x=int(68+w*i/6);p.drawText(x-14,h+37,f'{self.hours*i/6:.1f}h')
        for a,color in self.lines:
            line=QPainterPath()
            for i,v in enumerate(a):
                pt=QPointF(68+w*((i+self.offset)/(len(a)-1+self.offset)),18+h*(high-v)/max(high-low,1e-8))
                if i:line.lineTo(pt)
                else:line.moveTo(pt)
            p.setPen(QPen(QColor(color),2));p.drawPath(line)
        p.end()

class Reach(QDialog):
    def __init__(self,w):
        super().__init__(w);self.host=w;self.setWindowTitle('非恒定流   /   全河道计算与原版复算对照');self.resize(1050,704)
        self.data=solver.read(w.data,w.project)
        self.native=[results('Muncie'),results('Castro')]
        self.proc=QProcess(self);self.proc.finished.connect(self.finish);self.proc.errorOccurred.connect(self.failed)
        v=dialog_layout(self);v.setContentsMargins(18,14,18,14);v.setSpacing(10)
        top=QHBoxLayout();v.addLayout(top)
        self.mode=QComboBox();self.mode.addItems(['自主求解   /   Muncie','HEC-RAS   /   基线与改参','HEC-HMS   /   Castro'])
        self.station=QComboBox();self.station.addItems(['RS '+x for x in w.data.rs]);self.station.setCurrentIndex(w.idx)
        self.var=QComboBox();self.var.addItems(['水位   m','流量   m³/s'])
        for box in (self.mode,self.station,self.var):top.addWidget(box);box.currentIndexChanged.connect(self.refresh)
        top.addStretch()
        self.ramp=QComboBox();self.ramp.addItems(['预热过渡 5 min','预热过渡 10 min · 试验']);top.addWidget(self.ramp)
        self.start=QPushButton('全河道重算');self.start.clicked.connect(self.run);self.start.setStyleSheet('background:#096da2;color:white;padding:8px 15px');top.addWidget(self.start)
        self.cancel=QPushButton('取消');self.cancel.clicked.connect(self.stop);self.cancel.setEnabled(False);top.addWidget(self.cancel)
        self.generated=QCheckBox('由已验证模板生成新工程入口');self.generated.toggled.connect(self.reload_native);v.addWidget(self.generated)
        self.external=QPushButton('原版重新计算并回迁…');self.external.clicked.connect(self.native_run);v.addWidget(self.external)
        self.original=QProcess(self);self.original.finished.connect(self.imported);self.original.setProcessChannelMode(QProcess.MergedChannels)
        self.info=QLabel();self.info.setWordWrap(True);self.info.setStyleSheet('background:#e6f3f7;color:#195871;padding:10px');v.addWidget(self.info)
        self.key=QLabel();v.addWidget(self.key)
        self.plot=Plot();v.addWidget(self.plot,3)
        self.table=QTableWidget(0,4);self.table.setAlternatingRowColors(True);self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch);v.addWidget(self.table,2)
        self.status=QLabel('原版对照来自已回迁的固定算例。自主求解读取当前工程全部已保存断面，不启动外部软件。')
        self.status.setWordWrap(True);v.addWidget(self.status);self.refresh()
    def reload_native(self):
        base=ROOT/'generated219' if self.generated.isChecked() else ROOT
        self.native=[results('Muncie',base),results('Castro',base)]
        self.refresh()
    def refresh(self):
        mode=self.mode.currentIndex();j=self.station.currentIndex()
        self.generated.setVisible(mode!=0);self.external.setVisible(mode!=0);self.station.setEnabled(mode!=2);self.var.setEnabled(mode!=2)
        if mode==2 and self.var.currentIndex()!=1:self.var.setCurrentIndex(1);return
        k=('stage_m','flow_m3s')[self.var.currentIndex()]
        self.plot.lines=[];self.plot.update();self.table.setRowCount(0);self.key.clear()
        if mode==0:
            self.info.setText('Muncie P01   /   61 个断面   ·   9 个蓄水区   ·   10 处库区连接   ·   24 h   /   点击全河道重算生成结果')
            if self.data is None:return
            origin=(self.host.data.h if k=='stage_m' else self.host.data.q)[1:,j]
            other=self.data[k][:,j];labels=['原始 P01','自主求解']
            description='原始参考与当前工程之差，包含参数变化。已保存过渡 '+str(self.data['ramp']*5)+' min'
            offset=1
        else:
            entry=self.native[mode-1]
            if entry is None:self.info.setText('尚未回迁该原版方案');return
            a=entry['attrs'];series=entry['original']
            if mode==1 and entry['station']!=list(self.host.data.rs):self.info.setText('断面不一致');return
            origin,other=[series[tag][k][:,j] if mode==1 else series[tag][k] for tag in ('baseline','modified')]
            labels=['原版基线','原版改参'];offset=0
            description=('主槽糙率  RS ' if mode==1 else '子流域面积  ')+str(a['object'])+f"     {a['before']:g} → {a['after']:g}"
        delta=other-origin;unit='m' if k=='stage_m' else 'm³/s'
        self.info.setText(description+f'      │      最大绝对差  {max(abs(delta)):.5f} {unit}      │      {len(origin)} 个时刻')
        self.key.setText(f'<b style="color:#bd6b17">━　{labels[0]}</b>　　　 <b style="color:#0974b4">━　{labels[1]}</b>　　　 横轴为历时')
        self.plot.lines=[(origin,'#c88030'),(other,'#0872b8')];self.plot.offset=offset;self.plot.hours=(len(other)-1+offset)/12;self.plot.update()
        self.table.setHorizontalHeaderLabels(['历时 min',*labels,'差值']);self.table.setRowCount(len(other))
        for i,(a,b,d) in enumerate(zip(origin,other,delta)):
            for col,value in enumerate([str(5*(i+offset)),f'{a:.5f}',f'{b:.5f}',f'{d:+.5f}']):self.table.setItem(i,col,QTableWidgetItem(value))
    def native_run(self):
        self.external_mode=self.mode.currentIndex()
        ras=self.external_mode==1
        station=self.station.currentText()[3:] if ras else 'Subbasin-3'
        value,ok=QInputDialog.getDouble(self,'原版独立副本复算',('Muncie  /  RS '+station+' 的主槽糙率' if ras else 'Castro  /  Subbasin-3 面积（原工程单位）'),(self.host.boxes[1].value() if self.host.idx==self.station.currentIndex() and abs(self.host.boxes[1].value()-self.host.data.rough[self.host.idx][1])>1e-6 else .033) if ras else 2.35,.00001,1 if ras else 100000,5)
        if not ok:return
        self.generated.setEnabled(False);self.external.setEnabled(False);self.start.setEnabled(False);self.mode.setEnabled(False);self.station.setEnabled(False)
        self.status.setText('正在原版软件中复算安装示例的两个独立副本。仅改指定字段，其他本地草案不参与。')
        python=ROOT/'.venv/Scripts/python.exe'
        self.original.start(str(python),[str(ROOT/'original219.py'),'RAS' if ras else 'HMS','--station',station,'--value',str(value)]+(['--generate'] if self.generated.isChecked() else []))
    def imported(self,code,status):
        self.generated.setEnabled(True);self.external.setEnabled(True);self.start.setEnabled(True);self.mode.setEnabled(True);self.station.setEnabled(self.external_mode==1)
        if code or status!=QProcess.NormalExit:
            self.status.setText('原版运行失败，保留旧结果。'+bytes(self.original.readAllStandardOutput()).decode(errors='replace')[-180:]);return
        self.reload_native();self.status.setText('已完成原版重开、复算和回迁。原始工程与本地草案保持独立。')
    def busy(self,b):
        self.external.setEnabled(not b);self.start.setEnabled(not b);self.cancel.setEnabled(b)
        self.ramp.setEnabled(not b)
    def run(self):
        self.mode.setCurrentIndex(0);self.cancelled=False;self.v=self.host.project.version;self.r=self.ramp.currentIndex()+1
        try:
            self.engine=solver.digest(solver.EXE);self.payload=solver.compile_reach(self.host.data,self.host.project,self.r)
        except Exception as exc:self.status.setText(str(exc));return
        self.busy(True);self.status.setText(f'正在计算 V{self.v} 的整条河道，包含 3 小时预热。完成前保留上一版结果。')
        self.proc.start(str(solver.EXE),['sub212']);self.proc.write(self.payload);self.proc.closeWriteChannel()
    def stop(self):
        self.cancelled=True;self.proc.kill()
    def failed(self,error):
        if error==QProcess.FailedToStart:self.busy(False);self.status.setText('无法启动计算内核')
    def finish(self,code,status):
        self.busy(False)
        if self.cancelled:self.status.setText('已取消，未发布');return
        try:
            if code or status!=QProcess.NormalExit:raise ValueError(bytes(self.proc.readAllStandardError()).decode(errors='replace')[:240])
            w=self.host;solver.save(w.project,w.data,self.v,bytes(self.proc.readAllStandardOutput()),self.payload,self.engine,self.r)
            self.data=solver.read(w.data,w.project);w.info.refresh();self.mode.setCurrentIndex(0);self.refresh()
            self.status.setText(f"已保存 V{w.project.version}   /   17,568 组水位与流量    ·    最大水量残差 {max(abs(self.data['balance_m3'])):.3g} m³   /   研究验证中")
            w.msg.setText(f'V{w.project.version}   全河道已计算 · 原版图表独立')
        except Exception as exc:self.status.setText('未完成发布  '+str(exc))
    def reject(self):
        if self.original.state()!=QProcess.NotRunning:
            self.status.setText('原版软件正在运行，请等待当前副本完成。');return
        if self.proc.state()!=QProcess.NotRunning:self.stop();return
        super().reject()

