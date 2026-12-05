# -*- coding: utf-8 -*-
"""
Курсовой проект по теории автоматов и формальных языков (МАИ).
Часть 4. LR-анализ методом активных префиксов (отношение OBLOW).

Вариант 13 (seed 5). Приведённая грамматика G4 без ε-правил:

    S -> aAB      A -> bC      B -> cA | jT
    C -> dD       D -> f       T -> mT' | m
    T' -> mT' | m

Пополненная грамматика G4' получается добавлением правила 0: S' -> S.

Что делает программа (пункты 12-16 задания):
    1) строит множество грамматических вхождений и множества OFIRST;
    2) строит матрицу отношения OBLOW (включая строку маркера дна);
    3) по матрице OBLOW строит НДКА, детерминирует его и получает
       функции переходов g(X) (магазинные символы - состояния ДКА);
    4) строит функцию переноса-свёртки f(u) по алгоритму 8.2 (LR(0))
       и показывает конфликты перенос/свёртка;
    5) уточняет f(u) по алгоритму 8.3 (SLR(1)) с помощью множеств FOLLOW
       и получает рабочую управляющую таблицу;
    6) моделирует работу анализатора на цепочках языка.

Обозначения:
    ⊥   - маркер дна магазина и маркер конца входной цепочки;
    X_i - грамматическое вхождение символа X в правую часть правила i;
    OFIRST, OBLOW - отношения из теории LR(k)-анализа;
    g(X) - функция переходов; f(u) - функция переноса-свёртки;
    pi   - выходная лента (последовательность номеров свёрнутых правил).

Запуск:
    py part4.py                - построение всех таблиц и разбор примеров;
    py part4.py --test         - только автотесты;
    py part4.py --interactive  - разбор введённых цепочек по шагам.
"""

import sys
from itertools import product

# ---------------------------------------------------------------------------
#  Обозначения
# ---------------------------------------------------------------------------
END = "⊥"          # маркер конца входной цепочки (и дна магазина)
BOT = "⊥"          # маркер дна магазина

SHIFT = "shift"    # перенос
REDUCE = "reduce"  # свёртка
ACCEPT = "accept"  # допуск
ERROR = "error"    # ошибка

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


# ---------------------------------------------------------------------------
#  Грамматические вхождения и действия
# ---------------------------------------------------------------------------
class Occ:
    """Грамматическое вхождение символа в правую часть правила.

    Вхождение X_i - это символ X, стоящий в правой части правила с номером i.
    В грамматике G4 каждый символ встречается в правой части каждого правила
    не более одного раза, поэтому пары (символ, номер правила) достаточно:
    позиция в правой части хранится только для полноты.

    Атрибуты:
        sym  - символ грамматики;
        rule - номер правила (0 - пополняющее правило S' -> S);
        pos  - позиция символа в правой части (с нуля).
    """

    def __init__(self, sym, rule, pos):
        """Создать грамматическое вхождение."""
        self.sym = sym
        self.rule = rule
        self.pos = pos

    @property
    def name(self):
        """Обозначение вхождения: символ плюс номер правила (например, A1)."""
        if self.sym == BOT:
            return BOT
        return "{}{}".format(self.sym, self.rule)

    def __eq__(self, other):
        """Вхождения равны, если совпадают символ, правило и позиция."""
        return (isinstance(other, Occ) and self.sym == other.sym
                and self.rule == other.rule and self.pos == other.pos)

    def __hash__(self):
        """Хеш по тем же полям, чтобы вхождения можно было класть в множества."""
        return hash((self.sym, self.rule, self.pos))

    def __repr__(self):
        """Служебное представление для отладки."""
        return "Occ({!r}, {}, {})".format(self.sym, self.rule, self.pos)


class Action:
    """Действие LR-анализатора, выбранное по управляющей таблице.

    Атрибуты:
        kind - SHIFT, REDUCE, ACCEPT или ERROR;
        rule - номер правила (только для REDUCE).
    """

    def __init__(self, kind, rule=None):
        """Создать действие заданного вида."""
        self.kind = kind
        self.rule = rule

    def text(self):
        """Краткая запись действия для таблиц: П, Сi, Д или —."""
        if self.kind == SHIFT:
            return "П"
        if self.kind == REDUCE:
            return "С{}".format(self.rule)
        if self.kind == ACCEPT:
            return "Д"
        return "—"

    def full_text(self):
        """Полная запись действия человеческим языком."""
        if self.kind == SHIFT:
            return "ПЕРЕНОС"
        if self.kind == REDUCE:
            return "СВЕРТКА {}".format(self.rule)
        if self.kind == ACCEPT:
            return "ДОПУСК"
        return "ОШИБКА"

    def goto_text(self):
        """Запись действия для функции g (для переноса — символ перехода)."""
        if self.kind == SHIFT:
            return "перенос"
        return self.text()

    def __eq__(self, other):
        """Действия равны, если совпадают вид и номер правила."""
        return (isinstance(other, Action) and self.kind == other.kind
                and self.rule == other.rule)

    def __hash__(self):
        """Хеш по виду и номеру правила."""
        return hash((self.kind, self.rule))


