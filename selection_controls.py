"""Readable, visibly selectable lists on the dark control panel."""
from PyQt5 import QtCore,QtGui,QtWidgets


class ChoiceBox(QtWidgets.QComboBox):
    def paintEvent(self,event):
        super().paintEvent(event)
        # An explicit chevron survives Windows theme and stylesheet changes.
        painter=QtGui.QPainter(self);painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setPen(QtGui.QPen(QtGui.QColor('#19232d'),2))
        x=self.width()-14;y=self.height()/2
        painter.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(x-4,y-2),QtCore.QPointF(x,y+2),QtCore.QPointF(x+4,y-2)]))


def style_choice(combo):
    combo.setView(QtWidgets.QListView())
    combo.setStyleSheet('QComboBox { background: #f4f6f8; color: #19232d; border: 1px solid #92a1af; border-radius: 3px; padding: 5px; padding-right: 28px; }'
        'QComboBox::drop-down { width: 26px; border-left: 1px solid #92a1af; background: #dfe7ee; }'
        'QComboBox::down-arrow { image: none; }')
    combo.view().setStyleSheet('QListView { background: #f4f6f8; color: #19232d; selection-background-color: #c7e4f5; selection-color: #102536; }'
        'QListView::item { padding: 6px; } QListView::item:selected { background: #c7e4f5; color: #102536; }')
    palette=combo.palette()
    for group in (QtGui.QPalette.Active,QtGui.QPalette.Inactive,QtGui.QPalette.Disabled):
        for role,color in ((QtGui.QPalette.Base,'#f4f6f8'),(QtGui.QPalette.Text,'#19232d'),
                           (QtGui.QPalette.Button,'#f4f6f8'),(QtGui.QPalette.ButtonText,'#19232d'),
                           (QtGui.QPalette.Highlight,'#c7e4f5'),(QtGui.QPalette.HighlightedText,'#102536')):
            palette.setColor(group,role,QtGui.QColor(color))
    combo.setPalette(palette);combo.view().setPalette(palette)
    return combo
