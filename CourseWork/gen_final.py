# -*- coding: utf-8 -*-
"""
Генератор итогового сводного документа курсового проекта (вариант 13, seed 5).

Документ объединяет все четыре части и оформляется по ГОСТ:
титульный лист, сквозная нумерация страниц (без номера на титуле),
содержание с номерами страниц, поля 30/15/20/20 мм, A4, Times New Roman 14 pt,
полуторный интервал, таблицы и рисунки с подписями, нумерованные разделы.

Содержимое сокращено: оставлены только постановка задачи, ключевые
преобразования, обязательные таблицы/матрицы, по одной трассировке на часть
и итоги автотестов. Числовые данные таблиц берутся из модулей part3.py и
part4.py, поэтому совпадают с программами.

Режимы запуска:
    py gen_final.py draft          — собрать docx с заготовкой номеров страниц;
    py gen_final.py final <pdf>    — извлечь номера страниц из PDF первого
                                     прохода и собрать окончательный docx.
"""

import json
import os
import re
import sys
import tempfile

from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import (WD_ALIGN_PARAGRAPH, WD_BREAK,
                            WD_TAB_ALIGNMENT, WD_TAB_LEADER)
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

from docbase import Doc, add_rich, FONT
import part3
import part4

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DOCX = os.path.join(HERE, "Колесник-413Б-Курсовой_проект.docx")
TEMP_DIR = r"C:\Users\user\AppData\Local\Temp\opencode"
if not os.path.isdir(TEMP_DIR):
    TEMP_DIR = tempfile.gettempdir()
HEADINGS_JSON = os.path.join(TEMP_DIR, "final_headings.json")
PAGES_JSON = os.path.join(TEMP_DIR, "final_pages.json")

TEXT_WIDTH_CM = 16.5


def disp(text):
    """Заменить служебные обозначения на типографские для вывода в Word."""
    text = str(text)
    text = text.replace("'", "′")
    text = text.replace("m_x", "m_{x}").replace("m_y", "m_{y}")
    return text


def plain(text):
    """Убрать разметку индексов m_x/m_y для заголовков и служебных строк."""
    return disp(text).replace("_{", "").replace("}", "")


# ---------------------------------------------------------------------------
#  Оформление по ГОСТ
# ---------------------------------------------------------------------------
def _set_run_font(run, size=14, bold=False, italic=False):
    """Задать шрифт, размер и начертание одного фрагмента текста."""
    run.font.name = FONT
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    rpr = run._element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.append(rf)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rf.set(qn(attr), FONT)


def _add_field(par, instruction, placeholder="1", size=12):
    """Вставить в абзац поле Word (например, PAGE) с текстом-заготовкой."""
    def mk_run():
        """Создать пустой run с нужным шрифтом поля."""
        r = par.add_run()
        _set_run_font(r, size=size)
        return r

    r1 = mk_run()
    el = OxmlElement("w:fldChar")
    el.set(qn("w:fldCharType"), "begin")
    r1._r.append(el)

    r2 = mk_run()
    el = OxmlElement("w:instrText")
    el.set(qn("xml:space"), "preserve")
    el.text = " {} ".format(instruction)
    r2._r.append(el)

    r3 = mk_run()
    el = OxmlElement("w:fldChar")
    el.set(qn("w:fldCharType"), "separate")
    r3._r.append(el)

    r4 = mk_run()
    el = OxmlElement("w:t")
    el.text = placeholder
    r4._r.append(el)

    r5 = mk_run()
    el = OxmlElement("w:fldChar")
    el.set(qn("w:fldCharType"), "end")
    r5._r.append(el)


class GostDoc(Doc):
    """Документ по ГОСТ: A4, поля, колонтитул с номером страницы, оглавление."""

    def __init__(self):
        """Создать документ, настроить A4, поля и нумерацию страниц."""
        super().__init__()
        self.tab_no = 0
        self.headings = []
        self.toc_placeholder = None

        for section in self.doc.sections:
            section.page_width = Cm(21)
            section.page_height = Cm(29.7)
            section.left_margin = Cm(3)
            section.right_margin = Cm(1.5)
            section.top_margin = Cm(2)
            section.bottom_margin = Cm(2)
            section.header_distance = Cm(1.0)
            section.footer_distance = Cm(1.0)
            section.different_first_page_header_footer = True

            first_footer = section.first_page_footer
            first_footer.paragraphs[0].text = ""

            footer = section.footer
            fpar = footer.paragraphs[0]
            fpar.alignment = WD_ALIGN_PARAGRAPH.CENTER
            fpar.paragraph_format.first_line_indent = Cm(0)
            fpar.paragraph_format.left_indent = Cm(0)
            fpar.paragraph_format.line_spacing = 1.0
            fpar.paragraph_format.space_before = Pt(0)
            fpar.paragraph_format.space_after = Pt(0)
            _add_field(fpar, "PAGE", "2", size=12)

    # -- заголовки и оглавление ---------------------------------------------
    def _heading(self, text, level, page_break, center, toc=True):
        """Добавить заголовок с нужным выравниванием и учётом в оглавлении."""
        par = self.doc.add_paragraph()
        pf = par.paragraph_format
        pf.page_break_before = page_break
        pf.keep_with_next = True
        pf.first_line_indent = Cm(0) if center else Cm(1.25)
        pf.left_indent = Cm(0)
        pf.line_spacing = 1.5
        pf.space_before = Pt(0 if page_break else 12)
        pf.space_after = Pt(12 if level == 0 else 6)
        pf.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.LEFT
        add_rich(par, text, size=14, bold=True)
        if toc:
            self.headings.append((level, text))
        return par

    def structural(self, text):
        """Заголовок структурного элемента (СОДЕРЖАНИЕ, ВВЕДЕНИЕ и т.п.)."""
        return self._heading(text, 0, True, True)

    def section(self, text):
        """Заголовок нумерованного раздела первого уровня."""
        return self._heading(text, 0, True, False)

    def subsection(self, text):
        """Заголовок подраздела (например, «2.1 ...»)."""
        return self._heading(text, 1, False, False)

    def toc_page(self):
        """Создать страницу «СОДЕРЖАНИЕ» с местом под будущие строки."""
        self._heading("СОДЕРЖАНИЕ", 0, True, True, toc=False)
        ph = self.doc.add_paragraph()
        ph.paragraph_format.first_line_indent = Cm(0)
        ph.paragraph_format.line_spacing = 1.0
        self.toc_placeholder = ph

    def finish_toc(self, pages):
        """Заполнить оглавление строками с отточием и номерами страниц."""
        for level, text in self.headings:
            par = self.doc.add_paragraph()
            pf = par.paragraph_format
            pf.first_line_indent = Cm(0)
            pf.left_indent = Cm(0.6) if level == 1 else Cm(0)
            pf.line_spacing = 1.5
            pf.space_before = Pt(0)
            pf.space_after = Pt(0)
            pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
            pf.tab_stops.add_tab_stop(Cm(TEXT_WIDTH_CM),
                                      WD_TAB_ALIGNMENT.RIGHT,
                                      WD_TAB_LEADER.DOTS)
            add_rich(par, text, size=14, bold=(level == 0))
            page = str(pages.get(text, "00"))
            run = par.add_run("\t" + page)
            _set_run_font(run, size=14, bold=(level == 0))
            self.toc_placeholder._p.addprevious(par._p)
        parent = self.toc_placeholder._p.getparent()
        parent.remove(self.toc_placeholder._p)
        self.toc_placeholder = None

    # -- таблицы -------------------------------------------------------------
    def tab(self, title, headers, rows, widths=None, font_size=10,
            header_size=None, tight=True, align="center"):
        """Добавить таблицу с подписью «Таблица N – ...» над ней."""
        self.tab_no += 1
        cap = self.doc.add_paragraph()
        pf = cap.paragraph_format
        pf.first_line_indent = Cm(0)
        pf.left_indent = Cm(0)
        pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
        pf.line_spacing = 1.15
        pf.space_before = Pt(6)
        pf.space_after = Pt(2)
        pf.keep_with_next = True
        add_rich(cap, "Таблица {} – {}".format(self.tab_no, title), size=14)
        if widths and sum(widths) > TEXT_WIDTH_CM + 0.05:
            raise ValueError("Таблица {} шире полосы: {:.2f} см".format(
                self.tab_no, sum(widths)))
        super().table(headers, rows, widths=widths, font_size=font_size,
                      align=align, header_fill="FFFFFF", tight=tight,
                      header_size=header_size)
        return self.tab_no


