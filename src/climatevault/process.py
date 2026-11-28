from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path

from .settings import FIELDS, MODE, RESOURCE, SIGNAL_NAMES, TITLE, TARGET, WORKFLOW
from .vault_observations.service import MAX_BYTES, inspect_feed, isolation_counts
from .logger_timestamps.contracts import Windows
from .logger_timestamps.service import split, temporal_report
from .logger_timestamps.visibility import exposure
from .case_microclimate.service import fit, prepare_all, profile_evidence
from .case_microclimate.audit import compare_support
from .humidity_envelope.service import describe, estimate, explain, fit_model
from .gallery_replay.service import backcheck
from .sensor_transitions.service import drift
from .sensor_transitions.coverage import confidence, missing_alignment
from .custodian_rounds.contracts import Candidate, Scenario
from .custodian_rounds.service import allocate, draft
from .loan_window.modes import CABINET_GROUPING, LOAN_NOON
from .loan_window.service import allocate_loan, group_trace
from .vault_dossier.service import decision_line, freeze
from .vault_dossier.briefing import summarize, tally


@dataclass(frozen=True, slots=True)
class PreparedBatch:
    report: object
    vintage: object
    profile: object
    fitted: object
    replay: object
    shift: object
    candidates: tuple[Candidate,...]


@lru_cache(maxsize=3)
def prepare_batch(content: bytes, windows: Windows) -> PreparedBatch:
    feed = inspect_feed(content)
    vintage = split(feed.tickets,windows)
    profile = fit(vintage.train.evaluated)
    train = prepare_all(profile,vintage.train.evaluated)
    calibration = prepare_all(profile,vintage.calibration.evaluated)
    holdout = prepare_all(profile,vintage.holdout.evaluated)
    incoming = prepare_all(profile,vintage.live)
    fitted = fit_model(train,profile)
    replay = backcheck(fitted,calibration,holdout)
    shift = drift(train,incoming,replay)
    items = []
    adjustment = replay.adjustment
    for item in incoming:
        raw = estimate(fitted,item) if item.can_score() else None
        value = adjustment.apply(raw) if raw is not None else None
        sensitivity = explain(fitted,item,raw).contributions if raw is not None else ()
        interval = adjustment.interval(value) if value is not None and adjustment.native_scale else None
        plan = draft(item,value,adjustment.radius)
        items.append(Candidate(plan,value,interval,sensitivity))
    return PreparedBatch(feed,vintage,profile,fitted,replay,shift,tuple(items))


def load_path(path: Path) -> bytes:
    with path.open('rb') as document:
        return document.read(MAX_BYTES+1)


def scenario_view(scenario: Scenario) -> dict:
    return asdict(scenario)


def baseline_rows(batch: PreparedBatch) -> list[dict]:
    adjustment = batch.replay.adjustment
    return [{'id':row.key,'region':row.region,'day':row.day,
             'observed':row.observed,'estimate':round(adjustment.apply(row.estimate),5),
             'matured':row.confirmed} for row in batch.replay.points]


