# -*- coding: utf-8 -*-
"""
Общие средства оформления Word-документов курсового проекта.

Модуль выделяет из gen_part2.py всё, что не зависит от содержания:
шрифты, мини-разметку, таблицы, рисунки, титульный лист. Генераторы
частей 3 и 4 используют эти же функции, поэтому документы получаются
оформленными одинаково.
"""

import re

from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

FONT = "Times New Roman"
MONO = "Courier New"

TOKEN = re.compile(r"(\*\*.+?\*\*|`[^`]+`|_\{[^}]*\}|\^\{[^}]*\})")


def add_rich(par, text, size=14, bold=False, italic=False, font=FONT):
    """Добавить в абзац текст с мини-разметкой.

    Поддерживается: **жирный**, `моноширинный`, _{нижний индекс},
    ^{верхний индекс}. Всё остальное выводится как обычный текст.
    Разметка жирного обрабатывается рекурсивно, поэтому внутри жирного
    фрагмента можно использовать индексы: **Нетерминал T_{1}.**
    """
    def emit(value, is_bold, is_italic, is_mono=False,
             subscript=False, superscript=False):
        """Добавить один однородный фрагмент текста."""
        run = par.add_run()
        run.font.name = MONO if is_mono else font
        run.font.size = Pt(size - 4) if is_mono else Pt(size)
        run.bold = is_bold
        run.italic = is_italic
        run.font.subscript = subscript
        run.font.superscript = superscript
        run.text = value
        # Для кириллицы Word берёт шрифт из rFonts, поэтому задаём его явно.
        rpr = run._element.get_or_add_rPr()
        rf = rpr.find(qn("w:rFonts"))
        if rf is None:
            rf = OxmlElement("w:rFonts")
            rpr.append(rf)
        rf.set(qn("w:ascii"), run.font.name)
        rf.set(qn("w:hAnsi"), run.font.name)
        rf.set(qn("w:cs"), run.font.name)

    for chunk in TOKEN.split(text):
        if not chunk:
            continue
        if chunk.startswith("**") and chunk.endswith("**"):
            add_rich(par, chunk[2:-2], size=size, bold=True,
                     italic=italic, font=font)
        elif chunk.startswith("`") and chunk.endswith("`"):
            emit(chunk[1:-1], bold, italic, is_mono=True)
        elif chunk.startswith("_{") and chunk.endswith("}"):
            emit(chunk[2:-1], bold, italic, subscript=True)
        elif chunk.startswith("^{") and chunk.endswith("}"):
            emit(chunk[2:-1], bold, italic, superscript=True)
        else:
            emit(chunk, bold, italic)


def repeat_header(row):
    """Повторять строку заголовка таблицы на каждой новой странице."""
    trPr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    trPr.append(el)


def no_split(row):
    """Запретить разрыв строки таблицы между страницами."""
    trPr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:cantSplit")
    trPr.append(el)


def shade(cell, color):
    """Залить ячейку таблицы цветом (строка вида 'DCE6F1')."""
    tcPr = cell._tc.get_or_add_tcPr()
    el = OxmlElement("w:shd")
    el.set(qn("w:val"), "clear")
    el.set(qn("w:color"), "auto")
    el.set(qn("w:fill"), color)
    tcPr.append(el)


def set_cell_margins(table, left=10, right=10, top=5, bottom=5):
    """Уменьшить внутренние поля ячеек таблицы (в twips, 1 см = 567 twips).

    Нужно для широких матриц: при стандартных полях 19 столбцов не
    помещаются в ширину страницы.
    """
    tblPr = table._tbl.tblPr
    mar = OxmlElement("w:tblCellMar")
    for tag, value in (("w:top", top), ("w:left", left),
                       ("w:bottom", bottom), ("w:right", right)):
        el = OxmlElement(tag)
        el.set(qn("w:w"), str(value))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tblPr.append(mar)


def setup(doc):
    """Задать базовый стиль документа: шрифт, интервал, поля страницы."""
    st = doc.styles["Normal"]
    st.font.name = FONT
    st.font.size = Pt(14)
    rpr = st.element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.append(rf)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rf.set(qn(attr), FONT)

    pf = st.paragraph_format
    pf.line_spacing = 1.5
    pf.space_after = Pt(0)
    pf.first_line_indent = Cm(1.25)
    pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    for section in doc.sections:
        section.left_margin = Cm(3)
        section.right_margin = Cm(1.5)
        section.top_margin = Cm(2)
        section.bottom_margin = Cm(2)


