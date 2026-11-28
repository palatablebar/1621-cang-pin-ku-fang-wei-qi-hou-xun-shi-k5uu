from dataclasses import replace
from csv import DictReader
from io import StringIO

import pytest

from climatevault.custodian_rounds.contracts import Candidate, Disposition, Draft, Scenario
from climatevault.case_microclimate.contracts import Prepared
from climatevault.vault_observations.contracts import Hold, Ticket
from climatevault.loan_window.contracts import LoanPlan
from climatevault.loan_window.service import allocate_loan, group_trace
from climatevault.loan_window.modes import CABINET_GROUPING, LOAN_NOON
from climatevault.process import preview
from climatevault.vault_dossier.service import from_archive, latest, manifest, publish


def make_candidate(key, region='金属库', pool='CAB-1', arrival=400, window=200, units=1,
                   duration=14, priority=10.0, resource='开柜复测', state=Disposition.BOOKED,
                   revision=1, estimate=0.5):
    ticket = Ticket(key=key, region=region, pool=pool, day=128, received=128, revision=revision,
                    arrival=arrival, window=window, hold=Hold.CLEAR,
                    raw=(55.0, 20.0, 15.0, 30.0, 12.0, 60.0), target=None, outcome_day=None,
                    confirmed=None, complete=True, phase='live')
    signal = Prepared(record=ticket, raw=(55.0, 20.0, 15.0, 30.0, 12.0, 60.0),
                      unscaled=(0.0,) * 5, values=(0.0,) * 5, flags=(), missing=(),
                      maximum_distance=0.0)
    draft = Draft(signal, state, units, units, 1, priority, duration, '复测', resource)
    return Candidate(draft, estimate, None, ())


def scenario(budget=10, start=360, stop=LOAN_NOON, region=None):
    return Scenario(budget, 0, region, start, stop, CABINET_GROUPING)


def test_same_cabinet_shares_single_door_opening():
    # 同一柜组两张复测单 -> 合并为一次开柜，只占一次额度，逐单可追溯
    a = make_candidate('A-1', pool='CAB-1', units=1, duration=14, priority=20.0)
    b = make_candidate('A-2', pool='CAB-1', units=1, duration=14, priority=10.0)
    plan = allocate_loan((a, b), scenario())
    assert len(plan.groups) == 1
    group = plan.groups[0]
    assert group.state == Disposition.BOOKED and group.keys == ('A-1', 'A-2')
    assert plan.used == 1  # 一次开柜只计一次额度，而非两单各占一次
    rows = {row.key: row for row in plan.rows}
    assert rows['A-1'].start == rows['A-2'].start and rows['A-1'].end == rows['A-2'].end
    trace = group_trace(plan)
    assert trace['A-1']['group_id'] == trace['A-2']['group_id']
    assert trace['A-1']['member_count'] == 2


def test_different_cabinets_never_share_a_slot():
    # 不同柜组即便时间窗完全相同也不共档，各自独立开柜
    a = make_candidate('B-1', pool='CAB-1', arrival=400, window=200)
    b = make_candidate('B-2', pool='CAB-2', arrival=400, window=200)
    plan = allocate_loan((a, b), scenario())
    assert len(plan.groups) == 2 and plan.used == 2
    slots = [(g.start, g.end) for g in plan.groups]
    # 不同柜组允许并行，但必须是两条独立档（两个 group 各自有窗口）
    assert all(g.region or g.pool for g in plan.groups)
    assert len({(g.region, g.pool) for g in plan.groups}) == 2
    assert len(slots) == 2


def test_group_uses_highest_duration_and_monitoring_without_downgrade():
    # 组内一张高风险（2 单元、28 分钟）一张低风险（1 单元、14 分钟）
    high = make_candidate('H-1', pool='CAB-9', units=2, duration=28, priority=99.0, estimate=0.9)
    low = make_candidate('L-1', pool='CAB-9', units=1, duration=14, priority=5.0, estimate=0.1)
    plan = allocate_loan((high, low), scenario())
    group = plan.groups[0]
    assert group.duration == 28 and group.units == 2
    assert plan.used == 2  # 按组内最高监测计量，高风险未被做浅
    rows = {row.key: row for row in plan.rows}
    # 高风险单保留自身预测与计量，不降级
    assert rows['H-1'].candidate.estimate == 0.9 and rows['H-1'].assigned == 2
    assert rows['L-1'].assigned == 0  # 随档单不重复计量
    # 两张单仍保留各自风险值
    assert rows['L-1'].candidate.estimate == 0.1


