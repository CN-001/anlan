"""Keep all actions reachable even on small logical displays."""
from PySide6.QtWidgets import QWidget,QVBoxLayout,QScrollArea,QFrame
def dialog_layout(dialog):
    screen=dialog.screen().availableGeometry()
    target=dialog.size()
    outer=QVBoxLayout(dialog);outer.setContentsMargins(0,0,0,0)
    view=QScrollArea(dialog);view.setWidgetResizable(True);view.setFrameShape(QFrame.NoFrame)
    content=QWidget();content.setMinimumSize(target.width()-24,target.height()-24)
    layout=QVBoxLayout(content)
    view.setWidget(content);outer.addWidget(view)
    dialog.resize(min(target.width(),max(320,screen.width()-24)),min(target.height(),max(240,screen.height()-62)))
    return layout
