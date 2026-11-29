from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QAbstractItemView, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from app.errors import AppError


class StudentManagementPage(QWidget):
    enroll_requested = Signal(str)     # student_id
    students_changed = Signal()

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self._editing_id: Optional[str] = None

        root = QHBoxLayout(self)

        # ---- form -----------------------------------------------------------
        self.form_box = QGroupBox("Add student")
        form = QFormLayout(self.form_box)
        self.id_edit, self.name_edit = QLineEdit(), QLineEdit()
        self.class_edit, self.email_edit = QLineEdit(), QLineEdit()
        self.id_edit.setPlaceholderText("e.g. ST001 (required, unique)")
        self.name_edit.setPlaceholderText("required")
        self.class_edit.setPlaceholderText("optional")
        self.email_edit.setPlaceholderText("optional")
        form.addRow("Student ID / roll no. *", self.id_edit)
        form.addRow("Full name *", self.name_edit)
        form.addRow("Class / section / dept.", self.class_edit)
        form.addRow("Email", self.email_edit)
        self.save_btn = QPushButton("Add student")
        self.save_btn.setObjectName("PrimaryButton")
        self.clear_btn = QPushButton("Clear / new student")
        form.addRow(self.save_btn)
        form.addRow(self.clear_btn)
        self.msg = QLabel()
        self.msg.setWordWrap(True)
        form.addRow(self.msg)

        left = QVBoxLayout()
        left.addWidget(self.form_box)
        left.addStretch(1)
        root.addLayout(left, 1)

        # ---- table ----------------------------------------------------------
        right = QVBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search by ID, name or class...")
        right.addWidget(self.search)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Student ID", "Name", "Class", "Enrollment", "Face samples"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        right.addWidget(self.table, 1)
        buttons = QHBoxLayout()
        self.view_btn = QPushButton("View details")
        self.enroll_btn = QPushButton("Enroll / add face samples")
        self.delete_btn = QPushButton("Delete student")
        self.delete_btn.setObjectName("DangerButton")
        for b in (self.view_btn, self.enroll_btn, self.delete_btn):
            buttons.addWidget(b)
        right.addLayout(buttons)
        root.addLayout(right, 2)

        self.save_btn.clicked.connect(self._save)
        self.clear_btn.clicked.connect(self._clear_form)
        self.search.textChanged.connect(lambda _text: self.refresh())
        self.table.itemSelectionChanged.connect(self._on_selection)
        self.view_btn.clicked.connect(self._view)
        self.enroll_btn.clicked.connect(self._enroll)
        self.delete_btn.clicked.connect(self._delete)
        self._update_buttons()

    # ---- helpers ------------------------------------------------------------
    def _selected_id(self) -> Optional[str]:
        rows = self.table.selectionModel().selectedRows()
        return self.table.item(rows[0].row(), 0).text() if rows else None

    def _say(self, text: str, error: bool = False) -> None:
        self.msg.setStyleSheet("color: #c0392b;" if error else "color: #1e8449;")
        self.msg.setText(text)

    def _update_buttons(self) -> None:
        has = self._selected_id() is not None
        for b in (self.view_btn, self.enroll_btn, self.delete_btn):
            b.setEnabled(has)

    def refresh(self) -> None:
        keep = self._selected_id()
        try:
            students = self.ctx.students.list_students(self.search.text())
        except AppError as exc:
            self._say(str(exc), True)
            return
        self.table.setRowCount(len(students))
        for r, s in enumerate(students):
            for c, text in enumerate((s.student_id, s.full_name, s.class_name, s.enrollment_status,
                                      str(s.sample_count))):
                self.table.setItem(r, c, QTableWidgetItem(text))
            if keep and s.student_id.lower() == keep.lower():
                self.table.selectRow(r)
        self._update_buttons()

    # ---- actions -------------------------------------------------------------
    def _on_selection(self) -> None:
        self._update_buttons()
        sid = self._selected_id()
        if sid is None:
            return
        try:
            s = self.ctx.students.get_student(sid)
        except AppError:
            return
        self._editing_id = s.student_id
        self.form_box.setTitle(f"Edit student {s.student_id}")
        self.id_edit.setText(s.student_id)
        self.id_edit.setEnabled(False)            # the ID links faces and attendance, so it is fixed
        self.name_edit.setText(s.full_name)
        self.class_edit.setText(s.class_name)
        self.email_edit.setText(s.email)
        self.save_btn.setText("Save changes")
        self.msg.clear()

    def _clear_form(self) -> None:
        self._editing_id = None
        self.table.clearSelection()
        self.form_box.setTitle("Add student")
        self.id_edit.setEnabled(True)
        for e in (self.id_edit, self.name_edit, self.class_edit, self.email_edit):
            e.clear()
        self.save_btn.setText("Add student")
        self.msg.clear()
        self._update_buttons()

    def _save(self) -> None:
        try:
            if self._editing_id is None:
                s = self.ctx.students.add_student(self.id_edit.text(), self.name_edit.text(),
                                                  self.class_edit.text(), self.email_edit.text())
                self._clear_form()
                self._say(f"Student {s.student_id} added. Select the row and press 'Enroll / add face samples'.")
            else:
                s = self.ctx.students.update_student(self._editing_id, self.name_edit.text(),
                                                     self.class_edit.text(), self.email_edit.text())
                self._say(f"Student {s.student_id} updated.")
        except AppError as exc:
            self._say(str(exc), True)
            return
        self.refresh()
        self.students_changed.emit()

    def _view(self) -> None:
        sid = self._selected_id()
        if sid is None:
            return
        try:
            s = self.ctx.students.get_student(sid)
            history = self.ctx.attendance.get_student_history(sid)
        except AppError as exc:
            QMessageBox.warning(self, "Error", str(exc))
            return
        QMessageBox.information(
            self, "Student details",
            f"Student ID: {s.student_id}\nName: {s.full_name}\nClass: {s.class_name or '-'}\n"
            f"Email: {s.email or '-'}\nEnrollment: {s.enrollment_status} ({s.sample_count} face sample(s))\n"
            f"Sessions attended: {len(history)}\nCreated: {s.created_at}\nLast updated: {s.updated_at}")

    def _enroll(self) -> None:
        sid = self._selected_id()
        if sid:
            self.enroll_requested.emit(sid)

    def _delete(self) -> None:
        sid = self._selected_id()
        if sid is None:
            return
        answer = QMessageBox.question(
            self, "Delete student",
            f"Delete student {sid} and all of their stored face data?\n\n"
            f"Past attendance records are kept for history. This cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            n = self.ctx.students.delete_student(sid)
        except AppError as exc:
            QMessageBox.warning(self, "Error", str(exc))
            return
        self._clear_form()
        self._say(f"Student {sid} deleted ({n} face sample(s) removed).")
        self.refresh()
        self.students_changed.emit()

    # ---- page lifecycle ------------------------------------------------------
    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self.refresh()

    def leave(self) -> None:
        pass

    def shutdown(self) -> None:
        pass
