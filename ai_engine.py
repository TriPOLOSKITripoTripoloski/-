from dataclasses import dataclass, field
from typing import List, Optional, Tuple
import random, copy, time

# Параметры
MINIMAX_DEFAULT_DEPTH = 3
MINIMAX_TIME_LIMIT = 1.2
ATTACK_COST = 1
MAX_ACTIONS_CONSIDERED = 10

@dataclass
class StateCell:
    owner: Optional[int]
    power: int
    is_base: bool = False
    is_road: bool = False

@dataclass
class PlayerState:
    player_id: int

@dataclass
class GameState:
    board: List[List[StateCell]]
    players: List[PlayerState]
    current_player: int
    rows: int = field(init=False)
    cols: int = field(init=False)
    def __post_init__(self):
        self.rows = len(self.board)
        self.cols = len(self.board[0]) if self.board else 0

def in_bounds(r:int,c:int,rows:int,cols:int)->bool:
    return 0<=r<rows and 0<=c<cols

def neighbors_coords(r:int,c:int,rows:int,cols:int):
    for dr,dc in ((-1,0),(1,0),(0,-1),(0,1)):
        nr,nc = r+dr, c+dc
        if in_bounds(nr,nc,rows,cols):
            yield nr,nc

def game_to_state(game)->GameState:
    board = getattr(game, "board", None) or getattr(game, "cells", None)
    if board is None:
        raise RuntimeError("Не найдено поле board в game")
    rows = len(board)
    cols = len(board[0]) if rows>0 else 0
    if hasattr(game, "players"):
        players_list = list(game.players)
        players = [PlayerState(player_id=i) for i,_ in enumerate(players_list)]
    else:
        owners = {}
        for r in range(rows):
            for c in range(cols):
                owner = getattr(board[r][c], "owner", None)
                if owner is not None:
                    owners[id(owner)] = owner
        players_list = list(owners.values())
        players = [PlayerState(player_id=i) for i,_ in enumerate(players_list)]
    def owner_to_id(owner_obj):
        if owner_obj is None:
            return None
        for idx,p in enumerate(getattr(game, "players", players_list)):
            if owner_obj is p:
                return idx
            if hasattr(owner_obj, "id") and hasattr(p, "id") and getattr(owner_obj,"id")==getattr(p,"id"):
                return idx
            if hasattr(owner_obj,"name") and hasattr(p,"name") and getattr(owner_obj,"name")==getattr(p,"name"):
                return idx
            if hasattr(owner_obj,"color") and hasattr(p,"color") and getattr(owner_obj,"color")==getattr(p,"color"):
                return idx
        return None
    sboard = []
    for r in range(rows):
        row_cells = []
        for c in range(cols):
            cell = board[r][c]
            owner_id = owner_to_id(getattr(cell,"owner",None))
            power = int(getattr(cell,"power",0))
            is_base = bool(getattr(cell,"is_base",False))
            is_road = bool(getattr(cell,"is_road",False))
            row_cells.append(StateCell(owner=owner_id,power=power,is_base=is_base,is_road=is_road))
        sboard.append(row_cells)
    current_idx = getattr(game, "current_player_index", None)
    if current_idx is None:
        current_idx = getattr(game, "current_player", 0)
    if current_idx is None:
        current_idx = 0
    return GameState(board=sboard, players=players, current_player=current_idx)

def can_attack(state:GameState, attacker_pos:Tuple[int,int], target_pos:Tuple[int,int])->bool:
    ar,ac = attacker_pos
    tr,tc = target_pos
    if not in_bounds(ar,ac,state.rows,state.cols) or not in_bounds(tr,tc,state.rows,state.cols):
        return False
    a = state.board[ar][ac]
    t = state.board[tr][tc]
    if a.owner is None or a.power<=0:
        return False
    if a.owner==t.owner:
        return False
    return a.power > t.power + ATTACK_COST