def _tp_par(d, before=0, after=0, left=0.0, right=0.0, align="center"):
    """Создать абзац титульного листа с одиночным интервалом."""
    par = d.doc.add_paragraph()
    pf = par.paragraph_format
    pf.first_line_indent = Cm(0)
    pf.left_indent = Cm(left)
    pf.right_indent = Cm(right)
    pf.line_spacing = 1.0
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.alignment = {"center": WD_ALIGN_PARAGRAPH.CENTER,
                    "left": WD_ALIGN_PARAGRAPH.LEFT,
                    "right": WD_ALIGN_PARAGRAPH.RIGHT}[align]
    return par


def _tp_line(d, text="", size=14, bold=False, italic=False,
             before=0, after=0, left=0.0, right=0.0, align="center"):
    """Добавить центрированную (или сдвинутую) строку титульного листа."""
    par = _tp_par(d, before, after, left, right, align)
    if text:
        add_rich(par, text, size=size, bold=bold, italic=italic)
    else:
        _set_run_font(par.add_run(" "), size=size)
    return par


def _tp_label(d, label, value, size=13.5, before=0, after=1,
              left=5.9, right=-0.3):
    """Добавить строку титульного листа вида «Жирный/курсив: значение»."""
    par = _tp_par(d, before, after, left, right, "left")
    add_rich(par, label, size=size, italic=True)
    add_rich(par, value, size=size)
    return par


def _hrule(d, before=1, after=0):
    """Горизонтальная линия под шапкой титульного листа."""
    par = _tp_par(d, before, after, 0, 0, "center")
    p_pr = par._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "8")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), "2E74B5")
    p_bdr.append(bottom)
    p_pr.append(p_bdr)
    run = par.add_run("")
    _set_run_font(run, size=2)


def title_page(d):
    """Нарисовать титульный лист по образцу МАИ (без номера страницы)."""
    _tp_line(d, "Московский авиационный институт", size=14)
    _tp_line(d, "(национальный исследовательский университет)", size=14)
    _hrule(d, before=2, after=0)

    _tp_line(d, "Институт «Компьютерные науки и прикладная математика»",
             size=14, before=32, after=0)

    _tp_line(d, "Курсовой проект", size=14, bold=True, before=56, after=0)
    _tp_line(d, "«Теория автоматов и формальных языков»",
             size=14, bold=True, before=1, after=0)
    _tp_line(d, "VII семестр", size=14, bold=True, before=4, after=0)

    _tp_label(d, "Студент: ", "Колесник Д.С.", before=150)
    _tp_label(d, "Группа: ", "М8О-413Б-23")
    _tp_label(d, "Руководитель: ",
              "к.т.н., доцент ОЦ 8 Киндинова В.В.", size=13)
    _tp_label(d, "Оценка: ", "", before=26)
    _tp_label(d, "Дата: ", "")

    _tp_line(d, "Москва – 2026", size=14, bold=True, before=245, after=0)


# ---------------------------------------------------------------------------
#  Содержание разделов
# ---------------------------------------------------------------------------
def intro(d):
    """Введение: цель, вариант, состав работы и краткие итоги."""
    d.structural("ВВЕДЕНИЕ")
    d.p("Цель курсового проекта — спроектировать, обосновать и программно "
        "реализовать формальные модели распознавания и разбора цепочек для "
        "варианта № 13 (seed 5): регулярного языка, заданного паттерном "
        "`^\\d{5}$`, и контекстно-свободной грамматики G.")
    d.p("В работе последовательно решены четыре группы задач: построен "
        "детерминированный конечный автомат (ДКА) для пятизначных ZIP-кодов "
        "и доказана его минимальность; КС-грамматика приведена к виду без "
        "бесполезных символов, ε- и цепных правил и левой рекурсии, после "
        "чего для неё спроектированы недетерминированный и LL(1)-магазинные "
        "автоматы; построены LL(1)-анализатор с управляющей таблицей M и "
        "SLR(1)-анализатор методом активных префиксов с отношением OBLOW.")
    d.p("Все алгоритмы реализованы на языке Python 3 без внешних библиотек: "
        "`main.py` (часть 1), `part2.py`, `part3.py`, `part4.py`. Таблицы и "
        "числовые результаты отчёта получены из этих программ; корректность "
        "подтверждена автотестами, включая полный перебор 75 595 коротких "
        "цепочек для КС-грамматики.")


