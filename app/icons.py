from PySide6.QtSvg import QSvgRenderer
from PySide6.QtGui import QPixmap,QIcon,QPainter
ART={
'folder':'<path fill="#ffda84" d="M3 9V6H13L16 10H29V26H3Z"/><path fill="#fff1bd" d="M3 26L6 13H30L27 26Z"/>',
'map':'<path fill="#b5dfc7" d="M3 7L12 3L21 7L29 3V25L21 29L12 25L3 29Z"/><path d="M12 3V25M21 7V29"/><path stroke="#1687ce" stroke-width="3" d="M4 21Q10 8 16 16T29 10"/>',
'layers':'<path fill="#b3d7fe" d="M2 10L16 3L30 10L16 17Z"/><path d="M3 15L16 22L29 15M3 21L16 28L29 21"/>',
'select':'<rect x="3" y="3" width="21" height="21" stroke-dasharray="3 3"/><path fill="#92c9ff" d="M12 10L29 19L22 21L26 28L22 30L18 23L13 28Z"/>',
'zoom':'<circle cx="13" cy="13" r="9" fill="#d8ecfd"/><path d="M20 20L29 29M8 13H18M13 8V18"/>',
'home':'<path d="M3 11V4H10M21 4H29V11M3 21V28H10M21 28H29V21"/><circle cx="16" cy="16" r="7" fill="#d2e8fc"/><path d="M9 16H23M16 9V23"/>',
'cross':'<path d="M2 6L8 10L13 25H21L26 10L31 7" stroke="#966532" stroke-width="2.4"/><path fill="#73c4f5" d="M10 15H24L21 24H13Z"/><path stroke="#cf703c" d="M3 3V15M29 3V15"/>',
'line':'<path d="M4 25L13 10L22 18L28 4" stroke="#178f99" stroke-width="3"/>'+''.join(f'<rect x="{x-2}" y="{y-2}" width="4" height="4" fill="#fff"/>' for x,y in [(4,25),(13,10),(22,18),(28,4)]),
'gate':'<path d="M4 27V6H28V27M2 27H30M16 2V12M10 2H22"/><rect x="8" y="11" width="16" height="10" fill="#bbd1e3"/><path stroke="#1894cf" d="M7 24H25M7 29H25"/>',
'river':'<path d="M3 4C29 8 1 20 24 30L30 25C8 17 32 12 12 3Z" fill="#66bce7"/><path d="M18 14L29 10" stroke="#009ab2" stroke-width="3"/>',
'db':'<path fill="#d1e7f7" d="M5 8V24A11 5 0 0 0 27 24V8"/><ellipse cx="16" cy="8" rx="11" ry="5" fill="#eaf6ff"/><path d="M5 15A11 5 0 0 0 27 15"/>',
'chart':'<path d="M3 3V28H30"/><path stroke="#1383cb" stroke-width="2.5" d="M6 24C14 22 9 9 16 8S21 17 29 14"/><path stroke="#de8038" d="M6 17L12 15L21 20L29 5"/>',
'check':'<path fill="#d3f0e4" stroke="#247457" d="M16 2L28 7V15Q28 24 16 30Q4 24 4 15V7Z"/><path stroke="#128557" stroke-width="3" d="M9 15L14 20L23 10"/>',
'out':'<path fill="#e0edf8" d="M14 5H4V28H26V18H14Z"/><path stroke="#16876c" stroke-width="2.6" d="M9 21L26 4M16 4H26V14"/>',
'edit':'<path fill="#ffcf77" d="M5 21L21 4L28 11L11 28L3 29Z"/><path d="M5 21L11 28M18 7L25 14"/>',
'run':'<path fill="#279d78" stroke="#0d7958" d="M7 3L29 16L7 29Z"/>',
'logo':'<path stroke="white" fill="#4cd4cf" d="M2 21L12 4L18 14L23 7L31 21Q21 27 16 21T2 21Z"/><path stroke="white" stroke-width="2" d="M2 27Q9 23 16 27T30 27"/>'}
from PySide6.QtGui import QColor
def icon(key):
    source='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" fill="none" stroke="#255475" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">'+ART[key]+'</svg>'
    pix=QPixmap(80,80);pix.fill(QColor("transparent"));p=QPainter(pix);QSvgRenderer(source.encode()).render(p);p.end();return QIcon(pix)

