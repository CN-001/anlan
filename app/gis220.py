"""Projected survey editor. Geometry is a draft until published as a new version."""
from app.dialog_layout import dialog_layout
from PySide6.QtWidgets import *
from PySide6.QtGui import *
from PySide6.QtCore import Qt,QPointF,QRectF,QTimer
from application.gis220 import Terrain,model,ROOT,BAXTER,Vault,convert
from app.icons import icon
import numpy as np,fiona
from pathlib import Path

class Map(QGraphicsView):
    def __init__(self,host):
        super().__init__();self.host=host;self.scene_=QGraphicsScene(self);self.setScene(self.scene_)
        self.setRenderHint(QPainter.Antialiasing);self.setBackgroundBrush(QColor('#eef3f6'))
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag);self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse);self.setMouseTracking(True)
    def wheelEvent(self,e):
        f=1.25 if e.angleDelta().y()>0 else .8
        self.scale(f,f)
    def mousePressEvent(self,e):
        point=self.mapToScene(e.position().toPoint());w=self.host
        if w.drawing:
            if e.button()==Qt.RightButton:w.finish()
            else:w.draft.append([point.x(),-point.y()]);w.draw()
            return
        if w.edit.isChecked():
            a=np.array([point.x(),-point.y()])
            choices=[]
            for i,line in enumerate(w.lines):
                ds=np.linalg.norm(line-a,axis=1);j=int(ds.argmin());choices.append((ds[j],i,j))
            if choices and min(choices)[0]*self.transform().m11()<14:self.hit=min(choices)[1:];return
        self.start=e.position();super().mousePressEvent(e)
    def mouseReleaseEvent(self,e):
        w=self.host
        if hasattr(self,'hit'):
            i,j=self.hit;del self.hit
            p=self.mapToScene(e.position().toPoint());old=w.lines[i][j].copy();w.remember()
            if j in (0,len(w.lines[i])-1):
                for line in w.lines:
                    for k in [0,-1]:
                        if np.array_equal(line[k],old):line[k]=[p.x(),-p.y()]
            else:w.lines[i][j]=[p.x(),-p.y()]
            w.invalidate();return
        super().mouseReleaseEvent(e)
        if not w.drawing and hasattr(self,'start') and (self.start-e.position()).manhattanLength()<4:
            for item in self.items(e.position().toPoint()):
                if item.data(0) is not None:w.sel.setCurrentIndex(item.data(0));break
    def mouseMoveEvent(self,e):
        p=self.mapToScene(e.position().toPoint())
        self.host.coord.setText(f'E {p.x():,.2f}    N {-p.y():,.2f}    ·    {self.host.dem.crs}')
        super().mouseMoveEvent(e)

