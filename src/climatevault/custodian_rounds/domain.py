from ..case_microclimate.contracts import Prepared
from .contracts import Disposition, Draft


def interpret(resolved: Prepared, value: float, uncertainty: float) -> Draft:
    probe = resolved.record

    def block(reason: str) -> Draft:
        return Draft(resolved,Disposition.MANUAL,0,0,1,0,0,reason,'')

    def normal(reason: str) -> Draft:
        return Draft(resolved,Disposition.NORMAL,0,0,1,0,0,reason,'')

    def proposal(qty: int, priority: float, minutes: int, reason: str, resource: str,
                 *, minimum: int | None = None, unit: int = 1) -> Draft:
        return Draft(resolved,Disposition.BOOKED,qty,qty if minimum is None else minimum,
                     unit,priority,minutes,reason,resource)

    rh, air, wall, door, jitter, age = resolved.raw
    if age > 157 or probe.window < 33 and door > 21:
        return block('传感器到期或开柜窗口过短')
    if value < .42 and rh < 65 and jitter < 14:
        return normal('柜内短窗波动由开柜事件解释')
    resource = '外壁单查' if door <= 8 else '开柜复测'
    use = 2 if jitter >= 14 and rh > 64 else 1
    severity = value * 63 + max(0, rh-63) * 1.7 + max(0, air-wall)
    return proposal(use, severity, 14 * use, f'{resource}并复查前次校准记录', resource)
