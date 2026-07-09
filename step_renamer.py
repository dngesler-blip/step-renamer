"""
Модуль для извлечения и переименования компонентов в STEP-файлах.
"""

import re
import logging
from pathlib import Path
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class Component:
    """Компонент из STEP файла."""

    id: str
    original_name: str
    new_name: str
    line_number: int


PRODUCT_PATTERN = re.compile(r"#(\d+)\s*=\s*PRODUCT\s*\(\s*'([^']+)'")


def detect_encoding(file_path: str) -> str:
    """Определение кодировки файла."""
    with open(file_path, "rb") as f:
        data = f.read(10000)

    # Проверяем на UTF-8
    try:
        data.decode("utf-8")
        return "utf-8"
    except:
        pass

    # Проверяем на GBK/GB2312
    try:
        data.decode("gbk")
        return "gbk"
    except:
        pass

    # Пробуем cp1251 для русских
    try:
        data.decode("cp1251")
        return "cp1251"
    except:
        pass

    return "utf-8"  # по умолчанию


def extract_products(file_path: str, encoding: Optional[str] = None) -> list[Component]:
    """
    Извлечение всех PRODUCT (компонентов) из STEP файла.
    """
    if encoding is None:
        encoding = detect_encoding(file_path)

    logger.info(f"Используется кодировка: {encoding}")

    components = []

    with open(file_path, "r", encoding=encoding, errors="replace") as f:
        for line_num, line in enumerate(f, 1):
            match = PRODUCT_PATTERN.search(line)
            if match:
                entity_id = f"#{match.group(1)}"
                name = match.group(2)

                components.append(
                    Component(
                        id=entity_id,
                        original_name=name,
                        new_name=name,
                        line_number=line_num,
                    )
                )

    logger.info(f"Найдено компонентов: {len(components)}")
    return components


def apply_prefix_suffix(
    components: list[Component], prefix: str = "", suffix: str = ""
) -> None:
    """
    Применение префикса/суффикса ко всем компонентам.
    """
    for comp in components:
        comp.new_name = f"{prefix}{comp.original_name}{suffix}"


def save_renamed_step(
    input_path: str,
    output_path: str,
    components: list[Component],
    encoding: Optional[str] = None,
) -> bool:
    """
    Сохранение STEP файла с переименованными компонентами.
    """
    try:
        if encoding is None:
            encoding = detect_encoding(input_path)

        name_map = {}
        for comp in components:
            if comp.original_name != comp.new_name:
                name_map[comp.original_name] = comp.new_name

        if not name_map:
            logger.info("Нет изменений")
            return True

        Path(output_path).parent.mkdir(parents=True, exist_ok=True)

        with open(input_path, "r", encoding=encoding, errors="replace") as fin:
            with open(output_path, "w", encoding=encoding) as fout:
                for line in fin:
                    # Используем тот же паттерн, что и при извлечении
                    match = PRODUCT_PATTERN.search(line)
                    if match:
                        old_name = match.group(2)
                        if old_name in name_map:
                            new_name = name_map[old_name]
                            # Заменяем первое вхождение в одинарных кавычках
                            line = line.replace(
                                f"'{old_name}'", f"'{new_name}'", 1
                            )
                    fout.write(line)

        logger.info(f"Сохранён файл: {output_path}")
        return True

    except Exception as e:
        logger.exception(f"Ошибка сохранения: {e}")
        return False
