from .vault_observations.contracts import Field

EXPOSURE_UNIT = '待核实湿度加权超界'
TITLE = '藏品库房微气候巡视'
ROLE = '博物馆库房保管员'
OBJECT = '柜组巡查单'
TARGET = '环境越界确认'
ALGORITHM = '稳健指数平滑与露点偏移'
MODE = 'anomaly'
IS_SURVIVAL = False
MODEL_EPOCH = 'climatevault-1.0'
REGIONS = ('卷轴库', '金属库', '展前准备库')
SIGNAL_NAMES = ('moisture_departure', 'dew_margin', 'door_humidity', 'climate_swing', 'sensor_age_effect')
RAW_EXPLAIN_INDEX = (None, None, None, None, None)
RESOURCE = '巡视半小时'
DEFAULT_BUDGET = 10
ACTION = '登记柜组巡视'
MANUAL_ACTION = '更换已失校探头'
NORMAL_ACTION = '继续监测'
WORKFLOW = '临展借出柜与无校准源分开处理，开柜时段外只排外壁监测。'
PLACEMENT_MODE = 'station_fair'
POOL_LIMIT = 2
SEPARATE_CONTEXTS = True
HAS_WORKBENCH = True
SAMPLE_NAME = 'climatevault_register.csv'

FIELDS = (
    Field('rh', '相对湿度', '%', 38, 81, False),
    Field('air', '柜内气温', '℃', 13, 29, False),
    Field('wall', '柜壁温度', '℃', 10, 26, False),
    Field('door', '开柜分钟', '分钟', 0, 70, False),
    Field('jitter', '湿度日波动', '百分点', 1, 23, False),
    Field('cal_age', '校准间隔', '天', 1, 195, False),
)