def task_section(d):
    """Раздел 1: постановка задачи и исходные данные варианта."""
    d.section("1 ПОСТАНОВКА ЗАДАЧИ")
    d.p("Вариант № 13 (seed 5) задаёт два исходных объекта. Первый — "
        "регулярный язык L над алфавитом цифр VT = {0, 1, …, 9}, заданный "
        "паттерном `^\\d{5}$`: это в точности цепочки из пяти десятичных "
        "цифр (ZIP-код). Требуется спроектировать леволинейную грамматику, "
        "преобразовать её в конечный автомат, при необходимости выполнить "
        "детерминизацию и минимизацию, а затем реализовать ДКА.")
    d.p("Второй объект — контекстно-свободная грамматика "
        "G = (VT, VN, P, S) со следующими правилами:")
    for line in ("A → bC      B → cA      C → dD      D → O      O → f",
                 "S → aABH    H → ε       M → v       E → hFd    B → jT",
                 "T → Tm      T → m"):
        d.formula(line)
    d.p("Здесь VT = {a, b, c, d, f, v, h, m, j}, VN = {S, A, B, C, D, O, H, "
        "M, E, F, T}. Символ ε в списке терминалов задания обозначает пустую "
        "правую часть правила H → ε и терминалом не является. Требуется "
        "устранить бесполезные символы и ε-правила, цепные правила и левую "
        "рекурсию, определить форму грамматики и привести её к нормальным "
        "формам, спроектировать и реализовать МП-автомат.")
    d.p("Для приведённой грамматики G4 в части 3 строится LL(1)-анализатор "
        "(управляющая таблица M и аналитическое описание вывода), а в части 4 "
        "— LR-анализатор методом активных префиксов: матрица OBLOW, функция "
        "переходов g(X), функция переноса-свёртки f(u) и управляющая таблица "
        "SLR(1).")


def part1_section(d):
    """Раздел 2: часть 1 — регулярная грамматика, ДКА и минимизация."""
    d.section("2 ЧАСТЬ 1. РЕГУЛЯРНЫЙ ЯЗЫК И ДЕТЕРМИНИРОВАННЫЙ "
              "КОНЕЧНЫЙ АВТОМАТ")

    d.subsection("2.1 Леволинейная грамматика")
    d.p("Язык L состоит из всех цепочек ровно из пяти цифр. Построим "
        "леволинейную грамматику GL = (VT, VN, P, S) с нетерминалами "
        "VN = {S, A, B, C, D}; каждый нетерминал накапливает определённое "
        "число уже порождённых цифр:")
    for line in (
        "A → 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9",
        "B → A0 | A1 | A2 | A3 | A4 | A5 | A6 | A7 | A8 | A9",
        "C → B0 | B1 | B2 | B3 | B4 | B5 | B6 | B7 | B8 | B9",
        "D → C0 | C1 | C2 | C3 | C4 | C5 | C6 | C7 | C8 | C9",
        "S → D0 | D1 | D2 | D3 | D4 | D5 | D6 | D7 | D8 | D9",
    ):
        d.formula(line)
    d.p("Все правила имеют вид A → Ba или A → a, поэтому GL — "
        "леволинейная регулярная грамматика (тип 3 по Хомскому). Цепочка "
        "«12345» выводится так: S ⇒ D5 ⇒ C45 ⇒ B345 ⇒ A2345 ⇒ 12345.")

    d.subsection("2.2 Преобразование в ДКА и диаграмма переходов")
    d.p("По каноническому алгоритму новому начальному состоянию q0 "
        "сопоставляются нетерминалы: A → q1, B → q2, C → q3, D → q4, "
        "S → qf. Правила A → d задают переходы δ(q0, d) = q1, а правила "
        "Y → Xd — переходы δ(X, d) = Y: δ(q1, d) = q2, δ(q2, d) = q3, "
        "δ(q3, d) = q4, δ(q4, d) = qf для любой цифры d ∈ {0, …, 9}. "
        "Допускающее множество F = {qf}. Для полноты функции переходов "
        "введено состояние-ловушка qerr: δ(qf, d) = qerr и δ(qerr, d) = qerr.")
    n1 = d.tab("Таблица переходов ДКА M",
               ["Состояние", "δ(q, d), d ∈ {0, …, 9}"],
               [["q0 (начальное)", "q1"],
                ["q1", "q2"],
                ["q2", "q3"],
                ["q3", "q4"],
                ["q4", "qf"],
                ["qf (допускающее)", "qerr"],
                ["qerr (ловушка)", "qerr"]],
               widths=[7.0, 7.0], font_size=11, header_size=11)
    d.p("В автомате нет ε-переходов, и для каждой пары (q, d) определён ровно "
        "один переход, следовательно, это ДКА. Формальное применение метода "
        "подмножеств даёт семь одноэлементных состояний [q0], [q1], …, "
        "[qerr], то есть подтверждает тот же автомат и не требует изменения "
        "числа состояний. Диаграмма переходов приведена на рисунке 1: все "
        "дуги помечены любой цифрой d ∈ {0, …, 9}.")
    _fig = os.path.join(HERE, "dfa_diagram.png")
    if os.path.exists(_fig):
        d.figure(_fig, width_cm=14.0,
                 caption="Рисунок 1 – Диаграмма переходов ДКА M")
    d.p("Трассировка: вход «12345» переводит автомат в qf ∈ F и допускается; "
        "вход «1234» останавливается в q4 ∉ F и отклоняется; вход «123456» "
        "после пяти цифр попадает в qf, а шестой цифрой — в qerr ∉ F и также "
        "отклоняется.")

    d.subsection("2.3 Минимизация и результаты")
    d.p("Поиск достижимых состояний обходом в ширину даёт "
        "U6 = {q0, q1, q2, q3, q4, qf, qerr} = Q: недостижимых состояний "
        "нет. Минимизация методом таблицы различимости (алгоритм Мура) "
        "начинается с разбиения {qf} и Q \\ {qf}: пары (qf, q) различимы "
        "пустой цепочкой. Далее по индукции различаются все пары (qi, qj) "
        "со i ≠ j, поскольку они требуют разного числа цифр до попадания в "
        "qf; состояние qerr отличается от любого другого тем, что из него "
        "нельзя попасть в qf. Все 21 пара состояний различимы, поэтому "
        "минимальный ДКА совпадает с построенным и содержит 7 состояний. "
        "Это согласуется с оценкой n + 2 для языка слов фиксированной длины "
        "n = 5 (пять состояний счётчика, допускающее состояние и ловушка).")
    d.p("Программа части 1 (`main.py`) реализует класс `FSAutomate` с "
        "полями states, alphabet, final_states, initial_state, rules и "
        "методами `add_rule`, `execute` (пошаговая трассировка) и функцией "
        "`create_zipcode_automaton`. Автотесты (`py main.py --test`) на "
        "девяти наборах пройдены: цепочки «12345», «00000», «98765» "
        "допущены; «1234», «123456», пустая строка, «1234a», «12 45», "
        "«abcde» отклонены.")


