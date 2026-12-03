"""Dialogs sized in logical pixels, including Windows frames and large text settings."""
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QDialog as QtDialog, QWidget, QScrollArea, QVBoxLayout,
    QDialogButtonBox, QLayout, QFormLayout, QLabel)


class QDialog(QtDialog):
    def exec(self):
        self.ensurePolished()
        area = self.screen().availableGeometry()
        width, height = max(240, area.width() - 32), max(180, area.height() - 64)
        for label in self.findChildren(QLabel):
            if len(label.text()) > 60:
                label.setWordWrap(True)
        for form in self.findChildren(QFormLayout):
            form.setRowWrapPolicy(QFormLayout.WrapLongRows)
            form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        layout = self.layout()
        if layout:
            layout.activate()
        desired_width = min(width, max(self.width(), min(640, width)))
        desired_height = min(height, max(self.height(), layout.totalHeightForWidth(desired_width) if layout else 0))
        if layout and (layout.minimumSize().height() > height or layout.minimumSize().width() > width or layout.hasHeightForWidth()):
            # Keep the action footer outside the scrolling form.
            footer = None
            last = layout.itemAt(layout.count() - 1) if layout.count() else None
            if last and (last.layout() or isinstance(last.widget(), QDialogButtonBox)):
                footer = layout.takeAt(layout.count() - 1)
            body = QWidget()
            body.setLayout(layout)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(body)
            outer = QVBoxLayout(self)
            outer.addWidget(scroll, 1)
            if footer:
                if footer.layout():
                    outer.addLayout(footer.layout())
                else:
                    outer.addWidget(footer.widget())
        if self.layout():
            self.layout().setSizeConstraint(QLayout.SetNoConstraint)
        self.setMinimumSize(0, 0)
        self.setMaximumSize(width, height)
        self.resize(desired_width, desired_height)
        self.move(area.x() + (area.width() - self.width()) // 2,
                  area.y() + max(32, (area.height() - self.height()) // 2))
        return super().exec()

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self.fit_frame)

    def fit_frame(self):
        if not self.isVisible():
            return
        area = self.screen().availableGeometry()
        frame, geometry = self.frameGeometry(), self.geometry()
        extra_width, extra_height = frame.width() - geometry.width(), frame.height() - geometry.height()
        self.setMinimumSize(0, 0)
        self.setMaximumSize(max(1, area.width() - extra_width - 16), max(1, area.height() - extra_height - 16))
        self.resize(min(self.width(), self.maximumWidth()), min(self.height(), self.maximumHeight()))
        frame = self.frameGeometry()
        dx = max(area.left() - frame.left(), min(0, area.right() - frame.right()))
        dy = max(area.top() - frame.top(), min(0, area.bottom() - frame.bottom()))
        self.move(self.pos().x() + dx, self.pos().y() + dy)


def error_message(detail, tr):
    text = str(detail).lower()
    if isinstance(detail, FileExistsError) or 'already exists' in text or 'winerror 183' in text:
        return tr('A file with this name already exists. Choose another name or folder.')
    if isinstance(detail, PermissionError) or 'permission' in text or 'winerror 5' in text:
        return tr('Access denied. Close other programs using the file and check folder permissions.')
    if 'space' in text or 'winerror 112' in text:
        return tr('Not enough disk space. Free some space or choose another destination.')
    if 'timed out' in text or 'timeout' in text:
        return tr('The operation timed out. Simplify the search or check your connection and try again.')
    if 'template' in text or 'formatting' in text:
        return tr('The naming template is invalid. Check field names and folder separators.')
    if isinstance(detail, FileNotFoundError) or 'no such file' in text:
        return tr('The file is unavailable. Reconnect its drive or update the folder location.')
    if isinstance(detail, ValueError):
        return tr(str(detail))
    return tr('The operation could not be completed. See details.')
