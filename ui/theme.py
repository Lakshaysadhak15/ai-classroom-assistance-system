"""Visual theme for the existing PySide6 UI. No application/business logic lives here."""

APP_STYLESHEET = r"""
* { font-family: 'Segoe UI', 'Inter', sans-serif; font-size: 10pt; }
QMainWindow, QWidget { background: #f4f7fb; color: #182230; }
QLabel { background: transparent; color: #263445; }
QLabel#PageTitle { font-size: 21pt; font-weight: 700; color: #15243a; }
QLabel#PageSubtitle { font-size: 9.5pt; color: #718096; }
QLabel#BrandTitle { color: #ffffff; font-size: 13pt; font-weight: 700; }
QLabel#BrandSubtitle { color: #9fb0c8; font-size: 8.5pt; }
QLabel#TopBadge { color: #1d4ed8; background: #eaf1ff; border: 1px solid #d8e5ff; border-radius: 10px; padding: 6px 10px; font-size: 8pt; font-weight: 700; }
QFrame#Sidebar { background: #101b2d; border: none; }
QFrame#BrandBlock { background: transparent; border: none; }
QFrame#MetricCard { background: #ffffff; border: 1px solid #e3eaf3; border-radius: 12px; }
QFrame#MetricCard:hover { border: 1px solid #c9d9f4; }
QFrame#TopBar { background: #ffffff; border: 1px solid #e5eaf2; border-radius: 14px; }
QFrame#ContentSurface { background: #ffffff; border: 1px solid #e5eaf2; border-radius: 14px; }
QListWidget { background: transparent; border: none; outline: none; padding: 10px 8px; color: #c7d2e2; }
QListWidget::item { min-height: 42px; padding: 8px 12px; margin: 3px 0; border-radius: 9px; color: #c7d2e2; }
QListWidget::item:hover { background: #1c2a40; color: #ffffff; }
QListWidget::item:selected { background: #2d5bd1; color: #ffffff; font-weight: 600; }
QLabel#SidebarFooter { color: #8fa0b8; font-size: 8.5pt; padding: 12px 10px; }
QGroupBox { background: #ffffff; border: 1px solid #e1e8f0; border-radius: 12px; margin-top: 16px; padding: 18px 12px 12px 12px; font-weight: 650; color: #26374b; }
QGroupBox::title { subcontrol-origin: margin; left: 14px; padding: 0 6px; color: #33465f; }
QPushButton { background: #edf2f8; color: #26374b; border: 1px solid #dce4ef; border-radius: 8px; padding: 9px 13px; min-height: 18px; font-weight: 600; }
QPushButton:hover { background: #e1eaf6; border-color: #c5d3e5; }
QPushButton:pressed { background: #d4e0f0; }
QPushButton:disabled { background: #f2f4f7; color: #a0a9b5; border-color: #e7ebf0; }
QPushButton#PrimaryButton { background: #2858c8; color: black; border: 1px solid #2858c8; }
QPushButton#PrimaryButton:hover { background: #214bb0; }
QPushButton#DangerButton { background: #fff0f0; color: #b42332; border: 1px solid #f3d0d3; }
QLineEdit, QComboBox, QDateEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit { background: #ffffff; border: 1px solid #d9e2ee; border-radius: 8px; padding: 8px 10px; selection-background-color: #cfe0ff; min-height: 18px; }
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus { border: 1px solid #5684e8; }
QComboBox::drop-down, QDateEdit::drop-down { border: none; width: 24px; }
QTableWidget { background: #ffffff; alternate-background-color: #f7f9fc; border: 1px solid #e2e8f0; border-radius: 10px; gridline-color: #edf1f6; selection-background-color: #e7efff; selection-color: #173e91; outline: none; }
QTableWidget::item { padding: 7px; border-bottom: 1px solid #f0f3f7; }
QHeaderView::section { background: #f5f7fb; color: #5b6b80; border: none; border-bottom: 1px solid #e2e8f0; padding: 10px 8px; font-weight: 700; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #cbd5e1; border-radius: 5px; min-height: 25px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: #cbd5e1; border-radius: 5px; min-width: 25px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QStatusBar { background: #ffffff; color: #617187; border-top: 1px solid #e5eaf2; }
QMessageBox, QDialog { background: #f4f7fb; }
QListWidget#MarkedList { background: #f8fafd; border: 1px solid #e3eaf3; border-radius: 9px; }
"""

PAGE_SUBTITLES = {
    "Dashboard": "A quick overview of classroom activity and system readiness.",
    "Live Monitoring": "Manage the attendance session and monitor camera recognition in real time.",
    "Student Management": "Create student records, review enrollment, and manage face samples.",
    "Face Enrollment": "Capture and manage face samples for registered students.",
    "Attendance Records": "Review, filter, audit, and export attendance records.",
    "Settings": "Configure recognition behavior, camera selection, and local data backups.",
}