class Doc:
    """Минимальная обёртка над python-docx для нужд отчёта."""

    def __init__(self):
        """Создать пустой документ и применить базовый стиль."""
        self.doc = Document()
        setup(self.doc)

    # ------------------------------------------------------------- текст
    def p(self, text="", align="just", indent=True, bold=False, italic=False,
          size=14, space_before=0, space_after=0):
        """Добавить абзац обычного текста."""
        par = self.doc.add_paragraph()
        pf = par.paragraph_format
        pf.line_spacing = 1.5
        pf.space_before = Pt(space_before)
        pf.space_after = Pt(space_after)
        pf.first_line_indent = Cm(1.25) if indent else Cm(0)
        pf.alignment = {"just": WD_ALIGN_PARAGRAPH.JUSTIFY,
                        "left": WD_ALIGN_PARAGRAPH.LEFT,
                        "center": WD_ALIGN_PARAGRAPH.CENTER,
                        "right": WD_ALIGN_PARAGRAPH.RIGHT}[align]
        add_rich(par, text, size=size, bold=bold, italic=italic)
        return par

    def h1(self, text):
        """Заголовок раздела первого уровня."""
        par = self.p(text, align="left", indent=False, bold=True,
                     space_before=14, space_after=6)
        par.paragraph_format.keep_with_next = True
        return par

    def h2(self, text):
        """Заголовок подраздела."""
        par = self.p(text, align="left", indent=False, bold=True,
                     space_before=10, space_after=4)
        par.paragraph_format.keep_with_next = True
        return par

    def formula(self, text):
        """Строка формулы: без абзацного отступа, с отступом слева."""
        par = self.doc.add_paragraph()
        pf = par.paragraph_format
        pf.line_spacing = 1.5
        pf.left_indent = Cm(1.25)
        pf.first_line_indent = Cm(0)
        pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
        add_rich(par, text)
        return par

    def note(self, text):
        """Врезка «Замечание» курсивом."""
        return self.p(text, align="just", indent=True, italic=True)

    def code(self, lines, size=9):
        """Блок моноширинного текста (по строке на абзац)."""
        for line in lines:
            par = self.doc.add_paragraph()
            pf = par.paragraph_format
            pf.line_spacing = 1.0
            pf.space_before = Pt(0)
            pf.space_after = Pt(0)
            pf.left_indent = Cm(0.5)
            pf.first_line_indent = Cm(0)
            run = par.add_run(line if line else " ")
            run.font.name = MONO
            run.font.size = Pt(size)
        self.p("", indent=False, space_after=6)

    def table(self, headers, rows, widths=None, font_size=12,
              align="center", header_fill="DCE6F1", tight=False,
              header_size=None, fills=None):
        """Добавить таблицу с заголовком и повтором заголовка на страницах.

        Параметры:
            headers    - тексты заголовков столбцов;
            rows       - строки данных (списки строк);
            widths     - ширины столбцов в сантиметрах;
            font_size  - размер шрифта данных;
            align      - выравнивание данных по горизонтали;
            header_fill- цвет заливки заголовка;
            tight      - уменьшить внутренние поля ячеек;
            header_size- размер шрифта заголовка (по умолчанию font_size);
            fills      - {(номер_строки_данных, номер_столбца): цвет} для
                         выделения отдельных клеток (нумерация с нуля).
        """
        t = self.doc.add_table(rows=1, cols=len(headers))
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        # Фиксированная раскладка: иначе Word пересчитывает ширины по
        # содержимому и узкие колонки широких матриц «съезжают».
        t.autofit = False
        if tight:
            set_cell_margins(t, left=5, right=5, top=2, bottom=2)
        hdr_size = header_size if header_size is not None else font_size
        hdr = t.rows[0].cells
        repeat_header(t.rows[0])
        for i, h in enumerate(headers):
            hdr[i].text = ""
            par = hdr[i].paragraphs[0]
            par.paragraph_format.first_line_indent = Cm(0)
            par.paragraph_format.line_spacing = 1.0
            par.alignment = WD_ALIGN_PARAGRAPH.CENTER
            add_rich(par, h, size=hdr_size, bold=True)
            shade(hdr[i], header_fill)
        for row in rows:
            new_row = t.add_row()
            no_split(new_row)
            cells = new_row.cells
            for i, val in enumerate(row):
                cells[i].text = ""
                par = cells[i].paragraphs[0]
                par.paragraph_format.first_line_indent = Cm(0)
                par.paragraph_format.line_spacing = 1.0
                par.alignment = {"center": WD_ALIGN_PARAGRAPH.CENTER,
                                 "left": WD_ALIGN_PARAGRAPH.LEFT}[align]
                add_rich(par, str(val), size=font_size)
        if widths:
            # Сначала задаём ширину столбцов самой сетки таблицы, затем
            # повторяем её для каждой ячейки: иначе Word берёт ширины из
            # w:tblGrid и «сжимает» колонки независимо от значений.
            for i, w in enumerate(widths):
                t.columns[i].width = Cm(w)
            for r in t.rows:
                for i, w in enumerate(widths):
                    r.cells[i].width = Cm(w)
        if fills:
            for (ri, ci), color in fills.items():
                shade(t.rows[ri + 1].cells[ci], color)
        # Короткие таблицы не разрываем; длинные — можно, но заголовок
        # повторяется на новой странице.
        keep_all = len(rows) <= 22
        for idx, r in enumerate(t.rows):
            if not keep_all and idx > 1:
                continue
            for c in r.cells:
                for par in c.paragraphs:
                    par.paragraph_format.keep_with_next = True
        gap = self.doc.add_paragraph()
        gp = gap.paragraph_format
        gp.line_spacing = 1.0
        gp.space_before = Pt(0)
        gp.space_after = Pt(0)
        gp.first_line_indent = Cm(0)
        gap.add_run().font.size = Pt(6)
        return t

    def caption(self, text):
        """Подпись таблицы или рисунка."""
        return self.p(text, align="center", indent=False, size=12,
                      space_before=2, space_after=8)

    def figure(self, path, width_cm=15.6, caption=None):
        """Вставить рисунок по центру страницы с необязательной подписью."""
        par = self.doc.add_paragraph()
        pf = par.paragraph_format
        pf.first_line_indent = Cm(0)
        pf.line_spacing = 1.0
        pf.space_before = Pt(6)
        pf.space_after = Pt(2)
        pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pf.keep_with_next = True
        par.add_run().add_picture(path, width=Cm(width_cm))
        if caption:
            self.caption(caption)

    def page_break(self):
        """Разрыв страницы в конце последнего абзаца."""
        self.doc.paragraphs[-1].add_run().add_break(WD_BREAK.PAGE)

    def save(self, path):
        """Сохранить документ в файл .docx."""
        self.doc.save(path)


