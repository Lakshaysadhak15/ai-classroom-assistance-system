from __future__ import annotations

from typing import List

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
                               QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget, QFileDialog)

from app.errors import AppError
from app.export_service import default_export_name, export_records_csv
from app.models import AttendanceRecord
from config.settings import EXPORT_DIR

COLUMNS = ["Record", "Student ID", "Name", "Session", "Date", "Marked at", "Method", "Score"]


class AttendancePage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self._records: List[AttendanceRecord] = []

        root = QVBoxLayout(self)
        filters = QHBoxLayout()
        self.session_combo, self.student_combo = QComboBox(), QComboBox()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search ID / name / session...")
        filters.addWidget(QLabel("Session:"))
        filters.addWidget(self.session_combo, 2)
        filters.addWidget(QLabel("Student:"))
        filters.addWidget(self.student_combo, 2)
        filters.addWidget(self.search, 2)
        root.addLayout(filters)

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        root.addWidget(self.table, 1)

        self.info = QLabel()
        root.addWidget(self.info)
        row = QHBoxLayout()
        self.export_btn = QPushButton("Export shown records to CSV")
        self.export_btn.setObjectName("PrimaryButton")
        self.add_btn = QPushButton("Add student manually")
        self.remove_btn = QPushButton("Remove selected record")
        self.remove_btn.setObjectName("DangerButton")
        self.audit_btn = QPushButton("View audit log")
        for b in (self.export_btn, self.add_btn, self.remove_btn, self.audit_btn):
            row.addWidget(b)
        root.addLayout(row)

        self.session_combo.currentIndexChanged.connect(lambda _i: self.reload_table())
        self.student_combo.currentIndexChanged.connect(lambda _i: self.reload_table())
        self.search.textChanged.connect(lambda _t: self.reload_table())
        self.export_btn.clicked.connect(self._export)
        self.add_btn.clicked.connect(self._add_manual)
        self.remove_btn.clicked.connect(self._remove)
        self.audit_btn.clicked.connect(self._audit)

        self.timer = QTimer(self)             # picks up records created by live monitoring
        self.timer.setInterval(2000)
        self.timer.timeout.connect(self.reload_table)

    # ---- data ---------------------------------------------------------------------
    def reload_filters(self) -> None:
        cur_s, cur_st = self.session_combo.currentData(), self.student_combo.currentData()
        for combo in (self.session_combo, self.student_combo):
            combo.blockSignals(True)
            combo.clear()
        try:
            self.session_combo.addItem("All sessions", None)
            for s in self.ctx.attendance.list_sessions():
                tag = "  (ACTIVE)" if s.is_active else ""
                self.session_combo.addItem(f"{s.session_date} - {s.name}{tag}", s.id)
            self.student_combo.addItem("All students", None)
            for st in self.ctx.students.list_students():
                self.student_combo.addItem(f"{st.student_id} - {st.full_name}", st.student_id)
        except AppError as exc:
            self.info.setText(str(exc))
        if cur_s is not None and self.session_combo.findData(cur_s) >= 0:
            self.session_combo.setCurrentIndex(self.session_combo.findData(cur_s))
        elif self.session_combo.count() > 1 and cur_s is None and not self.search.text():
            self.session_combo.setCurrentIndex(1)       # default: most recent session
        if cur_st is not None and self.student_combo.findData(cur_st) >= 0:
            self.student_combo.setCurrentIndex(self.student_combo.findData(cur_st))
        for combo in (self.session_combo, self.student_combo):
            combo.blockSignals(False)
        self.reload_table()

    def reload_table(self) -> None:
        try:
            self._records = self.ctx.attendance.query_records(self.session_combo.currentData(),
                                                              self.student_combo.currentData(),
                                                              self.search.text())
        except AppError as exc:
            self.info.setText(str(exc))
            return
        selected = self.table.currentRow()
        self.table.setRowCount(len(self._records))
        for r, rec in enumerate(self._records):
            values = (rec.id, rec.student_id, rec.student_name, rec.session_name, rec.session_date,
                      rec.marked_at.replace("T", " "), rec.method,
                      "" if rec.confidence is None else f"{rec.confidence:.2f}")
            for c, v in enumerate(values):
                self.table.setItem(r, c, QTableWidgetItem(str(v)))
        if 0 <= selected < len(self._records):
            self.table.selectRow(selected)
        self.info.setText(f"{len(self._records)} record(s) shown.")

    def _selected_record(self):
        row = self.table.currentRow()
        return self._records[row] if 0 <= row < len(self._records) else None

    # ---- actions ------------------------------------------------------------------
    def _export(self) -> None:
        if not self._records:
            QMessageBox.information(self, "Export", "There are no records to export for the current selection.")
            return
        default = str(EXPORT_DIR / default_export_name())
        path, _ = QFileDialog.getSaveFileName(self, "Export attendance", default, "CSV files (*.csv)")
        if not path:
            return
        try:
            export_records_csv(self._records, path)
        except AppError as exc:
            QMessageBox.warning(self, "Export failed", str(exc))
            return
        QMessageBox.information(self, "Export", f"{len(self._records)} record(s) exported to:\n{path}")

    def _add_manual(self) -> None:
        session_id = self.session_combo.currentData()
        if session_id is None:
            QMessageBox.information(self, "Manual entry", "Select a specific session first.")
            return
        try:
            students = self.ctx.students.list_students()
        except AppError as exc:
            QMessageBox.warning(self, "Error", str(exc))
            return
        if not students:
            QMessageBox.information(self, "Manual entry", "There are no registered students.")
            return
        items = [f"{s.student_id} - {s.full_name}" for s in students]
        choice, ok = QInputDialog.getItem(self, "Add attendance manually", "Student:", items, 0, False)
        if not ok:
            return
        note, ok = QInputDialog.getText(self, "Add attendance manually", "Reason / note (recorded in audit log):")
        if not ok:
            return
        sid = students[items.index(choice)].student_id
        try:
            res = self.ctx.attendance.manual_mark(session_id, sid, note)
        except AppError as exc:
            QMessageBox.warning(self, "Error", str(exc))
            return
        if not res.created:
            QMessageBox.information(self, "Manual entry", f"Not added: {res.reason.replace('_', ' ')}.")
        self.reload_table()

    def _remove(self) -> None:
        rec = self._selected_record()
        if rec is None:
            QMessageBox.information(self, "Remove record", "Select a record in the table first.")
            return
        answer = QMessageBox.question(
            self, "Remove record", f"Remove the attendance record of {rec.student_id} ({rec.student_name}) "
            f"from session '{rec.session_name}'?\nThe removal will be written to the audit log.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        reason, ok = QInputDialog.getText(self, "Remove record", "Reason (recorded in audit log):")
        if not ok:
            return
        try:
            self.ctx.attendance.remove_record(rec.id, reason)
        except AppError as exc:
            QMessageBox.warning(self, "Error", str(exc))
            return
        self.reload_table()

    def _audit(self) -> None:
        try:
            entries = self.ctx.attendance.list_audit(300)
        except AppError as exc:
            QMessageBox.warning(self, "Error", str(exc))
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Audit log (newest first)")
        dlg.resize(760, 460)
        lay = QVBoxLayout(dlg)
        text = QPlainTextEdit()
        text.setReadOnly(True)
        text.setPlainText("\n".join(
            f"{e['timestamp']}  {e['action']}  student={e['student_id'] or '-'}  session={e['session_id'] or '-'}  "
            f"{e['details']}" for e in entries) or "(empty)")
        lay.addWidget(text)
        dlg.exec()

    # ---- page lifecycle ------------------------------------------------------------
    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self.reload_filters()
        self.timer.start()

    def hideEvent(self, event):  # noqa: N802
        super().hideEvent(event)
        self.timer.stop()

    def leave(self) -> None:
        pass

    def shutdown(self) -> None:
        self.timer.stop()