class SurveyGIS(QDialog):
    def __init__(self,host,custom=None):
        super().__init__(host);self.setWindowTitle('河网建模与地形测量   /   M2.22');self.resize(1230,760)
        self.drawing=False;self.draft=[];self.history=[];self.dirty=False
        self.area=ROOT/'spatial'/'Baxter' if custom is None else custom[0]
        self.dem=Terrain(sorted(BAXTER.glob('*.tif')),.3048) if custom is None else custom[1]
        self.vault=Vault(self.area);self.v,meta=self.vault.current()
        if meta:
            if meta['terrain']!=self.dem.hashes or meta['vertical_factor']!=self.dem.zscale:raise ValueError('地形来源已变化')
            with fiona.open(self.vault.path(meta['files']['model.gpkg']),layer='reaches') as src:
                self.lines=[np.array(r.geometry.coordinates) for r in sorted(src,key=lambda r:r.properties['edge'])]
        elif custom is None:self.lines=model(ROOT/'artifacts/Baxter220-4b6fb4/base.hdf')
        else:self.lines=custom[2]
        outer=dialog_layout(self);outer.setSpacing(8);top=QHBoxLayout();outer.addLayout(top)
        self.map=Map(self)
        for name,key,fn in [('导入','folder',self.open_data),('全图','home',self.fit),('绘河段','river',self.begin),('移顶点','edit',self.edit_mode),('撤销','line',self.undo),('批量提取','cross',self.extract),('保存版本','db',self.save),('导出空间库','out',self.export)]:
            b=QPushButton(icon(key),name);top.addWidget(b);b.clicked.connect(fn)
            if name=='移顶点':self.edit=b;b.setCheckable(True)
            if name=='批量提取':b.setStyleSheet('background:#096fae;color:white;padding:8px')
        top.addStretch()
        line=QHBoxLayout();outer.addLayout(line)
        for label,fn in [('拆分支流汇口',self.split),('非恒定流试算',self.simulate)]:
            btn=QPushButton(label);btn.clicked.connect(fn);line.addWidget(btn)
        line.addStretch()
        body=QHBoxLayout();outer.addLayout(body,1);left=QVBoxLayout();body.addLayout(left)
        title=QLabel(self.area.name+'    /    地形测量');title.setStyleSheet('font-size:17px;font-weight:bold;color:#164766;padding:8px');left.addWidget(title)
        left.addWidget(QLabel(f'{self.dem.crs.to_string()[:22]}   ·   {len(self.dem.files)} 块 DEM\n高程换算系数  {self.dem.zscale:g}'))
        form=QFormLayout();left.addLayout(form);self.fields={}
        for k,label,default in [('spacing','沿程间距 m',250),('width','断面全宽 m',300),('sample','采样间距 m',5),('snap','端点吸附 m',1)]:
            x=QDoubleSpinBox();x.setRange(.1,50000);x.setValue(meta['config'][k] if meta else default);form.addRow(label,x);self.fields[k]=x;x.valueChanged.connect(self.invalidate)
        self.edges=QListWidget();self.edges.setFixedWidth(250);left.addWidget(self.edges,1)
        self.info=QLabel();self.info.setWordWrap(True);self.info.setFixedWidth(245);self.info.setStyleSheet('padding:10px;background:#e7f2f9;color:#174966');left.addWidget(self.info)
        view=QVBoxLayout();body.addLayout(view,1);view.addWidget(self.map,5)
        self.sel=QComboBox();self.sel.currentIndexChanged.connect(self.select);view.addWidget(self.sel)
        self.graph=QGraphicsView();self.graph.setScene(QGraphicsScene(self.graph));self.graph.setRenderHint(QPainter.Antialiasing);view.addWidget(self.graph,2)
        self.coord=QLabel('沿水流方向绘制，右键结束。仅端点建立连接，跨越河段不会自动生成节点。');outer.addWidget(self.coord)
        a=self.dem.overview();lo,hi=np.nanpercentile(a,[2,98]);q=np.clip((np.nan_to_num(a,nan=lo)-lo)/max(hi-lo,.001),0,1)
        rgb=np.array([np.interp(q,[0,.35,.7,1],c) for c in [[171,196,227,213],[208,219,222,196],[198,173,172,145]]]).transpose(1,2,0)
        dy,dx=np.gradient(q);rgb+=np.clip(140*(dx+dy),-35,35)[:,:,None];rgb[~np.isfinite(a)]=[238,243,246]
        pix=np.ascontiguousarray(rgb.clip(0,255),dtype=np.uint8)
        self.pix=QPixmap.fromImage(QImage(pix.data,pix.shape[1],pix.shape[0],pix.strides[0],QImage.Format_RGB888).copy())
        self.data=None;self.extract();self.dirty=False;QTimer.singleShot(0,self.fit)
    def open_data(self):
        vector,_=QFileDialog.getOpenFileName(self,'导入有投影信息的河网线',str(ROOT),'矢量 (*.gpkg *.shp *.geojson)')
        if not vector:return
        files,_=QFileDialog.getOpenFileNames(self,'选择同一投影的 DEM 分块',str(Path(vector).parent),'地形 (*.tif *.tiff)')
        if not files:return
        unit,ok=QInputDialog.getItem(self,'高程单位','确认原始栅格高程单位',['米','国际英尺','美制测量英尺'],0,False)
        if not ok:return
        try:
            layers=fiona.listlayers(vector)
            layer,ok=QInputDialog.getItem(self,'河道中心线','选择图层',layers,0,False)
            if not ok:return
            dem=Terrain(files,{'米':1,'国际英尺':.3048,'美制测量英尺':1200/3937}[unit])
            from application.gis220 import import_lines
            lines=import_lines(vector,layer,dem.crs)
            import hashlib
            token=hashlib.sha256((str(Path(vector).resolve())+layer+str(dem.hashes)+str(dem.zscale)+str([a.tobytes() for a in lines])).encode()).hexdigest()[:16]
            SurveyGIS(self,(ROOT/'spatial'/token,dem,lines)).exec()
        except Exception as exc:QMessageBox.warning(self,'无法导入',str(exc))
    def fit(self):
        self.map.fitInView(self.map.sceneRect(),Qt.KeepAspectRatio);self.graph.fitInView(self.graph.scene().itemsBoundingRect(),Qt.KeepAspectRatio)
    def remember(self):
        self.history=(self.history+[[x.copy() for x in self.lines]])[-30:]
    def invalidate(self):
        self.dirty=True;self.data=None;self.sel.clear();self.edges.clear();self.graph.scene().clear();self.info.setText('草案已变更，请重新提取并检查拓扑。');self.draw()
    def begin(self):
        self.drawing=True;self.edit.setChecked(False);self.draft=[];self.info.setText('左键添加节点，按水流方向绘制。右键结束，端点按吸附容差连接。')
    def finish(self):
        self.drawing=False
        if len(self.draft)>1:
            self.remember();self.lines.append(np.array(self.draft));self.draft=[];self.invalidate()
        else:self.draft=[];self.draw()
    def edit_mode(self):
        self.drawing=False;self.draft=[];self.draw()
    def undo(self):
        if self.draft:self.draft.pop();self.draw()
        elif self.history:self.lines=self.history.pop();self.invalidate()
    def extract(self):
        try:
            if self.drawing:self.finish()
            self.config={k:w.value() for k,w in self.fields.items()}
            self.data=self.dem.extract(self.lines,**self.config)
            edges,cuts,d,z=self.data
            nodes={}
            for i,a,b,_ in sorted(edges):
                for j,key in [(0,a),(-1,b)]:
                    self.lines[i][j]=nodes.setdefault(key,self.lines[i][j].copy())
            self.edges.clear()
            for i,a,b,length in edges:self.edges.addItem(f'河段 {i+1}    N{a+1} → N{b+1}    {length/1000:.2f} km')
            self.info.setText(f'{len(nodes)} 节点   ·   {len(edges)} 河段\n{len(cuts)} 条断面   ·   {z.size:,} 点\n{np.isnan(z).sum()} 个缺测点，缺测断面不可直接求解。')
            self.sel.clear();self.sel.addItems([f'XS {j+1:03}    /    河段 {i+1}    /    沿程 {x:,.1f} m' for j,(i,x,_) in enumerate(cuts)])
            self.sel.setCurrentIndex(len(cuts)//2);self.draw()
        except Exception as exc:self.invalidate();self.info.setText(str(exc))
    def draw(self):
        scene=self.map.scene();scene.clear()
        l,b,r,t=self.dem.bounds;item=scene.addPixmap(self.pix);item.setPos(l,-t);item.setTransform(QTransform.fromScale((r-l)/self.pix.width(),(t-b)/self.pix.height()))
        self.map.setSceneRect(QRectF(l,-t,r-l,t-b))
        def stroke(xy,color,width):
            path=QPainterPath(QPointF(xy[0][0],-xy[0][1]))
            for x,y in xy[1:]:path.lineTo(x,-y)
            pen=QPen(QColor(color),width);pen.setCosmetic(True);return scene.addPath(path,pen)
        for line in self.lines:
            stroke(line,'white',5);stroke(line,'#0875b4',2.7)
            for x,y in line[[0,-1]]:
                marker=scene.addEllipse(-4,-4,8,8,QPen(Qt.white),QBrush(QColor('#07547b')));marker.setFlag(QGraphicsItem.ItemIgnoresTransformations);marker.setPos(x,-y)
        if self.data:
            for j,(_,_,xy) in enumerate(self.data[1]):
                chosen=j==self.sel.currentIndex()
                stroke(xy,'#ed6a26' if chosen else '#256c63',3.5 if chosen else 1.2).setData(0,j)
        if self.draft:stroke(self.draft,'#e9692c',3)
    def select(self,j):
        if j<0 or not self.data:return
        _,_,x,z=self.data;y=z[j];self.draw()
        g=self.graph.scene();g.clear()
        if not np.isfinite(y).all():g.addText('缺测断面');return
        path=QPainterPath();height=max(.01,np.ptp(y))
        for i,(s,h) in enumerate(zip(x,y)):
            pt=QPointF(s*760/x[-1],(max(y)-h)*110/height)
            if i:path.lineTo(pt)
            else:path.moveTo(pt)
        g.addPath(path,QPen(QColor('#1b789d'),2));g.addText(f'高程 {min(y):.2f} – {max(y):.2f} m     /     宽 {x[-1]:g} m     /     纵向放大显示').setPos(0,-26)
        self.graph.fitInView(g.itemsBoundingRect(),Qt.KeepAspectRatio)
    def split(self):
        from application.junction221 import split_tributaries
        from application.gis220 import network
        if self.drawing:return self.info.setText('请先结束绘制')
        try:
            snap=self.fields['snap'].value()
            lines=split_tributaries(self.lines,snap/self.dem.unit)
            if len(lines)==len(self.lines):return self.info.setText('未找到需要拆分的支流末端')
            network(lines,self.dem.unit,self.fields['spacing'].value(),self.fields['width'].value(),snap)
            self.remember();self.lines=lines;self.invalidate()
        except Exception as e:self.info.setText(str(e))
    def simulate(self):
        if self.drawing or self.dirty or not self.v or not self.data:return self.info.setText('请先提取断面并保存当前版本。')
        from app.river221 import River
        River(self).exec()
    def save(self):
        if not self.data or self.drawing:return self.info.setText('请先完成编辑和批量提取。')
        try:
            self.v,_=self.dem.publish(self.area,self.v,self.lines,self.config,self.data)
            self.dirty=False;self.info.setText(f'已提交空间工程 V{self.v}，原始水力工程保持独立。')
        except Exception as e:self.info.setText(str(e))
    def export(self):
        if self.dirty or not self.v:return self.info.setText('请先保存当前版本。')
        from shutil import copyfileobj
        path,_=QFileDialog.getSaveFileName(self,'导出河网与断面线',str(self.area/'network.gpkg'),'GeoPackage (*.gpkg)')
        if path:
            try:
                v,m=self.vault.current()
                if v!=self.v:raise ValueError('版本变化，请重开')
                with self.vault.path(m['files']['model.gpkg']).open('rb') as src,open(path,'xb') as dst:copyfileobj(src,dst)
            except Exception as exc:self.info.setText(str(exc))
    def reject(self):
        if (self.dirty or self.draft) and QMessageBox.question(self,'空间草案','放弃未保存的修改？')!=QMessageBox.Yes:return
        super().reject()