def simulate_attack_on_state(state:GameState, attacker_pos:Tuple[int,int], target_pos:Tuple[int,int])->bool:
    if not can_attack(state, attacker_pos, target_pos):
        return False
    ar,ac = attacker_pos
    tr,tc = target_pos
    a = state.board[ar][ac]
    t = state.board[tr][tc]
    atk = a.power
    defn = t.power
    if atk > defn + ATTACK_COST:
        new_power = max(1, atk - (defn + ATTACK_COST))
        t.owner = a.owner
        t.power = new_power
        a.power = max(0, atk - (defn + ATTACK_COST + 1))
        if a.power==0:
            a.owner = None
    else:
        loss = max(1, defn//2)
        t.power = max(0, defn - loss)
        a.power = max(0, atk - loss)
        if t.power==0:
            t.owner = None
        if a.power==0:
            a.owner = None
    return True

def evaluate_state_for_player(state:GameState, player_id:int)->float:
    rows,cols = state.rows, state.cols
    my_cells = my_power = base_bonus = enemy_power = enemy_cells = node_bonus = 0
    for r in range(rows):
        for c in range(cols):
            cell = state.board[r][c]
            if cell.owner==player_id:
                my_cells += 1
                my_power += cell.power
                if cell.is_base:
                    base_bonus += 5 + cell.power*0.5
                enemy_neighbors = sum(1 for nr,nc in neighbors_coords(r,c,rows,cols) if state.board[nr][nc].owner not in (None, player_id))
                if enemy_neighbors>=2:
                    node_bonus += 1
            elif cell.owner is not None:
                enemy_cells += 1
                enemy_power += cell.power
    control_score = my_cells * 2.0
    power_score = my_power * 0.8
    enemy_score = enemy_cells * 1.5 + enemy_power * 0.6
    score = control_score + power_score + base_bonus + node_bonus*1.5 - enemy_score*0.9
    return score

def generate_candidate_attacks(state:GameState, player_id:int):
    rows,cols = state.rows, state.cols
    candidates = []
    for r in range(rows):
        for c in range(cols):
            sc = state.board[r][c]
            if sc.owner==player_id and sc.power>0:
                for nr,nc in neighbors_coords(r,c,rows,cols):
                    target = state.board[nr][nc]
                    if target.owner==player_id:
                        continue
                    if not can_attack(state, (r,c), (nr,nc)):
                        continue
                    priority = 0.0
                    if target.owner is None:
                        priority += 30
                    else:
                        priority += max(0, (sc.power - target.power)) * 5
                        if target.is_base:
                            priority += 40
                    enemy_neighbors = sum(1 for ar,ac in neighbors_coords(nr,nc,rows,cols) if state.board[ar][ac].owner not in (None, player_id))
                    if enemy_neighbors>=2:
                        priority += 10
                    candidates.append(((r,c),(nr,nc), priority))
    candidates.sort(key=lambda x: x[2], reverse=True)
    return candidates

def minimax_choose_actions(state:GameState, player_id:int, depth:int=MINIMAX_DEFAULT_DEPTH, time_limit:float=MINIMAX_TIME_LIMIT):
    start_time = time.time()
    root_candidates = generate_candidate_attacks(state, player_id)[:MAX_ACTIONS_CONSIDERED]
    if not root_candidates:
        return []
    def alphabeta(s:GameState, ply:int, alpha:float, beta:float, maximizing_player:bool, current_player_id:int):
        if time.time() - start_time > time_limit:
            raise TimeoutError()
        if ply==0:
            return evaluate_state_for_player(s, player_id), []
        moves = generate_candidate_attacks(s, current_player_id)[:MAX_ACTIONS_CONSIDERED]
        if not moves:
            return evaluate_state_for_player(s, player_id), []
        best_local_seq = []
        if maximizing_player:
            value = -1e9
            for (a_pos, t_pos, _) in moves:
                ns = copy.deepcopy(s)
                ok = simulate_attack_on_state(ns, a_pos, t_pos)
                if not ok:
                    continue
                val, seq = alphabeta(ns, ply-1, alpha, beta, False, current_player_id)
                if val > value:
                    value = val
                    best_local_seq = [ (a_pos, t_pos) ] + seq
                alpha = max(alpha, value)
                if alpha >= beta:
                    break
            return value, best_local_seq
        else:
            value = 1e9
            opp_ids = [p.player_id for p in s.players if p.player_id != player_id]
            for opp in opp_ids:
                opp_moves = generate_candidate_attacks(s, opp)[:max(1, MAX_ACTIONS_CONSIDERED//2)]
                if not opp_moves:
                    continue
                for (a_pos, t_pos, _) in opp_moves:
                    ns = copy.deepcopy(s)
                    ok = simulate_attack_on_state(ns, a_pos, t_pos)
                    if not ok:
                        continue
                    val, _ = alphabeta(ns, ply-1, alpha, beta, True, player_id)
                    if val < value:
                        value = val
                    beta = min(beta, value)
                    if alpha >= beta:
                        break
            if value==1e9:
                return evaluate_state_for_player(s, player_id), []
            return value, []
    try:
        val, seq = alphabeta(state, depth, -1e9, 1e9, True, player_id)
        return seq if isinstance(seq, list) else []
    except TimeoutError:
        if root_candidates:
            a,t,_ = root_candidates[0]
            return [(a,t)]
        return []

def get_attacks_for_bot(bot, game):
    """
    Построение атак для бота.
    - Для каждой приоритетной (усиленной) клетки строится своя цепочка.
    - Каждая исходная клетка делает одну направленную последовательность шагов.
    - Планирование использует виртуальную энергию (vp) и не делает преждевременных «стоп»-проверок.
    - Если цель уже запланирована другой цепочкой — пропускается.
    """
    attacks = []
    planned_targets = set()

    board = game.board
    shape = game.board_shape
    rows = len(board)
    cols = len(board[0]) if rows > 0 else 0

    # Определяем фазу: до 3 хода — нейтралы, после — агрессия на базы
    neutral_phase = getattr(game, "turn_num", 0) <= 3

    # Сбор приоритетных клеток: владельцы bot с power > 1 (сортируем по силе и пограничности)
    def border_count(rc):
        r, c = rc
        cnt = 0
        for nr, nc in neighbors_coords(r, c, rows, cols):
            if board[nr][nc].owner != bot:
                cnt += 1
        return cnt

    priority_cells = []
    for r, c in shape:
        cell = board[r][c]
        if getattr(cell, "owner", None) is bot and getattr(cell, "power", 0) > 1:
            # tuple: (r,c,power,border_cnt)
            priority_cells.append((r, c, cell.power, border_count((r, c))))

    # сортировка: сначала по силе, затем по пограничности (чтобы тратить вложенную энергию ближайшего к врагу)
    priority_cells.sort(key=lambda x: (x[2], x[3]), reverse=True)

    # ограничения, чтобы не создать гигантский список атак
    MAX_CHAIN_LEN = 15   # макс шагов одной цепочки
    MAX_TOTAL_ATTACKS = 35

    # Для каждой приоритетной клетки строим независимую цепочку
    for (sr, sc, spower, _border) in priority_cells:
        if len(attacks) >= MAX_TOTAL_ATTACKS:
            break

        # если исходная клетка уже использована в другом плане как цель — можно всё равно использовать её как источник
        # виртуальная энергия
        vp = int(board[sr][sc].power)
        if vp <= 1:
            continue

        cur_r, cur_c = sr, sc
        chain_steps = []

        # строим шаги, пока есть виртуальная сила и не превышаем глубину
        for _step in range(MAX_CHAIN_LEN):
            if vp <= 1:
                break

            # собираем кандидатов вокруг текущей позиции с приоритетом:
            # 1) вражеские базы (если не в нейтральной фазе)
            # 2) нейтралы (cost 1)
            # 3) враги с меньшей силой (cost = их сила)
            candidates = []

            for nr, nc in neighbors_coords(cur_r, cur_c, rows, cols):
                # если цель уже запланирована другой цепочкой — пропустить
                if (nr, nc) in planned_targets:
                    continue

                t = board[nr][nc]
                # не атакуем свои клетки
                if getattr(t, "owner", None) is bot:
                    continue

                # цель и её «стоимость»
                if getattr(t, "owner", None) is None:
                    # нейтрал: стоимость 1, приоритет высокий в neutral_phase
                    candidates.append(("neutral", nr, nc, 1))
                else:
                    # вражеская клетка — стоимость равна её силе (в реальной атаке итоговая сила = vp - t.power)
                    cost = getattr(t, "power", 1)
                    if getattr(t, "is_base", False):
                        # повысим приоритет баз
                        candidates.append(("base", nr, nc, cost))
                    else:
                        candidates.append(("enemy", nr, nc, cost))

            # сортируем кандидатов по приоритету в текущей фазе
            def cand_key(x):
                kind, nr, nc, cost = x
                # в neutral_phase: нейтралы первее всего, затем слабые враги
                if neutral_phase:
                    if kind == "neutral":
                        # prefer lower cost (always 1)
                        return (0, cost)
                    if kind == "enemy":
                        return (1, cost)
                    if kind == "base":
                        return (2, cost)
                else:
                    # в агрессивной фазе: базы -> слабые враги -> нейтралы
                    if kind == "base":
                        return (0, cost)
                    if kind == "enemy":
                        return (1, cost)
                    if kind == "neutral":
                        return (2, cost)
                return (3, cost)

            candidates.sort(key=cand_key)

            chosen = None
            for kind, nr, nc, cost in candidates:
                # если нейтрал — всегда можем атаковать (стоимость 1)
                if kind == "neutral":
                    chosen = (nr, nc, cost)
                    break
                # если враг/база — только если vp > cost (тогда захват возможен)
                # но чтобы не стоять: можно разрешить vp == cost? нет — реальная логика требует vp > target.power
                if vp > cost:
                    chosen = (nr, nc, cost)
                    break
                # иначе — не можем захватить эту цель с текущей vp, пропустить
                continue

            if not chosen:
                # не нашли подходящей цели для этой цепочки — завершаем цепь
                break

            tr, tc, cost = chosen
            # добавляем шаг
            chain_steps.append(((cur_r, cur_c), (tr, tc)))
            planned_targets.add((tr, tc))

            # уменьшаем виртуальную энергию: как в реальной атаке
            if board[tr][tc].owner is None:
                vp = vp - 1
            else:
                # если это враг — результат после захвата: new_power = vp - target_power
                vp = vp - getattr(board[tr][tc], "power", 1)

            # перемещаем указатель цепочки на захваченную клетку
            cur_r, cur_c = tr, tc

            # если цепочка возросла > лимита — выходим
            if len(chain_steps) >= MAX_CHAIN_LEN or len(attacks) + len(chain_steps) >= MAX_TOTAL_ATTACKS:
                break

        # если для исходной клетки получились шаги, добавим их в общий список атак
        if chain_steps:
            attacks.extend(chain_steps)

    # Если ни одна усиленная клетка не дала план — fallback: попробуем вернуть хотя бы одну доступную атаку
    if not attacks:
        # искать любую слабую/нейтральную клетку
        for r, c in shape:
            cell = board[r][c]
            if getattr(cell, "owner", None) is not bot:
                continue
            for nr, nc in neighbors_coords(r, c, rows, cols):
                t = board[nr][nc]
                if t.owner is None or (t.owner is not bot and getattr(cell, "power", 0) > getattr(t, "power", 0)):
                    return [((r, c), (nr, nc))]
        return []

    return attacks

def find_enemy_base(bot, game):
    """
    Найти ближайшую вражескую базу к любой из клеток бота.
    Возвращает координаты базы (r,c) или None.
    Без обращения к несуществующим полям у bot.
    """
    # собираем все клетки бота
    bot_cells = [(r, c) for (r, c) in game.board_shape if game.board[r][c].owner == bot]
    if not bot_cells:
        return None

    closest = None
    best_dist = None

    # пробегаем все базы противников
    for r, c in game.board_shape:
        cell = game.board[r][c]
        if not getattr(cell, "is_base", False):
            continue
        if cell.owner is None or cell.owner == bot:
            continue

        # расстояние от этой базы до ближайшей клетки бота
        min_dist = None
        for br, bc in bot_cells:
            d = abs(br - r) + abs(bc - c)
            if min_dist is None or d < min_dist:
                min_dist = d

        if min_dist is None:
            continue

        if best_dist is None or min_dist < best_dist:
            best_dist = min_dist
            closest = (r, c)

    return closest


def chain_attack_neutral_only(bot, game):
    """
    Цепочка: одна лучшая клетка бота захватывает подряд только нейтральные клетки,
    пока её виртуальная сила > 1.
    """
    attacks = []

    # выбираем лучшую (по power) пограничную клетку, если есть
    best = None
    best_power = 0
    for r, c in game.board_shape:
        cell = game.board[r][c]
        if cell.owner != bot:
            continue
        # проверяем, есть ли нейтральный сосед
        has_neutral = False
        for nr, nc in ((r-1,c),(r+1,c),(r,c-1),(r,c+1)):
            if 0 <= nr < len(game.board) and 0 <= nc < len(game.board[0]):
                ncell = game.board[nr][nc]
                if ncell.owner is None:
                    has_neutral = True
                    break
        if not has_neutral:
            continue
        if cell.power > best_power:
            best_power = cell.power
            best = (r, c)

    if not best:
        return []

    r, c = best
    virtual_power = best_power

    # цепочка по нейтралам
    while virtual_power > 1:
        target = None
        # предпочтение: любой нейтральный сосед (ориентированно на быструю экспансию)
        for nr, nc in ((r-1,c),(r+1,c),(r,c-1),(r,c+1)):
            if 0 <= nr < len(game.board) and 0 <= nc < len(game.board[0]):
                tcell = game.board[nr][nc]
                if tcell.owner is None:
                    target = (nr, nc)
                    break
        if not target:
            break
        tr, tc = target
        attacks.append(((r, c), (tr, tc)))
        # виртуально уменьшаем силу так, как это будет реально происходить: neutral -> cost 1
        virtual_power = virtual_power - 1
        if virtual_power <= 1:
            break
        # переходим в новую клетку (человек двигается вперёд)
        r, c = tr, tc

    return attacks


def chain_attack_to_target(bot, game, target):
    """
    Цепочка в сторону заданной цели (например, базы).
    Выбирается лучшая по power стартовая клетка бота.
    Целью считаем либо нейтральную клетку на пути, либо вражескую при условии,
    что её сила < виртуальной силы.
    """
    attacks = []

    # выбор стартовой клетки
    best = None
    best_power = 0
    for r, c in game.board_shape:
        cell = game.board[r][c]
        if cell.owner == bot and cell.power > best_power:
            best = (r, c)
            best_power = cell.power

    if not best:
        return []

    goal_r, goal_c = target
    r, c = best
    virtual_power = best_power

    while virtual_power > 1:
        chosen = None
        chosen_cost = 1

        # перебираем соседей и выбираем тот, что приближает к цели и доступен
        old_d = abs(r - goal_r) + abs(c - goal_c)
        for nr, nc in ((r-1,c),(r+1,c),(r,c-1),(r,c+1)):
            if 0 <= nr < len(game.board) and 0 <= nc < len(game.board[0]):
                tcell = game.board[nr][nc]
                new_d = abs(nr - goal_r) + abs(nc - goal_c)
                if new_d < old_d:
                    # нейтральный сосед — отличная цель
                    if tcell.owner is None:
                        chosen = (nr, nc)
                        chosen_cost = 1
                        break
                    # вражеский сосед и слабее виртуальной силы
                    if tcell.owner != bot and tcell.power < virtual_power:
                        chosen = (nr, nc)
                        chosen_cost = tcell.power if tcell.power >= 1 else 1
                        break

        if not chosen:
            break

        nr, nc = chosen
        attacks.append(((r, c), (nr, nc)))

        # обновляем виртуальную силу точно: вычитание стоимости захвата
        virtual_power = virtual_power - max(1, chosen_cost)
        if virtual_power <= 1:
            break

        # переходим в новую клетку
        r, c = nr, nc

    return attacks

def distribute_energy(bot, game):
    # выбираем самую перспективную клетку
    best_cell = None
    best_score = -1

    for r, c in game.board_shape:
        cell = game.board[r][c]
        if cell.owner != bot:
            continue

        # считаем соседей-врагов
        danger = 0
        for nr, nc in ((r-1,c),(r+1,c),(r,c-1),(r,c+1)):
            if 0 <= nr < len(game.board) and 0 <= nc < len(game.board[0]):
                neigh = game.board[nr][nc]
                if neigh.owner != bot:
                    danger += 1

        if danger > best_score:
            best_score = danger
            best_cell = (r, c)

    if not best_cell:
        return []

    # бот качает всю энергию в одну клетку
    return [best_cell]