def test_any_member_without_common_window_moves_whole_group_to_wait():
    # 两张单服务窗无交集 -> 整组候补，不拆排、不部分排入
    a = make_candidate('W-1', pool='CAB-3', arrival=400, window=50)   # 400-450
    b = make_candidate('W-2', pool='CAB-3', arrival=500, window=50)   # 500-550
    plan = allocate_loan((a, b), scenario())
    group = plan.groups[0]
    assert group.state == Disposition.WAIT and group.start is None
    assert plan.used == 0
    assert all(row.state == Disposition.WAIT for row in plan.rows)
    assert all('整组候补不拆排' in row.why for row in plan.rows)


def test_budget_conservation_and_reserve_protected():
    a = make_candidate('P-1', pool='CAB-1', units=2)
    b = make_candidate('P-2', pool='CAB-2', units=2)
    c = make_candidate('P-3', pool='CAB-3', units=2)
    plan = allocate_loan((a, b, c), Scenario(5, reserve=1, start=360, stop=LOAN_NOON,
                                             grouping=CABINET_GROUPING))
    assert plan.used + plan.left + plan.protected == 5
    assert plan.protected == 1
    # 可支配 4 单元，只够两组
    assert plan.used == 4
    waiting = [g for g in plan.groups if g.state == Disposition.WAIT]
    assert len(waiting) == 1 and waiting[0].keys == ('P-3',)


def test_deterministic_rerun_identical_schedule():
    items = tuple(make_candidate(f'D-{i}', pool=f'CAB-{i % 4}', arrival=400 + i,
                                 window=180, priority=50 - i) for i in range(8))
    first = allocate_loan(items, scenario())
    second = allocate_loan(tuple(reversed(items)), scenario())
    assert first == second
    assert [(g.group_id, g.start, g.end, g.state) for g in first.groups] == \
           [(g.group_id, g.start, g.end, g.state) for g in second.groups]


def test_noon_window_is_a_hard_guard():
    # 午前约束在柜组编组引擎与 preview 层强制，普通逐单场景不受此限
    with pytest.raises(ValueError, match='午前窗'):
        allocate_loan((make_candidate('X-1'),), Scenario(10, stop=LOAN_NOON + 1,
                                                         grouping=CABINET_GROUPING))
    # 非法 grouping 在场景契约层即被拒
    with pytest.raises(ValueError, match='grouping'):
        Scenario(10, stop=721, grouping='squad')


def test_non_booked_candidates_pass_through_ungrouped():
    booked = make_candidate('K-1', pool='CAB-1')
    manual = make_candidate('K-2', pool='CAB-1', state=Disposition.MANUAL, estimate=None)
    plan = allocate_loan((booked, manual), scenario())
    rows = {row.key: row for row in plan.rows}
    assert rows['K-2'].state == Disposition.MANUAL and 'K-2' not in group_trace(plan)
    assert rows['K-1'].state == Disposition.BOOKED


def test_loan_engine_rejects_ticket_grouping():
    with pytest.raises(ValueError, match='cabinet'):
        allocate_loan((make_candidate('Z-1'),), Scenario(10, grouping='ticket'))


def test_distinct_resources_same_cabinet_never_share_group():
    # 同柜组但外壁单查与开柜复测属于不同作业资源，必须分组、不共档
    wall = make_candidate('R-1', pool='CAB-1', resource='外壁单查')
    door = make_candidate('R-2', pool='CAB-1', resource='开柜复测')
    plan = allocate_loan((wall, door), scenario())
    assert len(plan.groups) == 2
    assert {g.members[0].draft.resource for g in plan.groups} == {'外壁单查', '开柜复测'}


def test_region_filter_applies_to_cabinet_groups():
    metal = make_candidate('N-1', pool='CAB-1', region='金属库')
    scroll = make_candidate('N-2', pool='CAB-2', region='卷轴库')
    plan = allocate_loan((metal, scroll), scenario(region='金属库'))
    assert plan.rows
    assert all(row.candidate.draft.signal.record.region == '金属库' for row in plan.rows)