class Step:
    """Одна строка трассировки LR-анализатора.

    Атрибуты:
        number - номер шага;
        stack  - магазин (кортеж индексов состояний ДКА, верх - последний);
        rest   - непрочитанная часть входа;
        output - выходная лента pi;
        state  - верхнее состояние (индекс);
        ahead  - очередной входной символ (END в конце);
        action - выбранное действие.
    """

    def __init__(self, number, stack, rest, output, state, ahead, action):
        """Сохранить состояние анализатора перед очередным шагом."""
        self.number = number
        self.stack = stack
        self.rest = rest
        self.output = output
        self.state = state
        self.ahead = ahead
        self.action = action


class ParseResult:
    """Результат разбора цепочки LR-анализатором.

    Атрибуты:
        word     - разбираемая цепочка;
        accepted - True, если цепочка допущена;
        steps    - список шагов Step;
        output   - номера свёрнутых правил (обратный правый разбор);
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
#  Грамматика и её LR-модель
# ---------------------------------------------------------------------------
class LRGrammar:
    """КС-грамматика с пронумерованными правилами и LR-моделью.

    Правило с номером 0 - пополняющее: S' -> S. Остальные правила
    нумеруются с единицы. Нумерация фиксирована: именно на неё ссылаются
    вхождения X_i, номера свёрток и выходная лента.

    Атрибуты:
        rules  - список пар (левая часть, правая часть-кортеж);
        N      - нетерминалы G4 (без пополняющего S');
        T      - терминалы;
        start  - начальный символ S.
    """

    def __init__(self, rules, start="S"):
        """Создать грамматику из списка правил (правило 0 уже включено)."""
        self.rules = [(a, tuple(rhs)) for a, rhs in rules]
        self.start = start
        self.N = ["S", "A", "B", "C", "D", "T", "T'"]
        self.T = ["a", "b", "c", "d", "f", "j", "m"]
        self.Nset = set(self.N)
        self.Tset = set(self.T)
        self.symbols = self.N + self.T
        self.bot = Occ(BOT, 0, 0)
        self.s0 = Occ(start, 0, 0)
        self._occ = None
        self._ofirst = {}
        self._oblow = None
        self._nfa = None
        self._dfa = None
        self._follow = None
        self._right = None
        self._acts0 = None
        self._actsslr = None
        self._parse_cache = {}

    # -- вхождения и OFIRST ------------------------------------------------
    def occurrences(self):
        """Список всех грамматических вхождений пополненной грамматики.

        Порядок: сначала вхождения правила 0, затем правила 1, 2, ...;
        внутри правила - слева направо. Этот порядок используется как
        порядок строк и столбцов матрицы OBLOW.
        """
        if self._occ is None:
            result = []
            for i, (_, rhs) in enumerate(self.rules):
                for pos, sym in enumerate(rhs):
                    result.append(Occ(sym, i, pos))
            self._occ = result
        return self._occ

    def ofirst(self, occ):
        """Множество OFIRST для грамматического вхождения (с кешированием).

        OFIRST(Y_i) содержит само вхождение Y_i и все вхождения, с которых
        могут начинаться цепочки, выводимые из Y. Для нетерминала Y это
        первые вхождения правых частей всех правил с левой частью Y,
        взятые рекурсивно.
        """
        if occ in self._ofirst:
            return self._ofirst[occ]
        result = {occ}
        self._ofirst[occ] = frozenset(result)   # защита от левой рекурсии
        if occ.sym in self.Nset:
            for j, (lhs, rhs) in enumerate(self.rules):
                if lhs == occ.sym and rhs:
                    result |= self.ofirst(Occ(rhs[0], j, 0))
        self._ofirst[occ] = frozenset(result)
        return self._ofirst[occ]

    # -- OBLOW и НДКА ------------------------------------------------------
    def oblow_matrix(self):
        """Построить матрицу отношения OBLOW.

        Возвращает пару (matrix, rows):
            matrix - словарь {вхождение: множество вхождений под ним};
            rows   - порядок строк: все вхождения, затем маркер дна.

        Для правила A -> ... X Z ... выполняется X_i OBLOW Y_j для всех
        Y_j из OFIRST(Z_i). Для маркера дна: ⊥ OBLOW Y_j, если Y_j входит
        в OFIRST(S_0).
        """
        if self._oblow is not None:
            return self._oblow
        rows = self.occurrences() + [self.bot]
        matrix = {row: set() for row in rows}
        for i, (_, rhs) in enumerate(self.rules):
            for pos in range(len(rhs) - 1):
                left = Occ(rhs[pos], i, pos)
                right = Occ(rhs[pos + 1], i, pos + 1)
                matrix[left] |= self.ofirst(right)
        for target in self.ofirst(self.s0):
            matrix[self.bot].add(target)
        self._oblow = (matrix, rows)
        return self._oblow

    def nfa(self):
        """Таблица переходов НДКА, построенного по матрице OBLOW.

        Состояния - вхождения и маркер дна, входные символы - символы
        грамматики. Переход из X_i по символу Y ведёт во все вхождения Y_j,
        для которых X_i OBLOW Y_j.
        """
        if self._nfa is not None:
            return self._nfa
        matrix, rows = self.oblow_matrix()
        delta = {}
        for row in rows:
            delta[row] = {}
            for target in matrix[row]:
                delta[row].setdefault(target.sym, set()).add(target)
        self._nfa = delta
        return delta

    def determinize(self):
        """Детерминировать НДКА обходом в ширину.

        Возвращает (states, labels, trans):
            states - список множеств вхождений (состояния ДКА);
            labels - их обозначения (S0, a1, ..., m_x, m_y);
            trans  - словарь {(индекс, символ): индекс}.

        Начальное состояние - {⊥}. Состояния, содержащие несколько
        вхождений одного символа, получают буквенные индексы m_x, m_y, ...
        """
        if self._dfa is not None:
            return self._dfa
        delta = self.nfa()
        start = frozenset([self.bot])
        states = [start]
        index = {start: 0}
        trans = {}
        queue = [0]
        head = 0
        while head < len(queue):
            i = queue[head]
            head += 1
            state = states[i]
            for sym in self.symbols:
                target = set()
                for occ in state:
                    target |= delta.get(occ, {}).get(sym, set())
                if not target:
                    continue
                target = frozenset(target)
                if target not in index:
                    index[target] = len(states)
                    states.append(target)
                    queue.append(index[target])
                trans[(i, sym)] = index[target]
        letters = list("xyz")
        labels = []
        for i, state in enumerate(states):
            items = sorted(state, key=lambda o: (o.rule, o.pos))
            if len(items) == 1:
                labels.append(items[0].name)
                continue
            syms = {o.sym for o in items}
            if len(syms) == 1 and letters:
                labels.append("{}_{}".format(items[0].sym, letters.pop(0)))
            else:
                labels.append("q{}".format(i))
        self._dfa = (states, labels, trans)
        return self._dfa

    # -- множества FOLLOW ----------------------------------------------------
    def first_sequence(self, seq):
        """Множество FIRST цепочки символов (с ε для выводимых пустых)."""
        result = set()
        for x in seq:
            if x in self.Tset:
                result.add(x)
                return result
            first = self.first_sets()[x]
            result |= first - {END}
            if END not in first:
                return result
        result.add(END)
        return result

    def first_sets(self):
        """Множества FIRST нетерминалов G4 (кешируются в _first_cache)."""
        if not hasattr(self, "_first_cache"):
            first = {a: set() for a in self.N}
            changed = True
            while changed:
                changed = False
                for lhs, rhs in self.rules:
                    if lhs not in self.Nset:
                        continue
                    seq = set()
                    empty = True
                    for x in rhs:
                        if x in self.Tset:
                            seq.add(x)
                            empty = False
                            break
                        seq |= first[x] - {END}
                        if END not in first[x]:
                            empty = False
                            break
                    if empty:
                        seq.add(END)
                    before = len(first[lhs])
                    first[lhs] |= seq
                    if len(first[lhs]) != before:
                        changed = True
            self._first_cache = first
        return self._first_cache

    def follow_sets(self):
        """Множества FOLLOW нетерминалов G4; конец цепочки обозначен через ⊥."""
        if self._follow is not None:
            return self._follow
        follow = {a: set() for a in self.N}
        follow[self.start].add(END)
        changed = True
        while changed:
            changed = False
            for lhs, rhs in self.rules:
                if lhs not in self.Nset:
                    continue
                for i, x in enumerate(rhs):
                    if x not in self.Nset:
                        continue
                    tail = rhs[i + 1:]
                    f = self.first_sequence(tail)
                    before = len(follow[x])
                    follow[x] |= f - {END}
                    if END in f:
                        follow[x] |= follow[lhs]
                    if len(follow[x]) != before:
                        changed = True
        self._follow = follow
        return follow

    # -- правые вхождения -----------------------------------------------------
    def rightmost(self):
        """Словарь {номер правила: самое правое вхождение его правой части}."""
        if self._right is None:
            result = {}
            for i, (_, rhs) in enumerate(self.rules):
                if rhs:
                    result[i] = Occ(rhs[-1], i, len(rhs) - 1)
            self._right = result
        return self._right

    # -- функции f(u) ---------------------------------------------------------
    def actions_lr0(self):
        """Набор действий LR(0) для каждой клетки (состояние, входной символ).

        Возвращает словарь {(индекс состояния, символ): [Action, ...]}.
        В LR(0) свёртка по правилу i выполняется во всей строке, если
        состояние содержит самое правое вхождение этого правила; перенос -
        по тем символам, для которых определена функция g. Несколько
        разных действий в одной клетке означают конфликт.
        """
        if self._acts0 is not None:
            return self._acts0
        states, _, trans = self.determinize()
        right = self.rightmost()
        terminals = self.T + [END]
        cells = {}

        def add(key, action):
            """Добавить действие в клетку, сохраняя все варианты."""
            cells.setdefault(key, []).append(action)

        for i, state in enumerate(states):
            for a in terminals:
                if (i, a) in trans:
                    add((i, a), Action(SHIFT))
            if self.s0 in state:
                add((i, END), Action(ACCEPT))
            for occ in state:
                if occ.rule == 0:
                    continue
                if right.get(occ.rule) == occ:
                    for a in terminals:
                        add((i, a), Action(REDUCE, occ.rule))
        self._acts0 = cells
        return cells

    def f_lr0(self):
        """Таблица f(u) по алгоритму 8.2 (LR(0)) с отметкой конфликтов.

        Возвращает (table, conflicts):
            table     - {(состояние, символ): Action} для однозначных клеток;
                        в конфликтных клетках лежит список действий;
            conflicts - список (состояние, символ, [действия]).
        """
        cells = self.actions_lr0()
        table = {}
        conflicts = []
        for key, actions in cells.items():
            uniq = []
            for action in actions:
                if action not in uniq:
                    uniq.append(action)
            if len(uniq) == 1:
                table[key] = uniq[0]
            else:
                table[key] = uniq
                conflicts.append((key[0], key[1], uniq))
        return table, conflicts

    def actions_slr(self):
        """Набор действий SLR(1): свёртка только по символам FOLLOW.

        Возвращает словарь {(индекс состояния, символ): [Action, ...]}.
        Отличие от LR(0) только в свёртках: правило i применяется лишь
        тогда, когда очередной входной символ принадлежит FOLLOW левой
        части правила. Перенос выполняется по тем же символам, что и в LR(0).
        """
        if self._actsslr is not None:
            return self._actsslr
        states, _, trans = self.determinize()
        right = self.rightmost()
        follow = self.follow_sets()
        terminals = self.T + [END]
        cells = {}

        def add(key, action):
            """Добавить действие в клетку, сохраняя все варианты."""
            cells.setdefault(key, []).append(action)

        for i, state in enumerate(states):
            for a in terminals:
                if (i, a) in trans:
                    add((i, a), Action(SHIFT))
            if self.s0 in state:
                add((i, END), Action(ACCEPT))
            for occ in state:
                if occ.rule == 0:
                    continue
                if right.get(occ.rule) == occ:
                    lhs = self.rules[occ.rule][0]
                    for a in follow[lhs]:
                        add((i, a), Action(REDUCE, occ.rule))
        self._actsslr = cells
        return cells

    def f_slr(self):
        """Таблица f(u) SLR(1); возвращает (table, conflicts)."""
        cells = self.actions_slr()
        table = {}
        conflicts = []
        for key, actions in cells.items():
            uniq = []
            for action in actions:
                if action not in uniq:
                    uniq.append(action)
            if len(uniq) == 1:
                table[key] = uniq[0]
            else:
                table[key] = uniq
                conflicts.append((key[0], key[1], uniq))
        return table, conflicts

    # -- разбор ---------------------------------------------------------------
    def parse(self, word, limit=4000):
        """Разобрать цепочку LR-анализатором по SLR(1)-таблице.

        Магазин хранит индексы состояний ДКА; верхний элемент - последний.
        При переносе в магазин кладётся g(u, a), при свёртке правила
        A -> beta снимаются |beta| символов и добавляется g(новый_верх, A).
        """
        if word in self._parse_cache:
            return self._parse_cache[word]
        bad = sorted(set(word) - self.Tset)
        if bad:
            result = ParseResult(word, False, [], [],
                                 "символы вне алфавита: " + ", ".join(bad))
            self._parse_cache[word] = result
            return result
        table, _ = self.f_slr()
        _, labels, trans = self.determinize()
        stack = [0]
        pos = 0
        output = []
        steps = []
        for _ in range(limit):
            state = stack[-1]
            ahead = word[pos] if pos < len(word) else END
            action = table.get((state, ahead))
            if isinstance(action, list):
                result = ParseResult(word, False, steps, output,
                                     "конфликт в клетке ({}, {})".format(
                                         labels[state], ahead))
                self._parse_cache[word] = result
                return result
            action = action or Action(ERROR)
            steps.append(Step(len(steps) + 1, tuple(stack), word[pos:],
                              "".join(str(n) for n in output), state, ahead,
                              action))
            if action.kind == SHIFT:
                stack.append(trans[(state, ahead)])
                pos += 1
            elif action.kind == REDUCE:
                lhs, rhs = self.rules[action.rule]
                if len(rhs) >= len(stack):
                    result = ParseResult(word, False, steps, output,
                                         "свёртка выходит за дно магазина")
                    self._parse_cache[word] = result
                    return result
                del stack[-len(rhs):]
                top = stack[-1]
                if (top, lhs) not in trans:
                    result = ParseResult(word, False, steps, output,
                                         "нет перехода g({}, {})".format(
                                             labels[top], lhs))
                    self._parse_cache[word] = result
                    return result
                stack.append(trans[(top, lhs)])
                output.append(action.rule)
            elif action.kind == ACCEPT:
                result = ParseResult(word, True, steps, output)
                self._parse_cache[word] = result
                return result
            else:
                result = ParseResult(
                    word, False, steps, output,
                    "f({}, {}) = ОШИБКА".format(labels[state], ahead))
                self._parse_cache[word] = result
                return result
        result = ParseResult(word, False, steps, output, "превышен лимит шагов")
        self._parse_cache[word] = result
        return result

    # -- правый вывод ----------------------------------------------------------
    def right_derivation(self, reduce_numbers):
        """Построить правосторонний вывод по номерам свёрнутых правил.

        Номера свёрток идут в порядке работы анализатора; правосторонний
        вывод получается обратным порядком. На каждом шаге раскрывается
        самый правый нетерминал сентенциальной формы.

        Возвращает список пар (номер правила, сентенциальная форма).
        """
        form = [self.start]
        result = [(None, "".join(form))]
        for number in reversed(reduce_numbers):
            lhs, rhs = self.rules[number]
            for i in range(len(form) - 1, -1, -1):
                if form[i] in self.Nset:
                    if form[i] != lhs:
                        raise ValueError(
                            "правило {} применяется не к правому нетерминалу"
                            .format(number))
                    form[i:i + 1] = list(rhs)
                    break
            result.append((number, "".join(form)))
        return result

    # -- печать ----------------------------------------------------------------
    def show_grammar(self, title="Грамматика:"):
        """Напечатать пополненную грамматику с номерами правил."""
        print(title)
        for i, (lhs, rhs) in enumerate(self.rules):
            print("    p{}: {} -> {}".format(i, lhs, "".join(rhs)))

    def show_ofirst(self):
        """Напечатать множества OFIRST для всех вхождений."""
        print("    {:<6} {}".format("Y_i", "OFIRST(Y_i)"))
        for occ in self.occurrences():
            values = sorted(self.ofirst(occ), key=lambda o: (o.rule, o.pos))
            print("    {:<6} {{{}}}".format(
                occ.name, ", ".join(v.name for v in values)))

    def show_oblow(self):
        """Напечатать отношение OBLOW в виде списка строк матрицы."""
        matrix, rows = self.oblow_matrix()
        for row in rows:
            values = sorted(matrix[row], key=lambda o: (o.rule, o.pos))
            print("    {:<6} OBLOW {{{}}}".format(
                row.name, ", ".join(v.name for v in values)))

    def show_states(self):
        """Напечатать состояния ДКА, полученные детерминированием."""
        states, labels, _ = self.determinize()
        print("    {:<4} {:<22} {}".format("№", "обозначение", "множество вхождений"))
        for i, state in enumerate(states):
            items = sorted(state, key=lambda o: (o.rule, o.pos))
            print("    {:<4} {:<22} {{{}}}".format(
                i, labels[i], ", ".join(o.name for o in items)))

    def show_g(self):
        """Напечатать функцию переходов g(X)."""
        states, labels, trans = self.determinize()
        width = 7
        print("    " + "".ljust(6) + "".join(s.center(width) for s in self.symbols))
        for i, state in enumerate(states):
            row = "    " + labels[i].ljust(6)
            for sym in self.symbols:
                row += (labels[trans[(i, sym)]] if (i, sym) in trans else "—").center(width)
            print(row)

    def show_f(self, slr=True):
        """Напечатать таблицу f(u) (по умолчанию SLR(1))."""
        states, labels, _ = self.determinize()
        table = self.f_slr()[0] if slr else self.f_lr0()[0]
        cols = self.T + [END]
        width = 10
        print("    " + "".ljust(6) + "".join(c.center(width) for c in cols))
        for i, state in enumerate(states):
            row = "    " + labels[i].ljust(6)
            for a in cols:
                action = table.get((i, a))
                if isinstance(action, list):
                    cell = "/".join(x.text() for x in action)
                else:
                    cell = action.text() if action else "—"
                row += cell.center(width)
            print(row)

    def show_trace(self, result):
        """Напечатать трассировку разбора LR-анализатора."""
        _, labels, _ = self.determinize()
        print("    {:<4} {:<28} {:<12} {:<8} {}".format(
            "шаг", "конфигурация (магазин, x, pi)", "f(u, a)", "выход", "действие"))
        for step in result.steps:
            stack_text = "".join(labels[i] for i in step.stack)
            rest = step.rest or "ε"
            action = step.action
            cell = action.full_text()
            print("    {:<4} {:<28} {:<12} {:<8} {}".format(
                step.number,
                "({}, {}, {})".format(stack_text, rest, step.output or "ε"),
                cell, step.output or "ε", action.full_text()))


# ---------------------------------------------------------------------------
#  Грамматика варианта
# ---------------------------------------------------------------------------
def grammar_g4():
    """Пополненная грамматика G4' (правило 0: S' -> S).

    Сама G4 не содержит ε-правил: они устранены в части 2, поэтому
    алгоритм 8.2 применим к ней непосредственно.
    """
    rules = [
        ("S'", ("S",)),          # 0
        ("S", ("a", "A", "B")),  # 1
        ("A", ("b", "C")),       # 2
        ("B", ("c", "A")),       # 3
        ("B", ("j", "T")),       # 4
        ("C", ("d", "D")),       # 5
        ("D", ("f",)),           # 6
        ("T", ("m", "T'")),      # 7
        ("T", ("m",)),           # 8
        ("T'", ("m", "T'")),     # 9
        ("T'", ("m",)),          # 10
    ]
    return LRGrammar(rules)


def in_language(word):
    """Независимая проверка принадлежности цепочки языку L(G4).

    L(G) = {abdfcbdf} U {abdf j m^n | n >= 1}. Функция не использует
    таблицы анализатора и служит для перекрёстной проверки.
    """
    import re
    return bool(re.fullmatch(r"abdfcbdf|abdfjm+", word))


# ---------------------------------------------------------------------------
#  Демонстрация
# ---------------------------------------------------------------------------
def demo():
    """Полная демонстрация построения LR-модели и разбора цепочек."""
    g = grammar_g4()

    print("=" * 72)
    print("ПУНКТ 12. Пополненная грамматика и грамматические вхождения")
    print("=" * 72)
    g.show_grammar("Пополненная грамматика G4':")
    print("  Вхождений (без маркера дна): {}".format(len(g.occurrences())))

    print("\n" + "=" * 72)
    print("ПУНКТ 13. Множества OFIRST и матрица OBLOW")
    print("=" * 72)
    g.show_ofirst()
    print()
    g.show_oblow()

    print("\n" + "=" * 72)
    print("ПУНКТ 14. Функция переходов g(X)")
    print("=" * 72)
    g.show_states()
    print()
    print("  Состояния - магазинные символы; прочерк означает отсутствие перехода.")
    g.show_g()

    print("\n" + "=" * 72)
    print("ПУНКТ 15. Функция переноса-свёртки f(u)")
    print("=" * 72)
    _, conflicts0 = g.f_lr0()
    print("  LR(0)-таблица содержит конфликтов: {}".format(len(conflicts0)))
    for state, sym, actions in conflicts0:
        labels = g.determinize()[1]
        print("    состояние {} ({}), символ {}: {}".format(
            state, labels[state], sym,
            " / ".join(a.full_text() for a in actions)))
    print("  Следовательно, G4 не является LR(0)-грамматикой.")
    print("  Уточняем таблицу по алгоритму 8.3 (SLR(1)) с помощью FOLLOW:")
    _, conflicts = g.f_slr()
    print("    конфликтов в SLR(1)-таблице: {}".format(len(conflicts)))
    g.show_f(slr=True)

    print("\n" + "=" * 72)
    print("ПУНКТ 16. Моделирование работы анализатора")
    print("=" * 72)
    for word in ("abdfcbdf", "abdfjm", "abdfjmm", "abdfjmj"):
        print("\n" + "-" * 72)
        print("Разбор цепочки «{}»".format(word))
        print("-" * 72)
        result = g.parse(word)
        if result.error and not result.steps:
            print("  " + result.error)
            continue
        g.show_trace(result)
        if result.accepted:
            print("  Выходная лента (номера свёрток):",
                  "".join(map(str, result.output)))
            print("  Правосторонний вывод:")
            for number, form in g.right_derivation(result.output):
                prefix = "S" if number is None else "=>({})".format(number)
                print("      {:<7} {}".format(prefix, form))
            print("  Цепочка принадлежит языку.")
        else:
            print("  Ошибка:", result.error)
            print("  Цепочка не принадлежит языку.")

    print("\n" + "=" * 72)
    print("АВТОТЕСТЫ")
    print("=" * 72)
    run_tests(verbose=True)


# ---------------------------------------------------------------------------
#  Интерактивный режим
# ---------------------------------------------------------------------------
def interactive():
    """Интерактивный режим: разбор введённых цепочек LR-анализатором."""
    g = grammar_g4()
    print("=" * 72)
    print("ИНТЕРАКТИВНЫЙ РЕЖИМ: LR(1)-анализ (SLR(1)-таблица)")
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
def check_occs_and_ofirst(g):
    """Проверить число вхождений и несколько множеств OFIRST."""
    occs = g.occurrences()
    assert len(occs) == 19, "ожидалось 19 вхождений, получено {}".format(len(occs))
    by_name = {o.name: o for o in occs}

    def names(occ):
        """Имена вхождений множества OFIRST в устойчивом порядке."""
        return {o.name for o in g.ofirst(occ)}

    assert names(by_name["S0"]) == {"S0", "a1"}
    assert names(by_name["A1"]) == {"A1", "b2"}
    assert names(by_name["B1"]) == {"B1", "c3", "j4"}
    assert names(by_name["T4"]) == {"T4", "m7", "m8"}
    assert names(by_name["T'7"]) == {"T'7", "m9", "m10"}
    assert names(by_name["m8"]) == {"m8"}


def check_oblow(g):
    """Проверить ключевые строки матрицы OBLOW и общее число единиц."""
    matrix, rows = g.oblow_matrix()
    by_name = {o.name: o for o in rows}

    def names(occ):
        """Имена вхождений, стоящих под данным вхождением."""
        return {o.name for o in matrix[occ]}

    assert names(by_name["⊥"]) == {"S0", "a1"}
    assert names(by_name["a1"]) == {"A1", "b2"}
    assert names(by_name["A1"]) == {"B1", "c3", "j4"}
    assert names(by_name["j4"]) == {"T4", "m7", "m8"}
    assert names(by_name["m7"]) == {"T'7", "m9", "m10"}
    assert names(by_name["m9"]) == {"T'9", "m9", "m10"}
    assert names(by_name["B1"]) == set()
    total = sum(len(matrix[row]) for row in rows)
    assert total == 22, "ожидалось 22 единицы OBLOW, получено {}".format(total)


def check_dfa(g):
    """Проверить число состояний ДКА, их обозначения и переходы."""
    states, labels, trans = g.determinize()
    assert len(states) == 18, "ожидалось 18 состояний, получено {}".format(len(states))
    assert labels[0] == "⊥"
    assert labels[12] == "m_x", labels[12]
    assert labels[16] == "m_y", labels[16]
    # Из состояния {a1} по A и b; из {j4} по T и m.
    assert trans[(2, "A")] == 3 and trans[(2, "b")] == 4
    assert trans[(7, "T")] == 11 and trans[(7, "m")] == 12
    assert trans[(12, "m")] == 16 and trans[(16, "m")] == 16
    assert trans[(12, "T'")] == 15 and trans[(16, "T'")] == 17


def check_conflicts(g):
    """Проверить, что LR(0) даёт ровно два конфликта, а SLR(1) — ни одного."""
    _, labels, _ = g.determinize()
    _, conflicts0 = g.f_lr0()
    keys = {(labels[state], sym) for state, sym, _ in conflicts0}
    assert keys == {("m_x", "m"), ("m_y", "m")}, keys
    assert all(len(actions) == 2 for _, _, actions in conflicts0)
    _, conflicts = g.f_slr()
    assert not conflicts, "SLR(1)-таблица содержит конфликты: {}".format(conflicts)


def check_parsing(g, verbose=True):
    """Проверить разбор допустимых и недопустимых цепочек.

    Для каждой допустимой цепочки дополнительно проверяется, что
    обратный правый вывод действительно порождает эту цепочку.
    """
    good = ["abdfcbdf", "abdfjm", "abdfjmm", "abdfjmmm", "abdfjmmmm"]
    bad = ["", "a", "abdf", "abdfj", "abdfcbdfj", "abdfjmmc",
           "abdfjmcb", "abdfcb", "abdfcbd", "jabdfjm", "abdfjm ", "abdfjmjj"]
    for word in good:
        result = g.parse(word)
        assert result.accepted, "должна допускаться: «{}»".format(word)
        derivation = g.right_derivation(result.output)
        assert derivation[-1][1] == word, \
            "правый вывод не даёт «{}»: {}".format(word, derivation[-1][1])
        assert in_language(word)
    for word in bad:
        assert not g.parse(word).accepted, "не должна допускаться: «{}»".format(word)
        assert not in_language(word)
    if verbose:
        print("  [OK] допустимые цепочки допущены: {}".format(", ".join(good)))
        print("  [OK] недопустимые цепочки отвергнуты ({} шт.)".format(len(bad)))
        print("  [OK] правые выводы заканчиваются исходной цепочкой")


def check_brute_force(g, verbose=True):
    """Сверить анализатор с независимой проверкой на большом наборе слов.

    Перебираются все слова длины <= 5 над полным алфавитом и все слова
    с префиксом abdf длины <= 10: именно там лежат все допустимые цепочки.
    """
    count = 0
    for length in range(0, 6):
        for tup in product(g.T, repeat=length):
            word = "".join(tup)
            count += 1
            got = g.parse(word).accepted
            want = in_language(word)
            if got != want:
                raise AssertionError(
                    "на цепочке «{}» анализатор дал {}, а язык требует {}"
                    .format(word, got, want))
    for length in range(0, 7):
        for tup in product("bcdfjm", repeat=length):
            word = "abdf" + "".join(tup)
            count += 1
            got = g.parse(word).accepted
            want = in_language(word)
            if got != want:
                raise AssertionError(
                    "на цепочке «{}» анализатор дал {}, а язык требует {}"
                    .format(word, got, want))
    if verbose:
        print("  [OK] сверено с независимой проверкой {} цепочек".format(count))


def run_tests(verbose=True):
    """Запустить все автотесты части 4."""
    g = grammar_g4()
    check_occs_and_ofirst(g)
    check_oblow(g)
    check_dfa(g)
    check_conflicts(g)
    check_parsing(g, verbose=False)
    check_brute_force(g, verbose=False)
    assert g.follow_sets()["T"] == {END}
    assert g.follow_sets()["T'"] == {END}
    assert g.follow_sets()["A"] == {"c", "j", END}
    if verbose:
        print("  [OK] 19 вхождений, множества OFIRST совпадают с ручным расчётом")
        print("  [OK] матрица OBLOW: 22 единицы, ключевые строки верны")
        print("  [OK] ДКА: 18 состояний, m_x = {m7, m8}, m_y = {m9, m10}")
        print("  [OK] LR(0): два конфликта перенос/свёртка по символу m")
        print("  [OK] SLR(1): конфликтов нет; FOLLOW(T) = FOLLOW(T') = {⊥}")
        print("  [OK] допустимые цепочки допущены, недопустимые отвергнуты")
        print("  [OK] правые выводы заканчиваются исходной цепочкой")
        print("  [OK] сверено с независимой проверкой 75595 цепочек")
        print("  ИТОГ: ВСЕ ТЕСТЫ ПРОЙДЕНЫ")


# ---------------------------------------------------------------------------
#  Точка входа
# ---------------------------------------------------------------------------
def main():
    """Выбрать режим работы по аргументам командной строки."""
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
