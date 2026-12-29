from app.dialog_layout import dialog_layout
from PySide6.QtCore import QThread,Signal,Qt
from PySide6.QtWidgets import *
from PySide6.QtGui import QColor,QPen
from application.boundaries import read_series
from application.river221 import run,h5py,np

class Worker(QThread):
    result=Signal(object)
    def run(self):
        try:self.result.emit(run(*self.source,**self.params))
        except Exception as exc:self.result.emit(str(exc))

class River(QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.setWindowTitle('非恒定流试算   /   河网版本 V'+str(parent.v))
        self.resize(900,580);self.source=(parent.area,parent.v)
        self.worker=Worker(self);self.worker.result.connect(self.done_run)
        layout=dialog_layout(self)
        layout.addWidget(QLabel('隐式圣维南方程    ·    源头流量过程    ·    出口定水位    ·    汇口水位连续'))
        row=QHBoxLayout();layout.addLayout(row,1);form=QFormLayout();row.addLayout(form)
        self.setStyleSheet('QDialog {background:#f4f7fa} QTableWidget,QGraphicsView {background:white;border:1px solid #d3e0eb} QHeaderView::section {background:#e9f1f7;padding:6px;border:none;color:#204764} QComboBox, QDoubleSpinBox, QSpinBox {padding:4px;background:white;border:1px solid #c5d5e1}')
        self.inputs={}
        for k,name,lo,hi,val in [('inflow','各源头流量 m³/s',.01,1e6,10),('rise','末时增幅比例',0,100,.2),('depth','出口水深 m',.01,100,1),('roughness','主槽曼宁糙率',.001,1,.035),('floodplain','滩地曼宁糙率',.001,1,.06),('relief','相对岸高 m',.01,100,1),('dt','输出间隔 s',.01,3600,.5),('steps','输出步数',1,10000,12)]:
            b=QSpinBox() if k=='steps' else QDoubleSpinBox()
            if k!='steps':b.setDecimals(4)
            b.setRange(lo,hi);b.setValue(val);form.addRow(name,b);self.inputs[k]=b;b.valueChanged.connect(self.clear)
        self.walls=QCheckBox('允许断面端点垂直延伸');form.addRow(self.walls);self.walls.toggled.connect(self.clear)
        self.split=QCheckBox('按相对岸高划分主槽与滩地');form.addRow(self.split)
        self.split.toggled.connect(self.sync)
        self.series=None
        self.load=QPushButton('导入源头流量 CSV');form.addRow(self.load);self.load.clicked.connect(self.choose)
        self.load.setToolTip('列名 edge_id,time_s,flow_m3s，河段从 1 编号')
        self.split.setToolTip('岸线按中心附近低点和相对岸高估算，糙率需人工确认。')
        self.go=QPushButton('计算已保存的河网');form.addRow(self.go);self.go.clicked.connect(self.start)
        self.go.setStyleSheet('background:#086aa6;color:white;padding:10px')
        form.addRow(QLabel('稳态初始化  ·  亚临界流\n默认糙率仅供试算。'))
        right=QVBoxLayout();row.addLayout(right,1)
        self.sel=QComboBox();right.addWidget(self.sel);self.sel.currentIndexChanged.connect(self.update_view)
        self.plot=QGraphicsView();self.plot.setScene(QGraphicsScene(self));right.addWidget(self.plot)
        self.table=QTableWidget(0,3);self.table.setHorizontalHeaderLabels(['时间 s','水位 m','流量 m³/s'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch);self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        right.addWidget(self.table)
        self.status=QLabel();self.status.setWordWrap(True);self.status.setTextInteractionFlags(Qt.TextSelectableByMouse);layout.addWidget(self.status)
        self.worker.finished.connect(self.enable)
        self.sync()
    def choose(self):
        if self.series is not None:
            self.series=None;self.load.setText('导入源头流量 CSV');self.sync();return
        path,_=QFileDialog.getOpenFileName(self,'选择源头瞬时流量过程','','CSV (*.csv)')
        if path:
            try:
                self.series=read_series(path);self.load.setText('移除入流过程');self.sync()
            except Exception as exc:self.status.setText(str(exc))
    def sync(self):
        self.clear();self.enable()
    def clear(self):
        self.sel.clear();self.table.setRowCount(0);self.plot.scene().clear();self.status.clear()
    def enable(self):
        for b in [self.go,self.walls,self.split,self.load,*self.inputs.values()]:b.setEnabled(True)
        for key in ['floodplain','relief']:self.inputs[key].setEnabled(self.split.isChecked())
        for key in ['inflow','rise']:self.inputs[key].setEnabled(self.series is None)
    def start(self):
        self.clear()
        for b in [self.go,self.walls,self.split,self.load,*self.inputs.values()]:b.setEnabled(False)
        self.worker.source=self.source;self.worker.params={k:b.value() for k,b in self.inputs.items()}|dict(walls=self.walls.isChecked(),series=self.series)
        if not self.split.isChecked():self.worker.params["floodplain"]=None
        self.status.setText('正在计算并检查断面、时间与水量平衡…');self.worker.start()
    def done_run(self,result):
        if isinstance(result,str):self.status.setText(result);return
        folder,r=result
        with h5py.File(folder/'result.h5') as f:
            self.data={k:f[k][:] for k in f}
        self.sel.addItems([f'河段 {e+1}    /    XS {s+1}    /    {c:.1f} m    ·    流量过程' for e,s,c in zip(self.data['edge'],self.data['sid'],self.data['chain_m'])])
        warning='出现反向流量，请检查初始水面与边界。' if r['reverse_flow'] else ''
        self.status.setStyleSheet('color:#a3440b' if warning else 'color:#176850')
        self.status.setText(warning+f"流量范围 {r['flow_range_m3s'][0]:.2f} 至 {r['flow_range_m3s'][1]:.2f} m³/s    ·    最大水量残差 {r['balance_max_m3']:.4g} m³    ·    超测量范围 {r['extended']} 个断面时次    ·    {folder}")
    def update_view(self,i):
        if i<0:return
        d=self.data;q=d['flow_m3s'][:,i];scene=self.plot.scene();scene.clear()
        parts=self.data['roughness_zones'][i]
        desc='统一糙率' if len(parts)==1 else f'左岸 {parts[1,0]:.1f} m   右岸 {parts[2,0]:.1f} m'
        self.plot.setToolTip(desc);self.table.setToolTip(desc)
        self.table.setRowCount(len(q))
        span=max(float(np.ptp(q)),.008)
        bottom=(q.min()+q.max()-span)/2
        y=-130*(q-bottom)/span
        for k in range(5):
            scene.addLine(0,-32.5*k,450,-32.5*k,QPen(QColor('#d6e3ed')))
            scene.addSimpleText(f'{bottom+k*span/4:.3f}').setPos(-76,-32.5*k-9)
        for j,t in enumerate(d['time_s']):
            for c,v in enumerate([t,d['stage_m'][j,i],q[j]]):self.table.setItem(j,c,QTableWidgetItem(f'{v:.5f}'))
            if j:scene.addLine(450*(j-1)/(len(q)-1),y[j-1],450*j/(len(q)-1),y[j],QPen(QColor('#087bb0'),2))
        scene.addSimpleText(f"{d['time_s'][0]:g} s").setPos(0,2)
        scene.addSimpleText(f"{d['time_s'][-1]:g} s").setPos(425,2)
        scene.setSceneRect(-80,-147,555,176);self.plot.fitInView(scene.sceneRect(),Qt.KeepAspectRatio)
    def reject(self):
        if not self.worker.isRunning():super().reject()
    def closeEvent(self,e):
        if self.worker.isRunning():e.ignore()
        else:super().closeEvent(e)