def preview(content: bytes, scenario: Scenario, windows: Windows = Windows()):
    batch = prepare_batch(content,windows)
    if scenario.region and scenario.region not in batch.shift.by_region:
        raise ValueError('所选片区在当班批次中没有单据')
    if scenario.grouping == CABINET_GROUPING:
        return loan_preview(batch, scenario, windows)
    schedule = allocate(batch.candidates,scenario)
    report = batch.report
    isolated = [asdict(row) for row in report.rejected]
    decisions = [decision_line(row) for row in schedule.rows]
    for line in decisions:
        line['business_evidence'] = summarize(line)
    counts = {status:sum(row['status']==status for row in decisions)
              for status in ('booked','wait','manual','normal','locked')}
    model = describe(batch.fitted)
    signal_support = compare_support((candidate.draft.signal for candidate in batch.candidates),batch.profile)
    shift = batch.shift.view()
    if missing_alignment(signal_support,shift):
        raise RuntimeError('单据缺测与漂移统计无法对账')
    payload = {'context':{'title':TITLE,'target':TARGET,'estimate_type':MODE,'resource':RESOURCE,'workflow':WORKFLOW,
                          'fields':[asdict(field) for field in FIELDS],'features':list(SIGNAL_NAMES)},
               'windows':windows.bounds(),'scenario':scenario_view(scenario),
               'ledger':{'booked_units':schedule.used,'free_units':schedule.left,'reserved_units':schedule.protected,
                         'by_region':schedule.by_region,'by_resource':schedule.by_resource,'status_counts':counts},
               'decisions':decisions, 'cohorts':temporal_report(batch.vintage), 'model':model,
               'replay':batch.replay.report(),'holdout_points':baseline_rows(batch), 'drift':shift,
               'intake':{**report.counts(),'isolation_reasons':isolation_counts(report),'rejected':isolated[:100]},
               'features':profile_evidence(batch.profile), 'signal_support':signal_support,
               'coverage':confidence(decisions,batch.replay.points), 'visibility':exposure(report.tickets,batch.vintage,windows),
               'business':tally(decisions)}
    return freeze(report.dataset_hash,batch.fitted.signature,batch.shift.readiness,payload)


def loan_preview(batch: PreparedBatch, scenario: Scenario, windows: Windows):
    """临展借出午前窗：柜组一次开柜编排，复用同一模型预测与发布冻结入口。"""
    if scenario.stop > LOAN_NOON:
        raise ValueError('临展借出只保留午前窗，服务截止不得晚于 12:00（720 分钟）')
    plan = allocate_loan(batch.candidates, scenario)
    report = batch.report
    isolated = [asdict(row) for row in report.rejected]
    trace = group_trace(plan)
    decisions = [decision_line(row) for row in plan.rows]
    for line in decisions:
        line['business_evidence'] = summarize(line)
        if line['key'] in trace:
            line['loan_group'] = trace[line['key']]
    counts = {status: sum(row['status'] == status for row in decisions)
              for status in ('booked', 'wait', 'manual', 'normal', 'locked')}
    model = describe(batch.fitted)
    signal_support = compare_support((candidate.draft.signal for candidate in batch.candidates), batch.profile)
    shift = batch.shift.view()
    if missing_alignment(signal_support, shift):
        raise RuntimeError('单据缺测与漂移统计无法对账')
    payload = {'context': {'title': TITLE, 'target': TARGET, 'estimate_type': MODE, 'resource': RESOURCE,
                           'workflow': WORKFLOW, 'fields': [asdict(field) for field in FIELDS],
                           'features': list(SIGNAL_NAMES)},
               'windows': windows.bounds(), 'scenario': scenario_view(scenario),
               'ledger': {'booked_units': plan.used, 'free_units': plan.left, 'reserved_units': plan.protected,
                          'by_region': plan.by_region, 'by_resource': plan.by_resource, 'status_counts': counts},
               'decisions': decisions, 'cohorts': temporal_report(batch.vintage), 'model': model,
               'replay': batch.replay.report(), 'holdout_points': baseline_rows(batch), 'drift': shift,
               'intake': {**report.counts(), 'isolation_reasons': isolation_counts(report),
                          'rejected': isolated[:100]},
               'features': profile_evidence(batch.profile), 'signal_support': signal_support,
               'coverage': confidence(decisions, batch.replay.points),
               'visibility': exposure(report.tickets, batch.vintage, windows),
               'business': tally(decisions),
               'loan_window': {'noon_cutoff': LOAN_NOON, 'grouping': CABINET_GROUPING,
                               'cabinet_groups': [group.view() for group in plan.groups],
                               'booked_groups': sum(group.state == 'booked' for group in plan.groups),
                               'waiting_groups': sum(group.state == 'wait' for group in plan.groups)}}
    return freeze(report.dataset_hash, batch.fitted.signature, batch.shift.readiness, payload)