def part2_section(d):
    """Раздел 3: часть 2 — преобразование КС-грамматики и МП-автоматы."""
    d.section("3 ЧАСТЬ 2. КОНТЕКСТНО-СВОБОДНАЯ ГРАММАТИКА И "
              "МАГАЗИННЫЙ АВТОМАТ")

    d.subsection("3.1 Устранение бесполезных символов и ε-правил")
    d.p("Бесплодные нетерминалы находим как вершины графа грамматики, из "
        "которых нельзя вывести терминальную цепочку. Нетерминал F не имеет "
        "ни одного правила, а правило E → hFd содержит F, поэтому бесплодны "
        "E и F; правило E → hFd удаляется. Затем из S достижимы S, A, B, C, "
        "D, O, H, T и терминалы a, b, c, d, f, m, j; недостижим M, правило "
        "M → v удаляется, вместе с ним уходят не встречающиеся больше h и v. "
        "Получена приведённая грамматика G1 с правилами:")
    for line in ("S → aABH    A → bC      B → cA | jT    C → dD",
                 "D → O       O → f       H → ε           T → Tm | m"):
        d.formula(line)
    d.p("Множество ε-порождающих нетерминалов X = {A | A ⇒* ε} равно {H}: "
        "S ∉ X, поэтому новый начальный символ не нужен. Удаляем H → ε. "
        "Вхождение H есть только в правиле S → aABH; вычёркивание H даёт "
        "S → aAB. После этого H не встречается в правилах и становится "
        "бесполезным, поэтому удаляется и вариант S → aABH. Получена "
        "неукорачивающая грамматика G2:")
    for line in ("S → aAB     A → bC      B → cA | jT    C → dD",
                 "D → O       O → f       T → Tm | m"):
        d.formula(line)
    d.p("Язык при этом сохраняется: из S выводимы только цепочки, "
        "начинающиеся с a, поэтому пустая цепочка в L(G) не входила.")

    d.subsection("3.2 Устранение цепных правил и левой рекурсии")
    d.p("В G2 единственное цепное правило — D → O. Цепная пара (D, O) "
        "даёт правило D → f (единственное нецепное правило для O — O → f). "
        "После замены D → O на D → f нетерминал O становится недостижимым "
        "и удаляется, получается грамматика G3:")
    for line in ("S → aAB     A → bC      B → cA | jT    C → dD",
                 "D → f       T → Tm | m"):
        d.formula(line)
    d.p("Непосредственная левая рекурсия — правило T → Tm (A = T, α = m, "
        "β = m). По формуле устранения левой рекурсии получаем "
        "T → mT′ | m и T′ → mT′ | m. Итоговая грамматика G4:")
    for line in ("S → aAB     A → bC      B → cA | jT    C → dD",
                 "D → f       T → mT′ | m     T′ → mT′ | m"):
        d.formula(line)
    d.p("Язык грамматики: A ⇒ bC ⇒ bdD ⇒ bdf; B ⇒ cA ⇒ cbdf либо "
        "B ⇒ jT ⇒ jm^n, n ≥ 1; S ⇒ aAB. Следовательно, "
        "L(G) = {abdfcbdf} ∪ {abdf j m^n | n ≥ 1}. Все преобразования "
        "сохраняют язык: L(G4) = L(G3) = L(G2) = L(G1) = L(G).")

    d.subsection("3.3 Форма грамматики и нормальные формы")
    d.p("Каждое правило G4 имеет вид A → β, где A ∈ VN, β ∈ (VT ∪ VN)*, "
        "поэтому G4 — КС-грамматика (тип 2). Она неукорачивающая (нет "
        "правил с пустой правой частью и |A| ≤ |β|), не содержит левой "
        "рекурсии (каждая правая часть начинается с терминала), приведена "
        "(все нетерминалы продуктивны и достижимы из S) и однозначна: "
        "альтернативы для S, A, B, C, D начинаются с разных терминалов, а "
        "число применений T′ → mT′ однозначно задаётся числом букв m.")
    d.p("G4 уже находится в нормальной форме Грейбах: каждое правило имеет "
        "вид A → aα, где a ∈ VT, α ∈ VN*. Приведение к нормальной форме "
        "Хомского выполнено пятью шагами в строгом порядке: 1) длинное "
        "правило S → aAB свёрнуто в S → aQ1, Q1 → AB; 2) ε-правила уже "
        "устранены; 3) цепные правила уже устранены; 4) бесполезные символы "
        "уже удалены; 5) в правилах длины ≥ 2 терминалы вынесены во "
        "вспомогательные нетерминалы Xa, Xb, Xc, Xd, Xj, Xm с правилами "
        "Xi → i. Получена грамматика GH:")
    for line in ("S → XaQ1     Q1 → AB      A → XbC",
                 "B → XcA | XjT   C → XdD     D → f",
                 "T → XmT′ | m   T′ → XmT′ | m",
                 "Xa → a   Xb → b   Xc → c   Xd → d   Xj → j   Xm → m"):
        d.formula(line)
    d.p("Грамматика GH используется только для контрольного разбора CYK; "
        "для проектирования автоматов применяется G4.")

    d.subsection("3.4 Язык и магазинные автоматы")
    d.p("Магазинный автомат задаётся семёркой M = (Q, Σ, Γ, δ, q0, Z0, F), "
        "где δ: Q × (Σ ∪ {ε}) × Γ → 2^(Q × Γ*). Недетерминированный автомат "
        "M1 строится по G4 канонически: Q = {q0, q, qf}, "
        "Γ = VT ∪ VN ∪ {Z0}, F = {qf}; переходы задаются четырьмя группами:")
    for line in ("1) δ(q0, ε, Z0) = (q, SZ0);",
                 "2) δ(q, ε, A) ∋ (q, α) для каждого правила A → α из G4;",
                 "3) δ(q, a, a) = (q, ε) для каждого a ∈ VT;",
                 "4) δ(q, ⊥, Z0) = (qf, Z0), где ⊥ — маркер конца входа."):
        d.formula(line)
    d.p("Группа 2 разворачивает нетерминал на вершине магазина, группа 3 "
        "сверяет терминал, группа 4 фиксирует конец разбора. Недетерминизм "
        "проявляется в правилах для B (cA | jT) и T (mT′ | m). На цепочке "
        "abdfjm автомат последовательно разворачивает S, A, B, C, D, T, "
        "сверяет вход и приходит в (qf, ε, Z0); цепочка abdf обрывается в "
        "конфигурации (q, ε, BZ0), так как вход исчерпан, а магазин не пуст.")
    d.p("Грамматика G4 не является LL(1): альтернативы T → mT′ и T → m "
        "начинаются с одного символа m, множества FIRST пересекаются. "
        "Левая факторизация даёт G5:")
    for line in ("S → aAB     A → bC      B → cA | jT    C → dD",
                 "D → f       T → mT1     T1 → mT1 | ε"):
        d.formula(line)
    d.p("В G5 множества FIRST не пересекаются, а правило T1 → ε не создаёт "
        "конфликта, поскольку FOLLOW(T1) = {⊥}. Детерминированный LL(1)-"
        "автомат M2 имеет те же Q и Γ, что и M1, но разворачивает нетерминал "
        "по единственному элементу управляющей таблицы M: δ(q, a, A) = (q, α) "
        "тогда и только тогда, когда M[A, a] = (α, i); дополнительно "
        "δ(q, a, a) = (q, ε). Таблица M построена в разделе 4.")
    d.p("Программа части 2 (`part2.py`) реализует класс `Grammar` "
        "(remove_useless, remove_epsilon, remove_chains, "
        "remove_left_recursion, to_cnf, is_cnf, is_greibach, first_sets, "
        "follow_sets, is_ll1), класс `PDA` (accepts, run), построители "
        "автоматов M1 и M2 и контрольный разбор CYK. Автотесты: на 12 "
        "цепочках ответы M1, M2, CYK и эталона совпали — допущены abdfcbdf, "
        "abdfjm, abdfjmm, abdfjmmmm; отклонены abdf, abdfj, abdfcbdfm, "
        "abdfcbdfx, abdfjmj, abdfcb, dfcbdf, abdfjc. Полный перебор 2801 "
        "цепочки длины 0–4 не выявил ни одного ложного допускания.")