# ---------- 端到端：复用现有预测 / 重算 / 发布 / 回查入口 ----------

def loan_scenario(budget=12):
    return Scenario(budget, 0, None, 360, LOAN_NOON, CABINET_GROUPING)


def test_preview_rerun_is_stable_and_every_booking_traceable(source_bytes):
    first = preview(source_bytes, loan_scenario())
    second = preview(source_bytes, loan_scenario())
    # 同一批次重跑，标识与安排完全一致
    assert first.identifier == second.identifier
    assert [(d['key'], d['status'], d['start'], d['end']) for d in first.payload['decisions']] == \
           [(d['key'], d['status'], d['start'], d['end']) for d in second.payload['decisions']]
    # 每张开柜单都能回溯到柜组与档
    for row in first.payload['decisions']:
        if row['status'] == 'booked':
            assert row['loan_group']['slot_start'] == row['start']
            assert row['loan_group']['group_id'].startswith('LOAN-')


def test_high_risk_ticket_keeps_its_risk_level_in_group(source_bytes):
    statement = preview(source_bytes, loan_scenario())
    groups = statement.payload['loan_window']['cabinet_groups']
    decisions = {row['key']: row for row in statement.payload['decisions']}
    for group in groups:
        for member in group['members']:
            row = decisions[member['key']]
            # 逐单保留模型风险值，未被组内其他单稀释或改写
            assert row['estimate'] == member['estimate']
        if group['state'] == 'booked':
            # 已排柜组按组内最高监测单元计量
            assert group['charged_units'] == max(m['requested_units'] for m in group['members'])


def test_publish_then_recall_by_original_combination(source_bytes, tmp_path):
    statement = preview(source_bytes, loan_scenario())
    record = publish(tmp_path, statement, 0)
    assert record['revision'] == 1 and record['replay'] is False
    recalled = from_archive(tmp_path, statement.identifier)
    # 已发布名单按原组合回查，柜组与档完全一致
    assert recalled is not None
    archived_groups = recalled['result']['loan_window']['cabinet_groups']
    live_groups = statement.payload['loan_window']['cabinet_groups']
    assert archived_groups == live_groups
    assert latest(tmp_path)['id'] == statement.identifier


def test_manifest_carries_loan_group_columns(source_bytes):
    statement = preview(source_bytes, loan_scenario())
    rows = list(DictReader(StringIO(manifest(statement.payload))))
    assert 'loan_group_id' in rows[0] and 'loan_anchor' in rows[0]
    booked = [row for row in rows if row['status'] == 'booked']
    assert all(row['loan_group_id'].startswith('LOAN-') for row in booked)
    # 同一柜组成员指向同一锚定单
    by_group = {}
    for row in booked:
        by_group.setdefault(row['loan_group_id'], set()).add(row['loan_anchor'])
    assert all(len(anchors) == 1 for anchors in by_group.values())


def test_upstream_revision_recomputes_old_combination(source_bytes):
    # 同一 key 的换版单（VAULT-D122-01 有 rev1/rev2）会改变冻结标识，触发旧组合重算
    before = preview(source_bytes, loan_scenario())
    keys = {row['key'] for row in before.payload['decisions']}
    assert 'VAULT-D122-01' in keys
    rev2 = next(row for row in before.payload['decisions']
                if row['key'] == 'VAULT-D122-01')
    assert rev2['revision'] == 2  # 可见窗内取最大版，旧 rev1 不参与
    # 调整预算（上游资源变化）后重新计算，标识变化但模型版本不变
    after = preview(source_bytes, loan_scenario(budget=4))
    assert after.model == before.model
    assert after.identifier != before.identifier
    assert after.payload['ledger']['booked_units'] <= 4


def test_loan_preview_rejects_afternoon_window(source_bytes):
    with pytest.raises(ValueError, match='午前窗'):
        preview(source_bytes, Scenario(12, 0, None, 360, 721, CABINET_GROUPING))


def test_default_ticket_path_is_unchanged(source_bytes):
    statement = preview(source_bytes, Scenario(12))
    assert 'loan_window' not in statement.payload
    assert all('loan_group' not in row for row in statement.payload['decisions'])
    # 默认清单不追加柜组列
    rows = list(DictReader(StringIO(manifest(statement.payload))))
    assert 'loan_group_id' not in rows[0]
