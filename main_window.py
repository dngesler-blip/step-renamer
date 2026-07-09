"""
STEP Renamer - GUI интерфейс.
"""

import sys
import logging
import json
import threading
from pathlib import Path
from typing import Optional

from PyQt6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QFileDialog,
    QGroupBox,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QLineEdit,
    QMessageBox,
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont

from step_renamer import extract_products, apply_prefix_suffix, save_renamed_step

logger = logging.getLogger(__name__)


class TranslateWorker(QThread):
    progress = pyqtSignal(int, str)
    finished = pyqtSignal(int, int)  # translated, total
    error = pyqtSignal(str)

    def __init__(self, components, provider, threads):
        super().__init__()
        self.components = components
        self.provider = provider
        self.threads = threads

    def run(self):
        try:
            import concurrent.futures
            from deep_translator import GoogleTranslator, MyMemoryTranslator

            total = len(self.components)
            texts = [c.original_name for c in self.components]

            self.progress.emit(0, f"Начало... (~1.5 мин)")

            def translate_one(text):
                try:
                    if self.provider == "Google":
                        t = GoogleTranslator(source="zh-CN", target="en")
                    else:
                        t = MyMemoryTranslator(source="zh-CN", target="en-GB")
                    return t.translate(text)
                except:
                    return text

            translated_count = 0
            with concurrent.futures.ThreadPoolExecutor(
                max_workers=self.threads
            ) as executor:
                results = list(executor.map(translate_one, texts))

                for i, comp in enumerate(self.components):
                    if i < len(results) and results[i]:
                        comp.new_name = results[i]
                        translated_count += 1
                    else:
                        comp.new_name = comp.original_name

                    if i % 100 == 0:
                        self.progress.emit(
                            int((i + 1) / total * 100),
                            f"Переведено: {translated_count}/{total}",
                        )

            self.finished.emit(translated_count, total)

        except Exception as e:
            logger.exception("Translation error")
            self.error.emit(str(e))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.components = []
        self.current_file = None
        self.init_ui()

    def init_ui(self):
        self.setWindowTitle("STEP Renamer")
        self.setMinimumSize(900, 600)
        self.resize(1000, 700)

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setSpacing(10)
        main_layout.setContentsMargins(15, 15, 15, 15)

        title = QLabel("Переименование компонентов STEP")
        title.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_layout.addWidget(title)

        file_group = QGroupBox("Выбор файла")
        file_layout = QHBoxLayout()

        self.file_edit = QLineEdit()
        self.file_edit.setPlaceholderText("Путь к STEP файлу...")
        self.file_edit.setReadOnly(True)
        file_layout.addWidget(self.file_edit)

        browse_btn = QPushButton("Обзор")
        browse_btn.setFixedWidth(80)
        browse_btn.clicked.connect(self.browse_file)
        file_layout.addWidget(browse_btn)

        load_btn = QPushButton("Загрузить")
        load_btn.setFixedWidth(80)
        load_btn.clicked.connect(self.load_components)
        file_layout.addWidget(load_btn)

        file_group.setLayout(file_layout)
        main_layout.addWidget(file_group)

        prefix_suffix_group = QGroupBox("Префикс / Суффикс")
        prefix_suffix_layout = QHBoxLayout()

        prefix_suffix_layout.addWidget(QLabel("Префикс:"))
        self.prefix_edit = QLineEdit()
        self.prefix_edit.setPlaceholderText("префикс_")
        self.prefix_edit.textChanged.connect(self.on_prefix_suffix_changed)
        prefix_suffix_layout.addWidget(self.prefix_edit)

        prefix_suffix_layout.addWidget(QLabel("Суффикс:"))
        self.suffix_edit = QLineEdit()
        self.suffix_edit.setPlaceholderText("_суффикс")
        self.suffix_edit.textChanged.connect(self.on_prefix_suffix_changed)
        prefix_suffix_layout.addWidget(self.suffix_edit)

        reset_btn = QPushButton("Сброс")
        reset_btn.setFixedWidth(60)
        reset_btn.clicked.connect(self.reset_names)
        prefix_suffix_layout.addWidget(reset_btn)

        prefix_suffix_layout.addStretch()
        prefix_suffix_group.setLayout(prefix_suffix_layout)
        main_layout.addWidget(prefix_suffix_group)

        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["ID", "Оригинальное имя", "Новое имя"])
        self.table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Fixed
        )
        self.table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        self.table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeMode.Stretch
        )
        self.table.setColumnWidth(0, 80)
        self.table.itemChanged.connect(self.on_table_item_changed)
        main_layout.addWidget(self.table)

        # Кнопка перевода
        translate_layout = QHBoxLayout()

        translate_btn = QPushButton("Перевести")
        translate_btn.clicked.connect(self.translate_batch)
        translate_btn.setStyleSheet("""
            QPushButton {
                background-color: #4CAF50;
                color: white;
                font-weight: bold;
                padding: 5px;
            }
            QPushButton:hover { background-color: #45a049; }
        """)
        translate_layout.addWidget(translate_btn)

        translate_layout.addWidget(QLabel("Провайдер:"))
        from PyQt6.QtWidgets import QComboBox

        self.provider_combo = QComboBox()
        self.provider_combo.addItems(["Google", "MyMemory"])
        self.provider_combo.setFixedWidth(100)
        translate_layout.addWidget(self.provider_combo)

        translate_layout.addWidget(QLabel("Потоков:"))
        self.threads_edit = QLineEdit("30")
        self.threads_edit.setFixedWidth(50)
        self.threads_edit.setToolTip("Максимум 50")
        translate_layout.addWidget(self.threads_edit)

        translate_layout.addStretch()
        main_layout.addLayout(translate_layout)

        # Кнопки экспорта/импорта
        io_layout = QHBoxLayout()

        export_btn = QPushButton("Экспорт списка имён")
        export_btn.clicked.connect(self.export_names)
        io_layout.addWidget(export_btn)

        import_btn = QPushButton("Импорт переводов")
        import_btn.clicked.connect(self.import_translations)
        io_layout.addWidget(import_btn)

        io_layout.addStretch()
        main_layout.addLayout(io_layout)

        save_btn = QPushButton("Сохранить STEP файл")
        save_btn.setMinimumHeight(45)
        save_btn.setStyleSheet("""
            QPushButton {
                background-color: #2196F3;
                color: white;
                font-size: 14px;
                font-weight: bold;
                border-radius: 5px;
            }
            QPushButton:hover { background-color: #1976D2; }
            QPushButton:disabled { background-color: #cccccc; }
        """)
        save_btn.clicked.connect(self.save_file)
        save_btn.setEnabled(False)
        self.save_btn = save_btn
        main_layout.addWidget(save_btn)

        self.status_label = QLabel("Выберите файл")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_layout.addWidget(self.status_label)

    def browse_file(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Выберите STEP файл", "", "STEP Files (*.step *.stp);;All Files (*)"
        )
        if file_path:
            self.file_edit.setText(file_path)
            self.current_file = file_path
            self.load_components()

    def load_components(self):
        if not self.current_file:
            QMessageBox.warning(self, "Ошибка", "Выберите файл")
            return

        try:
            self.components = extract_products(self.current_file)
            self.populate_table()
            self.save_btn.setEnabled(True)
            self.status_label.setText(f"Загружено: {len(self.components)} компонентов")
        except Exception as e:
            logger.exception("Ошибка загрузки")
            QMessageBox.critical(self, "Ошибка", str(e))

    def populate_table(self):
        self.table.setRowCount(len(self.components))

        for row, comp in enumerate(self.components):
            id_item = QTableWidgetItem(comp.id)
            id_item.setFlags(id_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row, 0, id_item)

            orig_item = QTableWidgetItem(comp.original_name)
            orig_item.setFlags(orig_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row, 1, orig_item)

            new_item = QTableWidgetItem(comp.new_name)
            self.table.setItem(row, 2, new_item)

    def on_prefix_suffix_changed(self):
        prefix = self.prefix_edit.text()
        suffix = self.suffix_edit.text()

        for comp in self.components:
            comp.new_name = f"{prefix}{comp.original_name}{suffix}"

        for row in range(self.table.rowCount()):
            comp = self.components[row]
            self.table.item(row, 2).setText(comp.new_name)

    def reset_names(self):
        self.prefix_edit.clear()
        self.suffix_edit.clear()

        for comp in self.components:
            comp.new_name = comp.original_name

        for row in range(self.table.rowCount()):
            comp = self.components[row]
            self.table.item(row, 2).setText(comp.new_name)

    def on_table_item_changed(self, item):
        if item.column() == 2:
            row = item.row()
            self.components[row].new_name = item.text()

    def save_file(self):
        if not self.current_file:
            return

        default_name = str(
            Path(self.current_file).with_name(
                Path(self.current_file).stem
                + "_renamed"
                + Path(self.current_file).suffix
            )
        )

        save_path, _ = QFileDialog.getSaveFileName(
            self,
            "Сохранить STEP файл",
            default_name,
            "STEP Files (*.step *.stp);;All Files (*)",
        )

        if not save_path:
            return

        if save_renamed_step(self.current_file, save_path, self.components):
            self.status_label.setText(f"Сохранено: {save_path}")
            QMessageBox.information(self, "Готово", f"Файл сохранён:\n{save_path}")
        else:
            QMessageBox.critical(self, "Ошибка", "Не удалось сохранить файл")

    def export_names(self):
        if not self.components:
            QMessageBox.warning(self, "Ошибка", "Сначала загрузите файл")
            return

        default_name = str(
            Path(self.current_file).parent / f"{Path(self.current_file).stem}_names.txt"
        )

        save_path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить список имён", default_name, "Text Files (*.txt)"
        )

        if not save_path:
            return

        try:
            # Экспорт: каждая строка = оригинальное имя
            with open(save_path, "w", encoding="utf-8") as f:
                for comp in self.components:
                    f.write(comp.original_name + "\n")

            self.status_label.setText(f"Экспорт: {save_path}")
            QMessageBox.information(
                self,
                "Готово",
                f"Сохранено:\n{save_path}\n\nПереведите имена (каждая строка = одно имя) и сохраните в новый файл.",
            )
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", str(e))

    def import_translations(self):
        if not self.components:
            QMessageBox.warning(self, "Ошибка", "Сначала загрузите файл")
            return

        open_path, _ = QFileDialog.getOpenFileName(
            self, "Выберите файл переводов", "", "Text Files (*.txt)"
        )

        if not open_path:
            return

        try:
            # Импорт: каждая строка = переведённое имя (в том же порядке)
            with open(open_path, "r", encoding="utf-8") as f:
                lines = [line.strip() for line in f if line.strip()]

            matched = 0
            for i, comp in enumerate(self.components):
                if i < len(lines):
                    comp.new_name = lines[i]
                    matched += 1

            self.populate_table()
            self.status_label.setText(f"Применено переводов: {matched}")
            QMessageBox.information(self, "Готово", f"Применено переводов: {matched}")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", str(e))

    def translate_batch(self):
        if not self.components:
            QMessageBox.warning(self, "Ошибка", "Сначала загрузите файл")
            return

        provider = self.provider_combo.currentText()

        try:
            threads = int(self.threads_edit.text())
            threads = min(max(threads, 1), 50)  # Ограничение 1-50
        except ValueError:
            threads = 30

        reply = QMessageBox.question(
            self,
            "Перевод",
            f"Перевести {len(self.components)} имён через {provider}?\n\nПотоков: {threads}\nПримерное время: ~{130 // threads + 1} мин",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )

        if reply != QMessageBox.StandardButton.Yes:
            return

        try:
            self.translate_worker = TranslateWorker(self.components, provider, threads)
            self.translate_worker.progress.connect(self.on_translate_progress)
            self.translate_worker.finished.connect(self.on_translate_finished)
            self.translate_worker.error.connect(self.on_translate_error)

            self.status_label.setText("Перевод начат...")
            self.save_btn.setEnabled(False)
            self.translate_worker.start()

        except ImportError:
            QMessageBox.critical(
                self,
                "Ошибка",
                "Библиотека deep-translator не установлена.\n\npip install deep-translator",
            )

    def on_translate_progress(self, percent, message):
        self.status_label.setText(message)

    def on_translate_finished(self, translated, total):
        self.populate_table()
        self.save_btn.setEnabled(True)
        self.status_label.setText(f"Переведено: {translated}/{total}")
        QMessageBox.information(self, "Готово", f"Переведено: {translated}/{total}")

    def on_translate_error(self, error_msg):
        self.save_btn.setEnabled(True)
        self.status_label.setText(f"Ошибка: {error_msg}")
        QMessageBox.critical(self, "Ошибка перевода", error_msg)
