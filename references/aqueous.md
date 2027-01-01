# 湿法和电化学表格

OreMind 中的 OreRead 模块版本为 0.2.0b6，保留九个 MCP 工具和 CLI。使用 extract_experiments 读条件行，review_evidence 查逐列依据。离线复核页和工作表沿用相同数据。没有调用模型或向量库。

## 字段及解释

| 解析键 | 解释 |
|---|---|
| stage_leaching_pct / leaching_pct | 仅在明确表头时标作作业浸出率。普通浸出率保留原称 |
| overall_recovery_pct / recovery_pct | 对原矿或全流程回收与普通回收分列。普通回收须核实口径 |
| extraction_pct / leach_recovery_pct / stripping_pct | 单独的 extraction 从本版起标作提取或萃取。浸出回收、反萃另列 |
| removal_pct / electroleach_pct | 液相去除和电化学浸出分列。未称量的沉积金属质量不能据此填入 |
| deposit_grade_pct / deposit_mass | 沉积层组分含量与实测质量 |
| current_efficiency / charge / specific_energy | 电流效率、电量、单位能耗。电量允许保留有符号的记录 |
| initial_concentration / concentration | 明示 t=0 的初始浓度与普通浓度，保留单位和元素 |
| pulse_cycles / electrode_area | 在电化学上下文识别的循环次数、ECSA。循环次数是否指脉冲需要查看实验方法 |
| potential / cell_voltage | 电极电位和槽电压分列。不合并冲突的参比电极 |

多列同名且组分都可唯一识别时，键名附带元素，例如 leaching_pct.Li。重复组分或缺失组分时待核，原始分列保留。CE 只有在同表出现电学指标时才生成低置信候选，可能另指库仑效率。没有编号的条件行必须同时有可读条件和结果，缺样号提示保留。所有数值以原文精度字符串保存，检出限和有歧义的表格值保留证据并将单值置空。

适用范围为文本层、可恢复行列及单层明确表头。竖排指标、多级嵌套、图像和未关联的脚注须人工复核。缺少参比时不进行电位换算。各指标不可只因同列百分号而互换。本版不自动推导浸出物料衡算、真实电流效率或机理。

执行 python -m unittest discover -s tests -p test_aqueous.py 可单跑 16 项合成回归。完整测试应先在独立 Python 环境安装本包及 test 依赖。
