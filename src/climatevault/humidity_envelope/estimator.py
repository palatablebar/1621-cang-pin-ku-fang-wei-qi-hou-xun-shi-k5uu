from collections import defaultdict
from dataclasses import dataclass
from math import exp, log1p
from statistics import median

from .contracts import LearningRow, Probe


@dataclass(frozen=True)
class ReadingCenter:
    day: int
    center: tuple[float, ...]
    scale: tuple[float, ...]
    count: int


@dataclass(frozen=True)
class ClimateEnvelope:
    anchors: dict[str, ReadingCenter]
    pooled: ReadingCenter
    cabinet_roster: dict[str, ReadingCenter]
    rate: float

    def predict(self, probe: Probe) -> float:
        local = self.anchors.get(probe.region, self.pooled)
        checkpoint = self.cabinet_roster.get(f'{probe.region}/{probe.pool}')
        cabinet = checkpoint if checkpoint and probe.day-checkpoint.day <= 60 else local
        age = max(0, probe.day-cabinet.day)
        local_weight = min(.78, cabinet.count/(cabinet.count+5)) * exp(-age/84)
        target = [weight*local_weight + backup*(1-local_weight)
                  for weight, backup in zip(cabinet.center,local.center,strict=True)]
        standardized = [(actual-reference)/max(.35, scale)
                        for actual, reference, scale in zip(probe.standard,target,local.scale,strict=True)]
        humidity, condensation, door, jitter, drift = standardized
        departures = abs(humidity)*1.1 + max(0, -condensation)*1.2 + max(0,jitter) + max(0,drift)*.62
        explanation = min(.42, max(0,door)*.16)
        return log1p(max(0,departures-explanation))

    def describe(self) -> dict:
        return {'regional_anchor_days': {k:v.day for k,v in self.anchors.items()},
                'active_cabinet_models': len(self.cabinet_roster), 'forgetting_rate': self.rate,
                'pooled_center': list(self.pooled.center), 'regional_scales': {k:list(v.scale) for k,v in self.anchors.items()}}


def trace(sequence: list[LearningRow], rate: float) -> ReadingCenter:
    dimension = len(sequence[0].probe.standard)
    columns = list(zip(*(row.probe.standard for row in sequence)))
    center = [median(axis) for axis in columns]
    scale = [max(.35, 1.4826*median(abs(item-baseline) for item in axis))
             for axis, baseline in zip(columns,center,strict=True)]
    last = sequence[0].probe.day
    for row in sequence:
        current = row.probe.day
        fraction = 1 - (1-rate)**max(1, min(8, current-last))
        for index in range(dimension):
            bounded = max(-2.8*scale[index], min(2.8*scale[index],row.probe.standard[index]-center[index]))
            center[index] += fraction * bounded
        last = current
    return ReadingCenter(last,tuple(center),tuple(scale),len(sequence))


def fit_estimator(rows: tuple[LearningRow, ...]) -> ClimateEnvelope:
    region_rows = defaultdict(list)
    cabinet_rows = defaultdict(list)
    for row in rows:
        region_rows[row.probe.region].append(row)
        cabinet_rows[f'{row.probe.region}/{row.probe.pool}'].append(row)
    alpha = .105
    return ClimateEnvelope({key:trace(subset,alpha) for key,subset in region_rows.items() if len(subset)>=5},
                           trace(list(rows),alpha),
                           {key:trace(subset,alpha) for key,subset in cabinet_rows.items() if len(subset)>=3},alpha)
