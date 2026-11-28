from dataclasses import dataclass

from ..custodian_rounds.contracts import Booking, Candidate, Disposition
from .modes import LOAN_NOON

TICKET_GROUPING = 'ticket'
CABINET_GROUPING = 'cabinet'
GROUPING_CHOICES = ('ticket', 'cabinet')


@dataclass(frozen=True, slots=True)
class LoanGroup:
    """同一柜组（region, pool）共用一次开柜的复测单组合。"""
    group_id: str
    region: str
    pool: str
    members: tuple[Candidate, ...]
    duration: int          # 组内最高开柜时长（分钟）
    units: int             # 组内最高监测单元，按最高风险管理，不就低
    priority: float        # 组内最高优先级
    start: int | None      # 共同时段起点（候补为 None）
    end: int | None
    state: Disposition
    why: str

    @property
    def keys(self) -> tuple[str, ...]:
        return tuple(item.draft.signal.record.key for item in self.members)

    @property
    def common_window(self) -> tuple[int, int]:
        """所有成员服务窗的交集（半开区间）。"""
        left = max(self._bounds(item)[0] for item in self.members)
        right = min(self._bounds(item)[1] for item in self.members)
        return left, right

    @staticmethod
    def _bounds(item: Candidate) -> tuple[int, int]:
        ticket = item.draft.signal.record
        return ticket.arrival, ticket.arrival + ticket.window

    def view(self) -> dict:
        return {
            'group_id': self.group_id,
            'region': self.region,
            'pool': self.pool,
            'cabinet': f'{self.region}/{self.pool}',
            'state': self.state,
            'reason': self.why,
            'start': self.start,
            'end': self.end,
            'duration_minutes': self.duration,
            'charged_units': self.units,
            'priority': round(self.priority, 3),
            'common_window': list(self.common_window),
            'members': [
                {
                    'key': item.draft.signal.record.key,
                    'revision': item.draft.signal.record.revision,
                    'estimate': None if item.estimate is None else round(item.estimate, 5),
                    'requested_units': item.draft.units,
                    'minimum_units': item.draft.minimum,
                    'duration_minutes': item.draft.duration,
                    'resource': item.draft.resource,
                    'priority': round(item.draft.priority, 3),
                }
                for item in self.members
            ],
        }


@dataclass(frozen=True, slots=True)
class LoanPlan:
    """柜组开柜编组结果，rows 与既有 Schedule 同构以便逐单追溯。"""
    rows: tuple[Booking, ...]
    groups: tuple[LoanGroup, ...]
    used: int
    left: int
    protected: int
    by_region: dict[str, int]
    by_resource: dict[str, int]

    def verify(self, budget: int, reserve: int) -> None:
        if self.used + self.left + self.protected != budget:
            raise RuntimeError('临展开柜额度与预留不守恒')
        if self.used != sum(self.by_region.values()) or self.used != sum(self.by_resource.values()):
            raise RuntimeError('柜组去向汇总与已分派不一致')
        if len({row.key for row in self.rows}) != len(self.rows):
            raise RuntimeError('作业单据重复')
        booked_groups = [group for group in self.groups if group.state == Disposition.BOOKED]
        if sum(group.units for group in booked_groups) != self.used:
            raise RuntimeError('柜组开柜计量与已用额度不一致')
        # 不同柜组不得共档：每个已排柜组的时段互不重叠
        for index, group in enumerate(booked_groups):
            for other in booked_groups[index + 1:]:
                same_lane = (group.region, group.pool) == (other.region, other.pool)
                if same_lane and group.start < other.end and other.start < group.end:
                    raise RuntimeError('同一柜组出现重叠开柜档')
        for row in self.rows:
            if row.state == Disposition.BOOKED and (row.start is None or row.end is None):
                raise RuntimeError('已占开柜缺服务窗口')
