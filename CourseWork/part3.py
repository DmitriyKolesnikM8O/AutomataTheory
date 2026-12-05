# -*- coding: utf-8 -*-
"""
Курсовой проект по теории автоматов и формальных языков (МАИ).
Часть 3. LL(1)-анализ: управляющая таблица M и табличный анализатор.

Вариант 13 (seed 5). Исходная приведённая грамматика G4:

    S -> aAB      A -> bC      B -> cA | jT
    C -> dD       D -> f       T -> mT' | m
    T' -> mT' | m

Грамматика G4 не является LL(1): у нетерминалов T и T' обе альтернативы
начинаются с одного и того же терминала m. После левой факторизации
получается LL(1)-грамматика G5:

    S -> aAB      A -> bC      B -> cA | jT
    C -> dD       D -> f       T -> mT1
    T1 -> mT1 | eps

Именно для G5 в этой части строятся множества FIRST/FOLLOW, управляющая
таблица M и табличный LL(1)-анализатор.

Что делает программа (пункты 9-11 задания):
    1) строит множества FIRST и FOLLOW для G5;
    2) строит управляющую таблицу M на множестве
       (V U T U {дно магазина}) x (T U {конец цепочки});
    3) проверяет, что конфликтов в таблице нет (G5 - LL(1)-грамматика);
    4) аналитически выполняет разбор цепочек по таблице M, печатая
       последовательность конфигураций (x, Xa, pi);
    5) независимо проверяет результат по описанию языка.

Обозначения:
    eps  - пустая правая часть правила (пустая цепочка);
    END  - маркер конца входной цепочки (столбец «eps» таблицы M);
    BOT  - маркер дна магазина (строка «дно» таблицы M);
    pi   - выходная лента: последовательность номеров применённых правил.

Запуск:
    py part3.py                - построение таблицы и разбор примеров;
    py part3.py --test         - только автотесты;
    py part3.py --interactive  - разбор введённых цепочек по шагам.
"""

import re
import sys
from itertools import product

# ---------------------------------------------------------------------------
#  Обозначения
# ---------------------------------------------------------------------------
END = "ε"          # маркер конца входной цепочки (столбец «ε»)
BOT = "⊥"          # маркер дна магазина (строка «⊥»)

RULE = "rule"      # элемент таблицы M: (beta, i) - применить правило i
SHIFT = "shift"    # элемент таблицы M: ВЫБРОС
ACCEPT = "accept"  # элемент таблицы M: ДОПУСК
ERROR = "error"    # элемент таблицы M: ОШИБКА

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


# ---------------------------------------------------------------------------
#  Элементы таблицы и результаты разбора
# ---------------------------------------------------------------------------
class Entry:
    """Элемент управляющей таблицы M.

    По определению элемент M(X, a) принимает одно из четырёх значений:
        (beta, i)  - заменить верхний символ X цепочкой beta и записать
                     на выход номер правила i;
        ВЫБРОС     - снять верхний символ магазина и сдвинуть вход;
        ДОПУСК     - разбор успешно завершён;
        ОШИБКА     - цепочка не принадлежит языку.

    Атрибуты:
        kind - RULE, SHIFT, ACCEPT или ERROR;
        rhs  - правая часть правила (только для kind == RULE);
        rule - номер правила (только для kind == RULE).
    """

    def __init__(self, kind, rhs=None, rule=None):
        """Создать элемент таблицы заданного вида."""
        self.kind = kind
        self.rhs = tuple(rhs) if rhs is not None else None
        self.rule = rule

    def text(self):
        """Текстовое представление элемента так, как оно пишется в таблице."""
        if self.kind == RULE:
            return "({}, {})".format(fmt_rhs(self.rhs), self.rule)
        if self.kind == SHIFT:
            return "ВЫБРОС"
        if self.kind == ACCEPT:
            return "ДОПУСК"
        return "ОШИБКА"

    def action_text(self):
        """Описание действия элемента человеческим языком."""
        if self.kind == RULE:
            return "заменить верх магазина на «{}», записать правило {}".format(
                fmt_rhs(self.rhs), self.rule)
        if self.kind == SHIFT:
            return "снять верхний символ и сдвинуть вход на один символ"
        if self.kind == ACCEPT:
            return "разбор завершён: цепочка принадлежит языку"
        return "разбор прекращён: синтаксическая ошибка"

    def __eq__(self, other):
        """Сравнение элементов по виду, правой части и номеру правила."""
        return (isinstance(other, Entry) and self.kind == other.kind
                and self.rhs == other.rhs and self.rule == other.rule)

    def __hash__(self):
        """Хеш нужен, чтобы складывать элементы в множества."""
        return hash((self.kind, self.rhs, self.rule))