def title_page(d, part_title):
    """Нарисовать титульный лист курсового проекта.

    Параметр part_title - строка вида «Часть 3. LL(1)-анализ».
    """
    d.p("", indent=False)
    d.p("Московский авиационный институт", align="center", indent=False, bold=True)
    d.p("(национальный исследовательский университет)", align="center", indent=False)
    d.p("", indent=False)
    d.p("Институт «Компьютерные науки и прикладная математика»",
        align="center", indent=False)
    for _ in range(4):
        d.p("", indent=False)
    d.p("Курсовой проект", align="center", indent=False, bold=True)
    d.p("«Теория автоматов и формальные языки»", align="center", indent=False)
    d.p("VII семестр", align="center", indent=False)
    d.p("", indent=False)
    d.p(part_title, align="center", indent=False, bold=True)
    for _ in range(4):
        d.p("", indent=False)
    d.p("Студент: Колесник Д.С.", align="left", indent=False)
    d.p("Группа: М8О-413Б-23", align="left", indent=False)
    d.p("Руководитель: к.т.н., доцент ОЦ 8 Киндинова В.В.",
        align="left", indent=False)
    d.p("", indent=False)
    d.p("Оценка:", align="left", indent=False)
    d.p("Дата:", align="left", indent=False)
    for _ in range(3):
        d.p("", indent=False)
    d.p("Москва — 2026", align="center", indent=False)
    d.page_break()