def part3_section(d):
    """Раздел 4: часть 3 — LL(1)-анализ, таблица M и трассировки."""
    d.section("4 ЧАСТЬ 3. LL(1)-АНАЛИЗ")
    g5 = part3.grammar_g5()
    rules_g5 = g5.rules

    d.subsection("4.1 Приведение грамматики к LL(1)")
    d.p("Исходная грамматика G4 не является LL(1)-грамматикой: у "
        "нетерминала T альтернативы mT′ и m начинаются с одного и того же "
        "терминала m. Вынесем общий префикс: T → mT1 и T1 → T′ | ε; так как "
        "T′ порождает m+, получаем T1 → mT1 | ε. Грамматика G5 с "
        "нумерацией правил 1–9:")
    d.formula("1 S → aAB       2 A → bC        3 B → cA")
    d.formula("4 B → jT        5 C → dD        6 D → f")
    d.formula("7 T → mT1       8 T1 → mT1      9 T1 → ε")
    d.p("Правило T1 → ε не нарушает LL(1): после T1 в любой выводимой "
        "цепочке может стоять только конец входа ⊥, поэтому FOLLOW(T1) = "
        "{⊥} не пересекается с FIRST(mT1) = {m}.")

    d.subsection("4.2 Множества FIRST, FOLLOW и управляющая таблица M")
    d.p("Множества FIRST и FOLLOW нетерминалов G5 приведены в таблице 2, а "
        "управляющая таблица M — в таблице 3. Элемент M[A, a] строится по "
        "правилу A → α, если a ∈ FIRST(α), и по правилу A → ε, если "
        "a ∈ FOLLOW(A).")
    first = g5.first_sets()
    follow = g5.follow_sets()
    ff_rows = []
    for nonterm in g5.N:
        fset = ", ".join(sorted(first[nonterm]))
        fol = ", ".join(sorted("⊥" if x == "ε" else x for x in follow[nonterm]))
        ff_rows.append([nonterm, "{" + fset + "}", "{" + fol + "}"])
    d.tab("Множества FIRST и FOLLOW грамматики G5",
          ["Нетерминал", "FIRST", "FOLLOW"], ff_rows,
          widths=[3.5, 6.0, 6.5], font_size=11, header_size=11)

    header_raw, rows_raw = g5.table_rows()
    header = [""] + list(header_raw)
    header[-1] = "⊥"
    m_rows = []
    for name, cells in rows_raw:
        m_rows.append([disp(name)] + [disp(c) for c in cells])
    d.p("В таблице 3 элементы (α, i) означают «заменить верхний символ "
        "магазина A на α и записать на выход номер правила i»; «ВЫБРОС» — "
        "снять верхний символ и сдвинуть вход; «ДОПУСК» — успешное "
        "завершение; прочерк — синтаксическая ошибка. Строки для терминалов "
        "задают сдвиг, строка ⊥ — допуск при пустом магазине.")
    d.tab("Управляющая таблица LL(1)-анализатора M",
          header, m_rows,
          widths=[1.7] + [1.7] * 8, font_size=9.5, header_size=10)
    d.p("В каждой клетке таблицы стоит не более одного элемента, поэтому "
        "конфликтов нет и грамматика G5 является LL(1)-грамматикой.")

    d.subsection("4.3 Аналитическое описание вывода")
    d.p("Анализатор хранит конфигурацию (x, Xa⊥, π): непрочитанный остаток "
        "входа x, магазин Xa с вершиной X слева и выходную ленту π. На "
        "каждом шаге по таблице M выбирается элемент M[X, a]; замена "
        "верхнего символа правилом и сдвиг входа выполняются согласно "
        "таблице 3. В таблице 4 приведена полная трассировка для цепочки "
        "abdfcbdf: выходная лента 1, 2, 5, 6, 3, 2, 5, 6 задаёт левый вывод "
        "этой цепочки.")
    res = g5.parse("abdfcbdf")
    trace_rows = []
    for st in res.steps:
        trace_rows.append([str(st.number), st.rest or "ε", st.stack_text(),
                           st.output or "ε", st.entry.text()])
    d.tab("Трассировка LL(1)-анализатора для цепочки abdfcbdf",
          ["№", "Вход", "Магазин", "Выход", "Действие"], trace_rows,
          widths=[1.0, 2.5, 2.8, 3.2, 5.5], font_size=9.5, header_size=10)

    result_rows = []
    for word in ("abdfcbdf", "abdfjm", "abdfjmm", "abdfjmj"):
        r = g5.parse(word)
        out = ", ".join(str(x) for x in r.output) if r.output else "—"
        status = "допущена" if r.accepted else "ошибка: " + (r.error or "")
        result_rows.append([word, str(len(r.steps)), out, disp(status)])
    d.p("Результаты разбора остальных контрольных цепочек сведены в "
        "таблицу 5. Цепочка abdfjmj отвергается в клетке M(T1, j): "
        "синтаксическая ошибка обнаруживается сразу после чтения префикса "
        "abdfjm, без зацикливания.")
    d.tab("Результаты LL(1)-разбора контрольных цепочек",
          ["Цепочка", "Шагов", "Выход (правила)", "Результат"],
          result_rows, widths=[2.8, 1.8, 4.4, 7.0],
          font_size=10.5, header_size=10.5)

    d.subsection("4.4 Реализация и результаты")
    d.p("Программа части 3 (`part3.py`) содержит классы `Entry`, `Step`, "
        "`ParseResult`, `LLGrammar` (first_sets, follow_sets, build_table, "
        "is_ll1, parse, left_derivation), функции `grammar_g4`, `grammar_g5` "
        "и `run_tests`. Режимы запуска: `py part3.py` — демонстрация, "
        "`py part3.py --test` — автотесты, `py part3.py --interactive` — "
        "интерактивный разбор.")
    d.p("Автотесты подтверждают отсутствие конфликтов в M, допуск пяти "
        "корректных и отклонение одиннадцати некорректных цепочек, "
        "совпадение левосторонних выводов с исходными цепочками и "
        "совпадение ответов анализатора с независимой проверкой на 75 595 "
        "цепочках.")


