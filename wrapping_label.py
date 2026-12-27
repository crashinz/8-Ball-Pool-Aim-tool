"""Reserve stable space for changing route instructions in the controls."""
from PyQt5 import QtCore,QtWidgets


class WrappingLabel(QtWidgets.QLabel):
    def __init__(self,text):
        super().__init__(text)
        self.fitting=False
        self.reserved_height=0
        self.setWordWrap(True)
        self.setSizePolicy(QtWidgets.QSizePolicy.Preferred,QtWidgets.QSizePolicy.Fixed)
        self.setAlignment(QtCore.Qt.AlignLeft|QtCore.Qt.AlignTop)

    def setText(self,text):
        super().setText(text)
        if self.isVisible():self.fit_text()
        else:QtCore.QTimer.singleShot(0,self.fit_text)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        QtCore.QTimer.singleShot(0,self.fit_text)

    def fit_text(self):
        if self.fitting or self.width()<200:return
        self.fitting=True
        try:
            previous=self.height()
            # Reserve six lines, including stylesheet padding. Bank directions
            # and uncertainty notes can exceed three lines at this panel width.
            # Keep any additional space needed by larger fonts/longer messages
            # for the rest of this session, rather than pulsing on every shot.
            self.setMinimumHeight(0)
            self.setMaximumHeight(16777215)
            needed=self.heightForWidth(self.width())
            margins=self.contentsMargins()
            reserve=self.fontMetrics().lineSpacing()*6+margins.top()+margins.bottom()+self.margin()*2+4
            self.reserved_height=max(self.reserved_height,reserve,needed+4)
            self.setFixedHeight(self.reserved_height)
            if previous!=self.reserved_height:
                self.updateGeometry()
                window=self.window()
                if window is not self:
                    window.adjustSize()
                    owner=window.parentWidget()
                    if owner is not None and hasattr(owner,'alignment'):owner.alignment.keep_controls_visible()
        finally:self.fitting=False
