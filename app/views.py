from PySide6.QtCore import Qt,QPointF,QRectF
from PySide6.QtGui import QColor,QPainter,QPen,QFont,QPainterPath,QPolygonF
from PySide6.QtWidgets import QWidget
import numpy as np
def pen(c,w=1):return QPen(QColor(c),w)
def text(p,x,y,s,c='#365269',size=12,b=False):
    f=QFont('Microsoft YaHei UI');f.setPixelSize(size);f.setBold(b)
    p.setFont(f);p.setPen(QColor(c));p.drawText(QPointF(x,y),s)
def path(p,points,color,width,fill=None):
    q=QPainterPath(points[0])
    for a in points[1:]:q.lineTo(a)
    if fill:p.fillPath(q,QColor(fill))
    st=pen(color,width);st.setCapStyle(Qt.RoundCap);st.setJoinStyle(Qt.RoundJoin)
    p.strokePath(q,st)
class Map(QWidget):
    def __init__(self,host):
        super().__init__();self.host=host;self.center=np.array([409312.,1803600.]);self.extent=7900.;self.drag=None;self.layers=[True]*3
        self.geometry={"features":[[line.tolist()] for line in host.data.lines]}
        self.index=Index(self.geometry)
        self.setMouseTracking(True)
    def scale(self):return self.width()/self.extent
    def xy(self,v):
        x,y=(v-self.center)*self.scale()
        return QPointF(self.width()/2+x,self.height()/2-y)
    def wheelEvent(self,e):
        self.extent=np.clip(self.extent*(.8 if e.angleDelta().y()>0 else 1.25),700,26000);self.update()
    def mousePressEvent(self,e):
        self.start=self.drag=e.position()
    def mouseMoveEvent(self,e):
        if self.drag is not None:
            d=e.position()-self.drag;self.center+=np.array([-d.x(),d.y()])/self.scale();self.drag=e.position();self.update()
        self.host.coord.setText(f'E  {self.center[0]+(e.position().x()-self.width()/2)/self.scale():,.1f}     N  {self.center[1]-(e.position().y()-self.height()/2)/self.scale():,.1f}   ftUS')
    def mouseReleaseEvent(self,e):
        self.drag=None
        if (e.position()-self.start).manhattanLength()>4:return
        if not self.layers[2]:return
        x,y=self.center+np.array([e.position().x()-self.width()/2,self.height()/2-e.position().y()])/self.scale()
        hit=closest(self.geometry,self.index,x,y,13/self.scale())
        if hit is not None:self.host.select(hit)
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing);p.setRenderHint(QPainter.SmoothPixmapTransform)
        h=self.host;m=h.data;b=m.bounds;w=self.width();height=self.height()
        p.fillRect(self.rect(),QColor('#edf1ec'))
        if self.layers[0]:p.drawImage(QRectF(self.xy(np.array([b.left,b.top])),self.xy(np.array([b.right,b.bottom]))),self.host.relief)
        if self.layers[1]:
            pts=[self.xy(v) for v in m.river]
            for c,r in [('#402d898e',230),('#ffffff',106),('#226e9a',95),('#74bce5',84),('#37a3db',52),('#2086bd',8)]:
                path(p,pts,c,max(1.2,r*self.scale()))
        if self.layers[2]:
            for j,a in enumerate(m.lines):
                ps=[self.xy(x) for x in a]
                if j!=h.idx:
                    path(p,ps,'#c5217274',1.6)
                    if j%3==0:text(p,ps[-1].x()+4,ps[-1].y()-3,m.rs[j],'#1c5a59',11,True)
            ps=[self.xy(x) for x in m.lines[h.idx]]
            path(p,ps,'#ffffff',6);path(p,ps,'#ec6930',3.4)
            for t in [ps[0],ps[-1]]:
                p.setPen(pen('#ffffff',1.6));p.setBrush(QColor('#e55d21'));p.drawEllipse(t,4,4)
            x,y=ps[0].x(),ps[0].y()
            p.setPen(Qt.NoPen);p.setBrush(QColor('#133a57'));p.drawRoundedRect(QRectF(x-55,y+10,110,27),4,4)
            text(p,x-45,y+29,'RS  '+m.rs[h.idx],'white',13,True)
        p.setBrush(QColor('#f4ffffff'));p.setPen(pen('#a8b9bb'));p.drawRoundedRect(QRectF(14,14,215,32),4,4)
        text(p,25,35,'White River    /    Muncie    ·    p01','#26445a',12,True)
        text(p,w-40,32,'N','#153951',14,True)
        path(p,[QPointF(w-35,38),QPointF(w-44,69),QPointF(w-35,61),QPointF(w-26,69),QPointF(w-35,38)],'#18354d',1,'#18354d')
        length=next(v for v in (10,20,50,100,200,500,1000,2000,5000,10000,20000) if v*self.scale()/.30480061>=58)
        l=length*self.scale()/.30480061
        p.fillRect(QRectF(12,height-48,l+28,37),QColor('#dbffffff'))
        text(p,23,height-29,str(length)+' m','#193946',11,True)
        path(p,[QPointF(23,height-24),QPointF(23,height-19),QPointF(23+l,height-19),QPointF(23+l,height-24)],'#193946',2)
        p.end()
class Chart(QWidget):
    def __init__(self,host,profile=False):
        super().__init__();self.host=host;self.profile=profile;self.setMinimumHeight(122)
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        m=self.host.data;i=self.host.idx;w=self.width()-94;h=self.height()-52
        p.fillRect(self.rect(),QColor('white'))
        if self.profile:x,y=m.profiles[i].T
        else:x,y=m.times,m.h[:,i]
        low,high=np.floor(min(y)),np.ceil(max(y)+.01)
        X=lambda a:61+(a-x[0])*w/(x[-1]-x[0])
        Y=lambda a:18+(high-a)*h/(high-low)
        for a in np.linspace(low,high,5):
            path(p,[QPointF(61,Y(a)),QPointF(w+61,Y(a))],'#dae4eb',1);text(p,10,Y(a)+4,f'{a:.2f}',size=11)
        for a in np.linspace(x[0],x[-1],7):
            path(p,[QPointF(X(a),18),QPointF(X(a),h+18)],'#e3eaf0',1);text(p,X(a)-13,h+39,f'{a:.0f} m' if self.profile else f'{a:02.0f}:00',size=11)
        ps=[QPointF(X(a),Y(b)) for a,b in zip(x,y)]
        q=QPainterPath(ps[0])
        for a in ps[1:]:q.lineTo(a)
        q.lineTo(w+61,h+18);q.lineTo(61,h+18);q.closeSubpath()
        if self.profile:
            z=max(m.h[:,i]);p.save();p.setClipRect(QRectF(61,18,w,h+1))
            p.fillRect(QRectF(61,Y(z),w,h+18-Y(z)),QColor('#b5e2f9'))
            path(p,[QPointF(61,Y(z)),QPointF(61+w,Y(z))],'#1b90c6',2)
            p.fillPath(q,QColor('#e6dfcf'));path(p,ps,'#816845',2);p.restore()
        else:
            p.fillPath(q,QColor('#e4f2ff'));path(p,ps,'#1477c8',2.3)
            j=int(np.argmax(y));a=ps[j];p.setBrush(QColor('#fff'));p.setPen(pen('#126ab1',2));p.drawEllipse(a,4,4)
            text(p,min(a.x()+10,self.width()-143),a.y()+32,f'{y[j]:.3f} m  ·  {j//12:02}:{j%12*5:02}','#056ab2',12,True)
        p.end()



from domain.spatial_index import Index,closest
