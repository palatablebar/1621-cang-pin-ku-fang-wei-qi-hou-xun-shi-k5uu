from collections import Counter, defaultdict

from .contracts import LoanGroup, LoanPlan
from .modes import CABINET_GROUPING, LOAN_NOON
from ..custodian_rounds.contracts import Booking, Candidate, Disposition, Scenario


def _bounds(item: Candidate, scenario: Scenario) -> tuple[int, int]:
    ticket = item.draft.signal.record
    return max(scenario.start, ticket.arrival), min(scenario.stop, ticket.arrival + ticket.window)


def _anchor(members: tuple[Candidate, ...]) -> Candidate:
    """组内计量与开柜责任的锚定单：优先级最高，其次监测单元最多，再次单号最小。"""
    return min(members, key=lambda item: (-item.draft.priority, -item.draft.units, item.draft.signal.record.key))


def _build_groups(candidates: tuple[Candidate, ...], scenario: Scenario) -> list[LoanGroup]:
    buckets: dict[tuple[str, str, str], list[Candidate]] = defaultdict(list)
    for item in candidates:
        ticket = item.draft.signal.record
        if scenario.region and ticket.region != scenario.region:
            continue
        if item.draft.state != Disposition.BOOKED:
            continue
        buckets[(ticket.region, ticket.pool, item.draft.resource)].append(item)

    groups: list[LoanGroup] = []
    for (region, pool, resource), members in sorted(buckets.items()):
        ordered = tuple(sorted(members, key=lambda item: item.draft.signal.record.key))
        duration = max(item.draft.duration for item in ordered)
        units = max(item.draft.units for item in ordered)
        priority = max(item.draft.priority for item in ordered)
        group_id = f'LOAN-{region}-{pool}-{resource}'
        groups.append(LoanGroup(group_id, region, pool, ordered, duration, units, priority,
                                None, None, Disposition.WAIT, ''))
    # 确定性顺序：高优先级先排，截止更早先排，最后按组号
    groups.sort(key=lambda group: (-group.priority, group.common_window[1], group.group_id))
    return groups


def _seek(lane_busy: dict[tuple[str, str], list[tuple[int, int]]], lane: tuple[str, str],
          left: int, right: int, duration: int) -> tuple[int, int] | None:
    start = left
    for occupied_left, occupied_right in sorted(lane_busy[lane]):
        if occupied_right <= start:
            continue
        if start + duration <= occupied_left:
            break
        start = occupied_right
    if start + duration > right:
        return None
    return start, start + duration


def allocate_loan(candidates: tuple[Candidate, ...], scenario: Scenario) -> LoanPlan:
    """柜组级原子开柜编排：同柜组合一次开柜，不同柜组不共档，整组候补不拆排。"""
    if scenario.grouping != CABINET_GROUPING:
        raise ValueError('柜组开柜编排仅在 grouping=cabinet 时可用')
    if scenario.stop > LOAN_NOON:
        raise ValueError('临展借出只保留午前窗，服务截止不得晚于 12:00（720 分钟）')

    rows: dict[str, Booking] = {}
    # 非开柜候选（人工/常态/锁定）原样保留，逐单可追溯
    for item in candidates:
        ticket = item.draft.signal.record
        if scenario.region and ticket.region != scenario.region:
            continue
        if item.draft.state != Disposition.BOOKED:
            rows[ticket.key] = Booking(item, item.draft.state, 0, None, None, item.draft.why)

    groups = _build_groups(candidates, scenario)
    lane_busy: dict[tuple[str, str], list[tuple[int, int]]] = defaultdict(list)
    remaining = scenario.spendable
    region_use: Counter = Counter()
    resource_use: Counter = Counter()
    settled: list[LoanGroup] = []

    for group in groups:
        lane = (group.region, group.pool)
        common_left, common_right = group.common_window
        common_left = max(scenario.start, common_left)
        common_right = min(scenario.stop, common_right)
        anchor = _anchor(group.members)
        anchor_key = anchor.draft.signal.record.key

        if common_left + group.duration > common_right:
            reason = f'柜组共同服务窗不足 {group.duration} 分钟，整组候补不拆排'
        elif remaining < group.units:
            reason = f'午前额度不足以完成组内最高监测 {group.units} 单元，整组候补'
        else:
            slot = _seek(lane_busy, lane, common_left, common_right, group.duration)
            if slot is None:
                reason = '共同时段内找不到不与同柜组开柜冲突的完整窗口，整组候补'
            else:
                start, end = slot
                lane_busy[lane].append((start, end))
                lane_busy[lane].sort()
                remaining -= group.units
                region_use[group.region] += group.units
                resource_use[group.members[0].draft.resource] += group.units
                for item in group.members:
                    key = item.draft.signal.record.key
                    if key == anchor_key:
                        why = f'{item.draft.why}；柜组一次开柜，按组内最高时长 {group.duration} 分钟与最高监测 {group.units} 单元执行'
                        rows[key] = Booking(item, Disposition.BOOKED, group.units, start, end, why)
                    else:
                        why = f'随柜组 {group.group_id} 同档开柜，监测要求不降级；计量 {group.units} 单元计入锚定单 {anchor_key}'
                        rows[key] = Booking(item, Disposition.BOOKED, 0, start, end, why)
                settled.append(LoanGroup(group.group_id, group.region, group.pool, group.members,
                                         group.duration, group.units, group.priority, start, end,
                                         Disposition.BOOKED, '共同时段一次开柜'))
                continue

        for item in group.members:
            key = item.draft.signal.record.key
            rows[key] = Booking(item, Disposition.WAIT, 0, None, None,
                                f'{reason}（柜组 {group.group_id}，成员 {len(group.members)} 单）')
        settled.append(LoanGroup(group.group_id, group.region, group.pool, group.members,
                                 group.duration, group.units, group.priority, None, None,
                                 Disposition.WAIT, reason))

    state_rank = {Disposition.BOOKED: 0, Disposition.MANUAL: 1, Disposition.WAIT: 2,
                  Disposition.LOCKED: 3, Disposition.NORMAL: 4}
    ordered_rows = tuple(sorted(rows.values(),
                                key=lambda row: (state_rank[row.state],
                                                 -row.candidate.draft.priority, row.key)))
    plan = LoanPlan(ordered_rows, tuple(settled), scenario.spendable - remaining, remaining,
                    scenario.reserve, dict(sorted(region_use.items())),
                    dict(sorted(resource_use.items())))
    plan.verify(scenario.budget, scenario.reserve)
    return plan


def group_trace(plan: LoanPlan) -> dict[str, dict]:
    """每张单据所在柜组的追溯信息。"""
    trace: dict[str, dict] = {}
    for group in plan.groups:
        anchor = _anchor(group.members).draft.signal.record.key
        for key in group.keys:
            trace[key] = {'group_id': group.group_id, 'cabinet': f'{group.region}/{group.pool}',
                          'group_state': group.state, 'slot_start': group.start, 'slot_end': group.end,
                          'group_duration_minutes': group.duration, 'group_charged_units': group.units,
                          'anchor_key': anchor, 'member_count': len(group.members)}
    return trace