def part4_section(d):
    """Раздел 5: часть 4 — LR(1)-анализ методом активных префиксов."""
    d.section("5 ЧАСТЬ 4. LR-АНАЛИЗ МЕТОДОМ АКТИВНЫХ ПРЕФИКСОВ")
    g = part4.grammar_g4()
    occs = g.occurrences()
    states, labels, trans = g.determinize()
    matrix, row_order = g.oblow_matrix()
    end = part4.END

    d.subsection("5.1 Грамматика, вхождения и множества OFIRST")
    d.p("Для LR-анализа грамматика G4 пополняется правилом 0: S′ → S; "
        "правила 1–10 сохраняют нумерацию G4 (таблица 6). Каждое вхождение "
        "символа в правую часть правила снабжается номером правила: Xi — "
        "символ X в правиле i. В пополненной грамматике 19 вхождений; они "
        "служат строками и столбцами матрицы OBLOW.")
    rule_rows = []
    for idx, (lhs, rhs) in enumerate(g.rules):
        rule_rows.append([str(idx), "{} → {}".format(
            disp(lhs), "".join(disp(x) for x in rhs))])
    d.tab("Пополненная грамматика G4 с номерами правил",
          ["№", "Правило"], rule_rows, widths=[1.5, 11.5],
          font_size=10.5, header_size=11, align="left")

    d.p("Множество OFIRST(Yi) содержит само вхождение Yi и все вхождения, с "
        "которых могут начинаться цепочки, выводимые из Y. Для терминала оно "
        "состоит только из самого вхождения; для нетерминала в него входят "
        "первые вхождения правых частей всех его правил (рекурсивно). Все 19 "
        "множеств приведены в таблице 7. Именно попадание нескольких "
        "вхождений одного символа (например, m7 и m8 в OFIRST(T4)) делает "
        "автомат активных префиксов изначально недетерминированным.")
    of_rows_left = []
    values = []
    for occ in occs:
        vals = sorted(g.ofirst(occ), key=lambda o: (o.rule, o.pos))
        values.append((disp(occ.name),
                       "{" + ", ".join(disp(v.name) for v in vals) + "}"))
    half = (len(values) + 1) // 2
    for i in range(half):
        left = values[i]
        right = values[i + half] if i + half < len(values) else ("", "")
        of_rows_left.append([left[0], left[1], right[0], right[1]])
    d.tab("Множества OFIRST грамматических вхождений",
          ["Вхождение", "OFIRST", "Вхождение", "OFIRST"], of_rows_left,
          widths=[1.9, 6.2, 1.9, 6.2], font_size=9, header_size=9.5,
          align="left")

    d.subsection("5.2 Матрица OBLOW и детерминированный автомат")
    d.p("Отношение OBLOW (входит под) определяется так: Xi OBLOW Yj, если в "
        "грамматике есть правило A → αXiZjβ и Yj ∈ OFIRST(Zj); для маркера "
        "дна ⊥ OBLOW Yj, если Yj ∈ OFIRST(S0). Матрица (таблица 8) имеет 20 "
        "строк (19 вхождений и ⊥) и 19 столбцов (вхождения); в ней 22 "
        "единицы. Единица в клетке (Xi, Yj) означает, что магазинный символ "
        "Xi может находиться непосредственно под символом Yj.")
    oblow_header = [""] + [disp(o.name) for o in occs]
    oblow_rows = []
    for row in row_order:
        cells = [disp(row.name)]
        for col in occs:
            cells.append("1" if col in matrix[row] else "")
        oblow_rows.append(cells)
    d.tab("Матрица отношения OBLOW",
          oblow_header, oblow_rows,
          widths=[1.05] + [0.78] * len(occs),
          font_size=7.5, header_size=7.5, tight=True)

    d.p("По матрице строится НДКА: его состояния — вхождения и ⊥, переход из "
        "Xi по символу Y ведёт во все Yj, для которых Xi OBLOW Yj. "
        "Детерминизация методом подмножеств, начиная с {⊥}, даёт 18 "
        "состояний (таблица 9). Состояния m_{x} = {m7, m8} и m_{y} = {m9, m10} "
        "возникли из-за двух вхождений m в OFIRST(T4) и OFIRST(T′7), "
        "OFIRST(T′9). Каждому состоянию сопоставлен магазинный символ; "
        "последний столбец таблицы 9 задаёт функцию переходов g(u, X): "
        "например, g(⊥, S) = S0, g(⊥, a) = a1, g(a1, b) = b2, "
        "g(m_{x}, m) = m_{y}, g(a1, c) не определена.")
    g_rows = []
    symbols = g.symbols
    for i, (state, label) in enumerate(zip(states, labels)):
        items = sorted(state, key=lambda o: (o.rule, o.pos))
        subset = "{" + ", ".join(disp(o.name) for o in items) + "}"
        pieces = []
        for sym in symbols:
            if (i, sym) in trans:
                pieces.append("{} → {}".format(disp(sym),
                                               disp(labels[trans[(i, sym)]])))
        g_str = "; ".join(pieces) if pieces else "—"
        g_rows.append([str(i), disp(label), subset, g_str])
    d.tab("Состояния ДКА и функция переходов g(u, X)",
          ["№", "Обозн.", "Множество вхождений", "Переходы g(u, X)"],
          g_rows, widths=[0.7, 1.8, 4.3, 9.7],
          font_size=9.2, header_size=9.2, align="left")

    d.subsection("5.3 Функция g(X) и функция f(u): LR(0) и SLR(1)")
    d.p("Функция переноса-свёртки f(u) по верхнему магазинному символу u и "
        "очередному входному символу a выбирает одно из действий: П — "
        "перенос, Сi — свёртка по правилу i, Д — допуск, ошибка. По "
        "алгоритму 8.2 для LR(0)-грамматики без ε-правил: если состояние "
        "содержит S0 и только его, f(⊥) = Д; если состояние состоит из "
        "одного самого правого вхождения Xi правила i, вся строка заполняется "
        "свёрткой Сi; если в состоянии есть не самое правое вхождение, по "
        "всем символам, для которых определена g, выполняется перенос; "
        "остальные клетки — ошибка.")
    d.p("Для G4 алгоритм LR(0) обнаруживает два конфликта типа «перенос/"
        "свёртка» по символу m: в состоянии m_{x} = {m7, m8} требуется и "
        "перенос по m, и свёртка С8 (правило 8: T → m); в состоянии "
        "m_{y} = {m9, m10} — перенос по m и свёртка С10 (правило 10: "
        "T′ → m). Следовательно, G4 не является LR(0)-грамматикой.")
    d.p("Уточнение SLR(1) разрешает свёртку по правилу A → β только при "
        "очередном символе из FOLLOW(A). Множества FOLLOW приведены в "
        "таблице 10: FOLLOW(T) = FOLLOW(T′) = {⊥}. Поэтому в состоянии m_{x} "
        "по символу m возможен только перенос, а по ⊥ — свёртка С8; в "
        "состоянии m_{y} по m — только перенос, а по ⊥ — свёртка С10. Оба "
        "конфликта исчезают, и грамматика G4 является SLR(1)-грамматикой "
        "(но не LR(0)).")
    follow = g.follow_sets()
    fol_rows = []
    for nt in g.N:
        vals = ", ".join(sorted(follow[nt]))
        fol_rows.append([disp(nt), "{" + vals + "}"])
    d.tab("Множества FOLLOW грамматики G4",
          ["Нетерминал", "FOLLOW"], fol_rows,
          widths=[4.0, 12.0], font_size=10.5, header_size=11)

    d.subsection("5.4 Управляющая таблица")
    d.p("Управляющая таблица SLR(1) (таблица 11) объединяет функцию f(u) "
        "(столбцы терминалов и ⊥) и функцию переходов g по нетерминалам "
        "(столбцы S, A, B, C, D, T, T′). Обозначения: П — перенос, Сi — "
        "свёртка по правилу i, Д — допуск, прочерк — ошибка; в столбцах "
        "нетерминалов указано новое состояние ДКА после свёртки.")
    table, conflicts = g.f_slr()
    if conflicts:
        raise RuntimeError("SLR(1)-таблица содержит конфликты")
    terms = g.T + [end]
    nonterms = g.N
    table_headers = [""] + [disp(x) for x in terms] + [disp(x) for x in nonterms]
    table_rows = []
    for i, label in enumerate(labels):
        row = [disp(label)]
        for a in terms:
            act = table.get((i, a))
            row.append(act.text() if act is not None else "—")
        for nt in nonterms:
            if (i, nt) in trans:
                row.append(disp(labels[trans[(i, nt)]]))
            else:
                row.append("—")
        table_rows.append(row)
    d.tab("Управляющая таблица SLR(1)-анализатора",
          table_headers, table_rows,
          widths=[1.35] + [0.9] * 8 + [1.0] * 7,
          font_size=8.8, header_size=8.8, tight=True)

    d.subsection("5.5 Моделирование работы анализатора")
    d.p("Конфигурация анализатора — тройка (магазин, непрочитанный вход, "
        "выходная лента). Перенос кладёт на магазин g(верх, a); свёртка по "
        "правилу A → β снимает |β| символов и кладёт g(новый верх, A), а "
        "номер правила дописывает в выходную ленту. В таблице 12 приведена "
        "полная трассировка для цепочки abdfcbdf. Выходная лента "
        "6, 5, 2, 6, 5, 2, 3, 1 при чтении в обратном порядке задаёт "
        "правосторонний вывод цепочки из S.")
    r = g.parse("abdfcbdf")
    lr_trace = []
    for st in r.steps:
        stack_str = " ".join(disp(labels[x]) for x in st.stack)
        lr_trace.append([str(st.number), stack_str, st.rest or "ε",
                         st.output or "ε", st.action.full_text()])
    d.tab("Трассировка LR-анализатора для цепочки abdfcbdf",
          ["№", "Магазин", "Вход", "Выход", "Действие"], lr_trace,
          widths=[1.0, 4.9, 2.2, 2.7, 4.7], font_size=9.5, header_size=10)

    lr_results = []
    for word in ("abdfcbdf", "abdfjm", "abdfjmm", "abdfjmj"):
        rr = g.parse(word)
        out = ", ".join(str(x) for x in rr.output) if rr.output else "—"
        if rr.accepted:
            status = "допущена"
        else:
            status = "ошибка: " + disp(rr.error or "")
        lr_results.append([word, str(len(rr.steps)), out, status])
    d.p("Остальные контрольные цепочки (таблица 13) разбираются аналогично; "
        "ошибочная цепочка abdfjmj приводит к ошибке в клетке f(m_{x}, j) на "
        "шаге 10. Для всех допущенных цепочек программа проверяет, что "
        "обратная последовательность номеров свёрток действительно даёт "
        "правосторонний вывод из S.")
    d.tab("Результаты LR-разбора контрольных цепочек",
          ["Цепочка", "Шагов", "Выход (правила)", "Результат"],
          lr_results, widths=[2.8, 1.8, 4.4, 7.0],
          font_size=10.5, header_size=10.5)

    d.subsection("5.6 Реализация и результаты")
    d.p("Программа части 4 (`part4.py`) содержит классы `Occ`, `Action`, "
        "`Step`, `ParseResult`, `LRGrammar` (occurrences, ofirst, "
        "oblow_matrix, nfa, determinize, follow_sets, actions_lr0, f_lr0, "
        "actions_slr, f_slr, parse, right_derivation), функцию `grammar_g4` "
        "и автотесты. Режимы запуска: `py part4.py`, `py part4.py --test`, "
        "`py part4.py --interactive`.")
    d.p("Автотесты подтверждают 19 вхождений и все множества OFIRST, 22 "
        "единицы матрицы OBLOW, 18 состояний ДКА, наличие ровно двух "
        "LR(0)-конфликтов и их устранение при переходе к SLR(1), правильность "
        "разбора контрольных цепочек и правых выводов. Дополнительно "
        "выполнена сверка с независимой проверкой на 75 595 цепочках; все "
        "тесты пройдены.")


