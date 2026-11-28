__all__ = ['CABINET_GROUPING', 'GROUPING_CHOICES', 'LOAN_NOON', 'TICKET_GROUPING',
           'LoanGroup', 'LoanPlan', 'allocate_loan', 'group_trace']


def __getattr__(name: str):
    # 惰性加载，避免与 custodian_rounds.contracts 形成包级循环导入
    if name in ('CABINET_GROUPING', 'GROUPING_CHOICES', 'LOAN_NOON', 'TICKET_GROUPING'):
        from . import modes
        return getattr(modes, name)
    if name in ('LoanGroup', 'LoanPlan'):
        from . import contracts
        return getattr(contracts, name)
    if name in ('allocate_loan', 'group_trace'):
        from . import service
        return getattr(service, name)
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
