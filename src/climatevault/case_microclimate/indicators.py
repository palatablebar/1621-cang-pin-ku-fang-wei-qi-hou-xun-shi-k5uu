from math import log


def derive(values: tuple[float, ...]) -> tuple[float, ...]:
    """从柜组巡查单原始读数生成五个模型轴。"""
    humidity, air, wall, door, jitter, age = values
    vapor = log(max(0.01, humidity / 100.0)) + 17.625 * air / (243.04 + air)
    dew_point = 243.04 * vapor / (17.625 - vapor)
    displacement = humidity - 52.0
    door_exposure = door * (1 + displacement / 80.0)
    sensor_offset = age * (jitter + 1) / 100
    return displacement, wall - dew_point, door_exposure, jitter, sensor_offset
