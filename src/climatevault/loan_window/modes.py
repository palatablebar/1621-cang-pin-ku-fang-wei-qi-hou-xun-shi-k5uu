# 临展借出开柜编组的中性常量，供场景契约与编组模块共用，避免循环导入。

# 午前借出窗的硬截止：12:00（当日分钟）
LOAN_NOON = 720
TICKET_GROUPING = 'ticket'
CABINET_GROUPING = 'cabinet'
GROUPING_CHOICES = (TICKET_GROUPING, CABINET_GROUPING)