def conclusion(d):
    """Заключение по всем четырём частям проекта."""
    d.structural("ЗАКЛЮЧЕНИЕ")
    d.p("В курсовом проекте по варианту № 13 (seed 5) выполнены все четыре "
        "части задания. Для регулярного языка пятизначных ZIP-кодов "
        "построена леволинейная грамматика, преобразованная в полный ДКА из "
        "7 состояний; доказано, что все состояния достижимы и попарно "
        "различимы, поэтому ДКА минимален. Программа `main.py` прошла все "
        "автотесты.")
    d.p("Для исходной КС-грамматики G устранены бесплодные нетерминалы E, F "
        "и недостижимый M, удалено ε-правило H → ε, устранены цепное "
        "правило D → O и левая рекурсия T → Tm. Получена приведённая "
        "неукорачивающая однозначная грамматика G4 без левой рекурсии, уже "
        "находящаяся в нормальной форме Грейбах; для контроля построена её "
        "нормальная форма Хомского. Язык L(G) = {abdfcbdf} ∪ "
        "{abdf j m^n | n ≥ 1}. Спроектированы недетерминированный МП-автомат "
        "M1 и детерминированный LL(1)-автомат M2; `part2.py` подтвердил "
        "совпадение их ответов с контрольным разбором CYK.")
    d.p("В части 3 левая факторизация G4 дала LL(1)-грамматику G5. "
        "Построены множества FIRST и FOLLOW, управляющая таблица M без "
        "конфликтов, выполнен аналитический разбор цепочек abdfcbdf, abdfjm, "
        "abdfjmm и ошибочной abdfjmj; `part3.py` подтвердил результаты на "
        "75 595 цепочках.")
    d.p("В части 4 построены 19 грамматических вхождений, множества OFIRST, "
        "матрица OBLOW с 22 единицами, детерминированный автомат из 18 "
        "состояний и функция g(X). Показано, что G4 не является LR(0)-"
        "грамматикой из-за двух конфликтов в состояниях m_{x} и m_{y} по "
        "символу m; уточнение по SLR(1) с использованием FOLLOW(T) = "
        "FOLLOW(T′) = {⊥} устраняет оба конфликта. Построена управляющая "
        "таблица SLR(1) и промоделированы все контрольные цепочки; "
        "`part4.py` подтвердил результат на 75 595 цепочках. Таким образом, "
        "все поставленные задачи решены и программно проверены.")


