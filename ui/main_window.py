from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow,
    QStackedWidget, QStyle, QTableWidget, QVBoxLayout, QWidget,
)

from ui.attendance_page import AttendancePage
from ui.dashboard_page import DashboardPage
from ui.face_enrollment_page import FaceEnrollmentPage
from ui.live_monitor_page import LiveMonitorPage
from ui.settings_page import SettingsPage
from ui.student_management_page import StudentManagementPage
from ui.theme import APP_STYLESHEET, PAGE_SUBTITLES
from ui.workers import ModelLoaderThread

PAGE_NAMES = ["Dashboard", "Live Monitoring", "Student Management", "Face Enrollment",
              "Attendance Records", "Settings"]


class MainWindow(QMainWindow):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.setWindowTitle("AI Classroom Assistant")
        self.setMinimumSize(1040, 680)
        self.resize(1360, 850)
        self.setStyleSheet(APP_STYLESHEET)

        self.dashboard = DashboardPage(ctx)
        self.live = LiveMonitorPage(ctx)
        self.students = StudentManagementPage(ctx)
        self.enrollment = FaceEnrollmentPage(ctx)
        self.attendance = AttendancePage(ctx)
        self.settings = SettingsPage(ctx)
        self.pages = [self.dashboard, self.live, self.students, self.enrollment, self.attendance, self.settings]

        central = QWidget()
        shell = QHBoxLayout(central)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(224)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(12, 22, 12, 14)
        side_layout.setSpacing(8)

        brand = QFrame()
        brand.setObjectName("BrandBlock")
        brand_layout = QVBoxLayout(brand)
        brand_layout.setContentsMargins(10, 0, 10, 18)
        brand_layout.setSpacing(4)
        brand_title = QLabel("CLASSROOM AI")
        brand_title.setObjectName("BrandTitle")
        brand_subtitle = QLabel("ATTENDANCE WORKSPACE")
        brand_subtitle.setObjectName("BrandSubtitle")
        brand_layout.addWidget(brand_title)
        brand_layout.addWidget(brand_subtitle)
        side_layout.addWidget(brand)

        nav_label = QLabel("WORKSPACE")
        nav_label.setStyleSheet("color:#7387a4; font-size:8pt; font-weight:700; padding:8px 12px 2px;")
        side_layout.addWidget(nav_label)
        self.nav = QListWidget()
        self.nav.setSpacing(2)
        self.nav.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        icon_names = [QStyle.StandardPixmap.SP_ComputerIcon, QStyle.StandardPixmap.SP_MediaPlay,
                      QStyle.StandardPixmap.SP_DirHomeIcon, QStyle.StandardPixmap.SP_FileDialogContentsView,
                      QStyle.StandardPixmap.SP_FileDialogDetailedView, QStyle.StandardPixmap.SP_FileDialogInfoView]
        for name, icon in zip(PAGE_NAMES, icon_names):
            item = QListWidgetItem(self.style().standardIcon(icon), name)
            item.setSizeHint(item.sizeHint())
            self.nav.addItem(item)
        side_layout.addWidget(self.nav, 1)

        footer = QLabel("LOCAL AI PROTOTYPE\nCamera processing • Attendance tools")
        footer.setObjectName("SidebarFooter")
        footer.setWordWrap(True)
        side_layout.addWidget(footer)
        shell.addWidget(sidebar)

        right = QWidget()
        right.setStyleSheet("background:#f4f7fb;")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(22, 18, 22, 10)
        right_layout.setSpacing(14)

        topbar = QFrame()
        topbar.setObjectName("TopBar")
        top_layout = QHBoxLayout(topbar)
        top_layout.setContentsMargins(20, 13, 18, 13)
        title_col = QVBoxLayout()
        title_col.setSpacing(3)
        self.page_title = QLabel("Dashboard")
        self.page_title.setObjectName("PageTitle")
        self.page_subtitle = QLabel(PAGE_SUBTITLES["Dashboard"])
        self.page_subtitle.setObjectName("PageSubtitle")
        self.page_subtitle.setWordWrap(True)
        title_col.addWidget(self.page_title)
        title_col.addWidget(self.page_subtitle)
        top_layout.addLayout(title_col, 1)
        badge = QLabel("PROJECT PROTOTYPE")
        badge.setObjectName("TopBadge")
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        top_layout.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)
        right_layout.addWidget(topbar)

        surface = QFrame()
        surface.setObjectName("ContentSurface")
        surface_layout = QVBoxLayout(surface)
        surface_layout.setContentsMargins(8, 4, 8, 4)
        self.stack = QStackedWidget()
        self.stack.setContentsMargins(0, 0, 0, 0)
        for page in self.pages:
            if page.layout() is not None:
                page.layout().setContentsMargins(18, 18, 18, 18)
                page.layout().setSpacing(14)
            self.stack.addWidget(page)
            for table in page.findChildren(QTableWidget):
                table.setAlternatingRowColors(True)
                table.verticalHeader().setVisible(False)
                table.setShowGrid(False)
        surface_layout.addWidget(self.stack)
        right_layout.addWidget(surface, 1)
        shell.addWidget(right, 1)
        self.setCentralWidget(central)

        self._current = 0
        self.nav.currentRowChanged.connect(self._switch)
        self.students.enroll_requested.connect(self._go_enroll)
        self.settings.reload_models_requested = self.load_models
        self.loader: ModelLoaderThread | None = None
        self.nav.setCurrentRow(0)
        self.load_models()

    def _switch(self, row: int) -> None:
        if row < 0:
            return
        if row != self._current:
            self.pages[self._current].leave()
        self._current = row
        self.stack.setCurrentIndex(row)
        name = PAGE_NAMES[row]
        self.page_title.setText(name)
        self.page_subtitle.setText(PAGE_SUBTITLES.get(name, "Manage your classroom assistance system."))

    def _go_enroll(self, student_id: str) -> None:
        self.nav.setCurrentRow(PAGE_NAMES.index("Face Enrollment"))
        self.enrollment.select_student(student_id)

    def load_models(self) -> None:
        if self.loader is not None and self.loader.isRunning():
            return
        self.statusBar().showMessage("Loading AI models in the background. First startup may take a little while…")
        self.loader = ModelLoaderThread(self.ctx)
        self.loader.model_loaded.connect(self._on_model_loaded)
        self.loader.finished.connect(self._on_loader_finished)
        self.loader.start()

    def _on_model_loaded(self, which: str, ok: bool, message: str) -> None:
        label = "Face models" if which == "face" else "Person detector"
        self.statusBar().showMessage(f"{label}: {'ready' if ok else 'unavailable — ' + message}", 15000)
        self.settings.refresh_status()

    def _on_loader_finished(self) -> None:
        ready = self.ctx.face_engine.loaded and self.ctx.person_detector.loaded
        self.statusBar().showMessage("All AI models are ready." if ready else
                                     "Some AI models are unavailable. See Settings for details.")
        self.settings.refresh_status()

    def closeEvent(self, event):  # noqa: N802
        for page in self.pages:
            page.shutdown()
        if self.loader is not None and self.loader.isRunning():
            self.hide()
            self.loader.wait(120000)
        event.accept()