class Step:
    """Одна строка трассировки LL(1)-анализатора.

    Атрибуты:
        number - номер шага (с единицы);
        rest   - непрочитанная часть входной цепочки;
        stack  - содержимое магазина (кортеж, верхний символ - последний);
        output - содержимое выходной ленты pi;
        top    - верхний символ магазина;
        ahead  - очередной символ входа (END, если вход исчерпан);
        entry  - элемент таблицы M, выбранный на этом шаге.
    """

    def __init__(self, number, rest, stack, output, top, ahead, entry):
        """Сохранить состояние анализатора перед очередным шагом."""
        self.number = number
        self.rest = rest
        self.stack = stack
        self.output = output
        self.top = top
        self.ahead = ahead
        self.entry = entry

    def stack_text(self):
        """Магазин в записи «вершина слева»: например, aAB⊥."""
        return "".join(reversed(self.stack))

    def config_text(self):
        """Конфигурация (x, Xa⊥, pi) в текстовом виде."""
        return "({}, {}, {})".format(self.rest or "ε", self.stack_text(),
                                     self.output or "ε")


class ParseResult:
    """Результат разбора одной цепочки.

    Атрибуты:
        word     - разбираемая цепочка;
        accepted - True, если цепочка допущена;
        steps    - список объектов Step;
        output   - список номеров применённых правил (левый разбор);
        error    - текст ошибки или None.
    """

    def __init__(self, word, accepted, steps, output, error=None):
        """Сохранить результат разбора."""
        self.word = word
        self.accepted = accepted
        self.steps = steps
        self.output = output
        self.error = error


# ---------------------------------------------------------------------------
#  LL(1)-грамматика
# ---------------------------------------------------------------------------
def fmt_rhs(rhs):
    """Правая часть правила строкой; пустая правая часть записывается как ε."""
    return "".join(rhs) if rhs else "ε"