def sources(d):
    """Список использованных источников по ГОСТ."""
    d.structural("СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ")
    items = [
        "ГОСТ 7.32–2017. Система стандартов по информации, библиотечному и "
        "издательскому делу. Отчёт о научно-исследовательской работе. "
        "Структура и правила оформления. — М.: Стандартинформ, 2017. — 27 с.",
        "Методические материалы по курсовому проекту по дисциплине «Теория "
        "автоматов и формальные языки». — М.: МАИ, 2026.",
        "Конспект лекций по дисциплине «Теория автоматов и формальные "
        "языки» (разделы LL(k)- и LR(k)-анализа). — М.: МАИ, 2026.",
        "Ахо А., Лам М., Сети Р., Ульман Дж. Компиляторы: принципы, "
        "технологии и инструменты. — 2-е изд. — М.: Вильямс, 2008. — 1184 с.",
        "Хопкрофт Дж., Мотвани Р., Ульман Дж. Введение в теорию автоматов, "
        "языков и вычислений. — 2-е изд. — М.: Вильямс, 2008. — 528 с.",
        "Python Software Foundation. Python 3 Documentation. — URL: "
        "https://docs.python.org/3/ (дата обращения: 20.12.2026).",
    ]
    for i, item in enumerate(items, 1):
        d.p("{} {}".format(i, item), align="just", indent=True)


def build_document(pages):
    """Собрать весь документ и вернуть список заголовков оглавления."""
    d = GostDoc()
    title_page(d)
    d.toc_page()
    intro(d)
    task_section(d)
    part1_section(d)
    part2_section(d)
    part3_section(d)
    part4_section(d)
    conclusion(d)
    sources(d)
    d.finish_toc(pages)
    d.save(OUT_DOCX)
    return d.headings


# ---------------------------------------------------------------------------
#  Двухпроходная сборка с настоящими номерами страниц в содержании
# ---------------------------------------------------------------------------
def _norm(text):
    """Нормализовать текст для поиска заголовка на страницах PDF."""
    text = text.lower().replace("ё", "е").replace("«", "").replace("»", "")
    text = re.sub(r"[\s\u00ad]+", "", text)
    text = re.sub(r"[.,;:()\-–—]", "", text)
    return text


def _scan_pages(pdf_path, headings):
    """Найти номера страниц заголовков в PDF первого прохода."""
    import pypdf

    reader = pypdf.PdfReader(pdf_path)
    pages = [p.extract_text() or "" for p in reader.pages]
    norm = [_norm(t) for t in pages]
    toc_idx = [i for i in range(1, len(norm))
               if "содержание" in norm[i][:120]]
    start = (max(toc_idx) + 1) if toc_idx else 2
    mapping = {}
    current = start
    for level, text in headings:
        needle = _norm(text)
        found = None
        for i in range(current, len(norm)):
            if needle in norm[i]:
                found = i
                break
        if found is None:
            # запасной поиск по началу заголовка
            short = needle[:24]
            for i in range(current, len(norm)):
                if short in norm[i]:
                    found = i
                    break
        if found is None:
            raise RuntimeError("Не найден заголовок в PDF: {!r}".format(text))
        mapping[text] = found + 1
        current = found
    return mapping, len(pages)


def main():
    """Точка входа: draft или final <pdf-первого-прохода>."""
    mode = sys.argv[1] if len(sys.argv) > 1 else "draft"
    if mode == "draft":
        headings = build_document({})
        with open(HEADINGS_JSON, "w", encoding="utf-8") as fh:
            json.dump(headings, fh, ensure_ascii=False, indent=1)
        print("DOCX (draft):", OUT_DOCX)
        print("Заголовков в оглавлении:", len(headings))
    elif mode == "final":
        if len(sys.argv) < 3:
            raise SystemExit("Укажите путь к PDF первого прохода")
        with open(HEADINGS_JSON, encoding="utf-8") as fh:
            headings = [(l, t) for l, t in json.load(fh)]
        mapping, total = _scan_pages(sys.argv[2], headings)
        with open(PAGES_JSON, "w", encoding="utf-8") as fh:
            json.dump(mapping, fh, ensure_ascii=False, indent=1)
        build_document(mapping)
        print("Страниц в PDF первого прохода:", total)
        for (_, text), page in zip(headings, [mapping[t] for _, t in headings]):
            print("  {:>2}  {}".format(page, text))
        print("DOCX (final):", OUT_DOCX)
    else:
        raise SystemExit("Режимы: draft | final <pdf>")


if __name__ == "__main__":
    main()