class LLGrammar:
    """КС-грамматика, для которой строится LL(1)-таблица.

    Атрибуты:
        N     - список нетерминалов в порядке вывода;
        T     - список терминалов в порядке вывода;
        rules - список правил [(A, (x1, ..., xn)), ...]; номер правила
                равен индексу в списке плюс единица;
        start - начальный символ S.

    Множества FIRST/FOLLOW и таблица M вычисляются один раз и кешируются.
    """

    def __init__(self, nonterminals, terminals, rules, start):
        """Создать грамматику из готовых списков символов и правил."""
        self.N = list(nonterminals)
        self.T = list(terminals)
        self.rules = [(a, tuple(rhs)) for a, rhs in rules]
        self.start = start
        self.Nset = set(self.N)
        self.Tset = set(self.T)
        self._first = None
        self._follow = None
        self._table = None
        self._conflicts = None

    # -- множества FIRST и FOLLOW -----------------------------------------
    def first_sets(self):
        """Множества FIRST нетерминалов (с ε для выводимых пустых цепочек)."""
        if self._first is not None:
            return self._first
        first = {a: set() for a in self.N}
        changed = True
        while changed:
            changed = False
            for a, rhs in self.rules:
                seq = self.first_sequence(rhs, first)
                before = len(first[a])
                first[a] |= seq
                if len(first[a]) != before:
                    changed = True
        self._first = first
        return first

    def first_sequence(self, seq, first=None):
        """Множество FIRST цепочки символов; ε входит, если цепочка выводима в ε.

        Параметр first позволяет передать уже частично вычисленные множества
        FIRST нетерминалов (используется в итерации до неподвижной точки).
        """
        if first is None:
            first = self.first_sets()
        result = set()
        for x in seq:
            if x in self.Tset:
                result.add(x)
                return result
            result |= first[x] - {END}
            if END not in first[x]:
                return result
        result.add(END)
        return result

    def follow_sets(self):
        """Множества FOLLOW нетерминалов; конец цепочки обозначен через ε."""
        if self._follow is not None:
            return self._follow
        follow = {a: set() for a in self.N}
        follow[self.start].add(END)
        changed = True
        while changed:
            changed = False
            for a, rhs in self.rules:
                for i, x in enumerate(rhs):
                    if x not in self.Nset:
                        continue
                    tail = rhs[i + 1:]
                    f = self.first_sequence(tail)
                    before = len(follow[x])
                    follow[x] |= f - {END}
                    if END in f:
                        follow[x] |= follow[a]
                    if len(follow[x]) != before:
                        changed = True
        self._follow = follow
        return follow

    # -- управляющая таблица ----------------------------------------------
    def build_table(self):
        """Построить таблицу M по алгоритму 3.10.

        Возвращает пару (M, conflicts):
            M         - словарь {(X, a): Entry};
            conflicts - словарь {(X, a): [Entry, ...]} для клеток, в которые
                        попали разные значения (у LL(1)-грамматики пуст).
        """
        if self._table is not None:
            return self._table, self._conflicts
        cells = {}

        def put(key, entry):
            """Добавить значение в клетку, сохраняя все варианты."""
            cells.setdefault(key, []).append(entry)

        first = self.first_sets()
        follow = self.follow_sets()
        for number, (a, rhs) in enumerate(self.rules, 1):
            f = self.first_sequence(rhs, first)
            entry = Entry(RULE, rhs, number)
            for t in f - {END}:
                put((a, t), entry)
            if END in f:
                for t in follow[a]:
                    put((a, t), entry)
        for t in self.T:
            put((t, t), Entry(SHIFT))
        put((BOT, END), Entry(ACCEPT))

        table = {}
        conflicts = {}
        for key, values in cells.items():
            uniq = []
            for e in values:
                if e not in uniq:
                    uniq.append(e)
            table[key] = uniq[0]
            if len(uniq) > 1:
                conflicts[key] = uniq
        self._table = table
        self._conflicts = conflicts
        return table, conflicts

    def is_ll1(self):
        """Проверить, что таблица M не содержит конфликтов."""
        _, conflicts = self.build_table()
        return not conflicts

    # -- разбор -------------------------------------------------------------
    def parse(self, word, limit=2000):
        """Разобрать цепочку табличным LL(1)-анализатором.

        Возвращает объект ParseResult. Если в цепочке есть символы вне
        алфавита, разбор сразу считается неуспешным.

        Магазин хранится списком, верхний символ - последний элемент.
        Входная головка - это индекс pos в строке word; когда pos выходит
        за конец строки, очередным символом считается маркер END.
        """
        bad = sorted(set(word) - self.Tset)
        if bad:
            return ParseResult(word, False, [], [],
                               "символы вне алфавита: " + ", ".join(bad))
        table, _ = self.build_table()
        stack = [BOT, self.start]
        pos = 0
        output = []
        steps = []
        for _ in range(limit):
            top = stack[-1]
            ahead = word[pos] if pos < len(word) else END
            entry = table.get((top, ahead), Entry(ERROR))
            steps.append(Step(len(steps) + 1, word[pos:], tuple(stack),
                              "".join(str(n) for n in output), top, ahead, entry))
            if entry.kind == RULE:
                stack.pop()
                stack.extend(reversed(entry.rhs))
                output.append(entry.rule)
            elif entry.kind == SHIFT:
                stack.pop()
                pos += 1
            elif entry.kind == ACCEPT:
                return ParseResult(word, True, steps, output)
            else:
                return ParseResult(
                    word, False, steps, output,
                    "M({}, {}) = ОШИБКА".format(top, ahead))
        return ParseResult(word, False, steps, output, "превышен лимит шагов")

    # -- аналитический вывод --------------------------------------------------
    def left_derivation(self, rule_numbers):
        """Построить левосторонний вывод по последовательности номеров правил.

        Возвращает список пар (номер правила, сентенциальная форма) после
        каждого шага. Первым элементом идёт исходная форма S (номер None).
        """
        form = [self.start]
        result = [(None, "".join(form))]
        for number in rule_numbers:
            a, rhs = self.rules[number - 1]
            for i, x in enumerate(form):
                if x in self.Nset:
                    if x != a:
                        raise ValueError(
                            "правило {} применяется не к левому нетерминалу"
                            .format(number))
                    form[i:i + 1] = list(rhs)
                    break
            result.append((number, "".join(form)))
        return result

    # -- печать ---------------------------------------------------------------
    def show(self, title="Грамматика:"):
        """Напечатать грамматику в виде списка пронумерованных правил."""
        print(title)
        for i, (a, rhs) in enumerate(self.rules, 1):
            print("    p{}: {} -> {}".format(i, a, fmt_rhs(rhs)))

    def show_sets(self):
        """Напечатать множества FIRST и FOLLOW."""
        first = self.first_sets()
        follow = self.follow_sets()
        print("    {:<4} {:<18} {}".format("A", "FIRST(A)", "FOLLOW(A)"))
        for a in self.N:
            print("    {:<4} {:<18} {}".format(
                a, "{" + ", ".join(sorted(first[a])) + "}",
                "{" + ", ".join(sorted(follow[a])) + "}"))

    def table_rows(self):
        """Строки таблицы M для печати: (метка строки, [значения по столбцам])."""
        table, _ = self.build_table()
        cols = self.T + [END]
        rows = []
        for x in self.N + self.T + [BOT]:
            rows.append((x, [table[(x, c)].text() if (x, c) in table else "—"
                             for c in cols]))
        return cols, rows

    def show_table(self):
        """Напечатать управляющую таблицу M."""
        cols, rows = self.table_rows()
        width = 11
        print("    " + " " * 4 + "".join(c.center(width) for c in cols))
        for name, values in rows:
            print("    " + name.ljust(4)
                  + "".join(v.center(width) for v in values))

    def show_trace(self, result):
        """Напечатать трассировку разбора в виде таблицы конфигураций."""
        print("    {:<4} {:<24} {:<14} {:<8} {}".format(
            "шаг", "конфигурация (x, магазин, pi)", "M(X, a)", "выход", "действие"))
        for s in result.steps:
            print("    {:<4} {:<24} {:<14} {:<8} {}".format(
                s.number, s.config_text(), s.entry.text(), s.output,
                s.entry.action_text()))


# ---------------------------------------------------------------------------
#  Грамматики варианта
# ---------------------------------------------------------------------------
def grammar_g4():
    """Исходная грамматика G4 (без ε-правил) - только для сравнения.

    В части 3 она не используется для разбора: сначала нужно показать,
    почему G4 не является LL(1), и выполнить левую факторизацию.
    """
    N = ["S", "A", "B", "C", "D", "T", "T1"]
    T = ["a", "b", "c", "d", "f", "j", "m"]
    rules = [
        ("S", ("a", "A", "B")),
        ("A", ("b", "C")),
        ("B", ("c", "A")),
        ("B", ("j", "T")),
        ("C", ("d", "D")),
        ("D", ("f",)),
        ("T", ("m", "T1")),
        ("T", ("m",)),
        ("T1", ("m", "T1")),
        ("T1", ("m",)),
    ]
    return LLGrammar(N, T, rules, "S")


def grammar_g5():
    """Грамматика G5 - результат левой факторизации G4.

    Общий префикс m у правил T -> mT' | m вынесен в отдельное правило:
    T -> mT1, T1 -> mT1 | eps. Полученная грамматика является LL(1).
    """
    N = ["S", "A", "B", "C", "D", "T", "T1"]
    T = ["a", "b", "c", "d", "f", "j", "m"]
    rules = [
        ("S", ("a", "A", "B")),
        ("A", ("b", "C")),
        ("B", ("c", "A")),
        ("B", ("j", "T")),
        ("C", ("d", "D")),
        ("D", ("f",)),
        ("T", ("m", "T1")),
        ("T1", ("m", "T1")),
        ("T1", ()),
    ]
    return LLGrammar(N, T, rules, "S")


def in_language(word):
    """Независимая проверка принадлежности цепочки языку L(G5).

    Язык грамматики: L(G) = {abdfcbdf} U {abdf j m^n | n >= 1}.
    Функция не использует таблицу M и служит для перекрёстной проверки.
    """
    return bool(re.fullmatch(r"abdfcbdf|abdfjm+", word))


# ---------------------------------------------------------------------------
#  Демонстрация
# ---------------------------------------------------------------------------
def show_factorization():
    """Объяснить, почему G4 не LL(1), и показать результат факторизации."""
    print("=" * 72)
    print("ПУНКТ 9. Грамматика, для которой строится управляющая таблица")
    print("=" * 72)
    g4 = grammar_g4()
    g4.show("Исходная приведённая грамматика G4:")
    print()
    print("  У нетерминалов T и T1 (T') обе альтернативы начинаются с m:")
    print("      T  -> mT1 | m,   T1 -> mT1 | m.")
    print("  Поэтому FIRST(mT1) = FIRST(m) = {m}: по одному символу входа")
    print("  нельзя решить, какое правило применять. G4 не является LL(1).")
    print("  Выполняем левую факторизацию: T -> mT1, T1 -> mT1 | eps.")
    print()
    g5 = grammar_g5()
    g5.show("Грамматика G5 после факторизации:")
    print("  Проверка: таблица M для G5 не содержит конфликтов —",
          "да." if g5.is_ll1() else "нет.")


def demo_parse(g, word):
    """Разобрать цепочку и напечатать вывод и трассировку."""
    print("\n" + "-" * 72)
    print("Разбор цепочки «{}»".format(word))
    print("-" * 72)
    result = g.parse(word)
    if result.error and not result.steps:
        print("  " + result.error)
        return
    g.show_trace(result)
    print()
    if result.accepted:
        print("  Выходная лента (номера правил):", "".join(map(str, result.output)))
        derivation = g.left_derivation(result.output)
        print("  Левосторонний вывод:")
        for number, form in derivation:
            prefix = "S" if number is None else "=>({})".format(number)
            print("      {:<6} {}".format(prefix, form))
        print("  Цепочка принадлежит языку.")
    else:
        print("  Ошибка:", result.error)
        print("  Цепочка не принадлежит языку.")


def demo():
    """Полная демонстрация: таблица M и разбор характерных цепочек."""
    show_factorization()
    g = grammar_g5()

    print("\n" + "=" * 72)
    print("ПУНКТ 9. Множества FIRST и FOLLOW грамматики G5")
    print("=" * 72)
    g.show_sets()

    print("\n" + "=" * 72)
    print("ПУНКТ 9. Управляющая таблица M")
    print("=" * 72)
    print("  Строки — символы V U T U {⊥}, столбцы — терминалы и маркер")
    print("  конца цепочки ε. Прочерк означает ОШИБКУ.")
    print()
    g.show_table()

    print("\n" + "=" * 72)
    print("ПУНКТ 10. Аналитическое описание вывода")
    print("=" * 72)
    demo_parse(g, "abdfcbdf")
    demo_parse(g, "abdfjm")
    demo_parse(g, "abdfjmm")
    demo_parse(g, "abdfjmj")

    print("\n" + "=" * 72)
    print("ПУНКТ 11. Автотесты")
    print("=" * 72)
    run_tests(verbose=True)


# ---------------------------------------------------------------------------
#  Интерактивный режим
# ---------------------------------------------------------------------------
def interactive():
    """Интерактивный режим: разбор введённых цепочек по шагам.

    Пустая строка завершает работу. Для каждой цепочки печатается
    трассировка табличного анализатора и независимая проверка по описанию
    языка.
    """
    g = grammar_g5()
    print("=" * 72)
    print("ИНТЕРАКТИВНЫЙ РЕЖИМ: LL(1)-анализ")
    print("=" * 72)
    print("  Алфавит: {}".format(", ".join(g.T)))
    print("  Язык:    L(G) = {abdfcbdf} U {abdf j m^n | n >= 1}")
    print("  Пустая строка — выход.")
    while True:
        try:
            word = input("\nЦепочка: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not word:
            break
        result = g.parse(word)
        if result.error and not result.steps:
            print("  " + result.error)
            continue
        g.show_trace(result)
        verdict = "допускает" if result.accepted else "не допускает"
        check = in_language(word)
        print("  Анализатор {} цепочку «{}».".format(verdict, word))
        print("  Независимая проверка по описанию языка: {}.".format(
            "допускает" if check else "не допускает"))
        if result.accepted != check:
            print("  ВНИМАНИЕ: результаты расходятся!")


# ---------------------------------------------------------------------------
#  Автотесты
# ---------------------------------------------------------------------------
def check_parser_vs_language(g, words, label):
    """Сверить ответы анализатора с независимой проверкой на наборе слов.

    Возвращает число проверенных цепочек; при расхождении печатает
    контрпример и поднимает AssertionError.
    """
    count = 0
    for word in words:
        count += 1
        got = g.parse(word).accepted
        want = in_language(word)
        if got != want:
            raise AssertionError(
                "{}: на цепочке «{}» анализатор дал {}, а язык требует {}"
                .format(label, word, got, want))
    return count


def run_tests(verbose=True):
    """Автотесты: таблица M, разбор известных цепочек, перебор коротких слов."""
    g = grammar_g5()

    # 1. Грамматика должна быть LL(1), таблица - без конфликтов.
    assert g.is_ll1(), "таблица M содержит конфликты"
    table, conflicts = g.build_table()
    assert not conflicts

    # 2. Выборочные клетки таблицы.
    expected = {
        ("S", "a"): Entry(RULE, ("a", "A", "B"), 1),
        ("A", "b"): Entry(RULE, ("b", "C"), 2),
        ("B", "c"): Entry(RULE, ("c", "A"), 3),
        ("B", "j"): Entry(RULE, ("j", "T"), 4),
        ("C", "d"): Entry(RULE, ("d", "D"), 5),
        ("D", "f"): Entry(RULE, ("f",), 6),
        ("T", "m"): Entry(RULE, ("m", "T1"), 7),
        ("T1", "m"): Entry(RULE, ("m", "T1"), 8),
        ("T1", END): Entry(RULE, (), 9),
        ("a", "a"): Entry(SHIFT),
        ("m", "m"): Entry(SHIFT),
        (BOT, END): Entry(ACCEPT),
        ("S", "b"): Entry(ERROR),
        ("D", "m"): Entry(ERROR),
        (BOT, "a"): Entry(ERROR),
    }
    for key, want in expected.items():
        got = table.get(key, Entry(ERROR))
        assert got == want, "M{} = {}, ожидалось {}".format(
            key, got.text(), want.text())

    # 3. Допустимые и недопустимые цепочки.
    good = ["abdfcbdf", "abdfjm", "abdfjmm", "abdfjmmm", "abdfjmmmm"]
    bad = ["", "a", "abdf", "abdfj", "abdfcbdfj", "abdfjmmc",
           "abdfjmcb", "abdfcb", "abdfcbd", "jabdfjm", "abdfjm "]
    for word in good:
        result = g.parse(word)
        assert result.accepted, "должна допускаться: «{}»".format(word)
        assert in_language(word)
    for word in bad:
        assert not g.parse(word).accepted, "не должна допускаться: «{}»".format(word)
        assert not in_language(word)

    # 4. Левосторонний вывод действительно порождает цепочку.
    for word in good:
        result = g.parse(word)
        derivation = g.left_derivation(result.output)
        assert derivation[-1][1] == word, "вывод не даёт «{}»: {}".format(
            word, derivation[-1][1])

    # 5. Перебор: все слова длины <= 5 над полным алфавитом и все слова
    #    с префиксом abdf длины <= 10 (там лежат все допустимые цепочки).
    count = 0
    for length in range(0, 6):
        count += check_parser_vs_language(
            g, ("".join(t) for t in product(g.T, repeat=length)),
            "перебор длины {}".format(length))
    for length in range(0, 7):
        count += check_parser_vs_language(
            g, ("abdf" + "".join(t) for t in product("bcdfjm", repeat=length)),
            "перебор abdf + {}".format(length))

    # 6. Ошибочные цепочки действительно дают ОШИБКУ, а не зацикливаются.
    wrong = g.parse("abdfjmj")
    assert not wrong.accepted and wrong.error is not None

    if verbose:
        print("  [OK] таблица M построена, конфликтов нет")
        print("  [OK] выборочные клетки таблицы совпадают с ожидаемыми")
        print("  [OK] допустимые цепочки допущены: {}".format(", ".join(good)))
        print("  [OK] недопустимые цепочки отвергнуты ({} шт.)".format(len(bad)))
        print("  [OK] левосторонние выводы заканчиваются исходной цепочкой")
        print("  [OK] сверено с независимой проверкой {} цепочек".format(count))
        print("  ИТОГ: ВСЕ ТЕСТЫ ПРОЙДЕНЫ")


# ---------------------------------------------------------------------------
#  Точка входа
# ---------------------------------------------------------------------------
def main():
    """Выбрать режим работы по аргументам командной строки.

    Ключи:
        --test        - только автотесты;
        --interactive - интерактивный разбор введённых цепочек.
    """
    args = sys.argv[1:]
    if args and args[0] in ("--interactive", "-i"):
        interactive()
        return
    if "--test" in args:
        run_tests(verbose=True)
        return
    demo()


if __name__ == "__main__":
    main()
