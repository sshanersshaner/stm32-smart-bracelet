# 主机回归

这些脚本从当前工程提取实际 C 函数，通过 Python 3 标准库和主机 GCC 编译运行，不修改固件源码，不烧录硬件。

在仓库根目录执行：

```sh
python checks/host_regression.py
python checks/test4_regression.py
python checks/test_sensor_messages.py
python validation/rtc_timeout.py
```

- `host_regression.py`：验证按键去抖、蓝牙帧收发和边界、页面切换与时间显示。
- `test4_regression.py`：验证三声提示、心跳蜂鸣、静音、波形光点及表盘。文件名沿用历史版本；它依赖 `test3_regression.py` 中的共享用例，请保留两者。
- `test_sensor_messages.py`：验证心率区间提示、字形渲染和显示边界。
- `../validation/rtc_timeout.py`：验证 RTC 初始化超时和时钟回退逻辑。

脚本默认按自身位置定位工程，GCC 从 PATH 查找，也可传入 `--gcc`。旧 `test3_regression.py` 的独立声音/波形断言针对历史行为，日常请运行 `test4_regression.py`。

生成的测试结果、临时 C 文件、可执行文件及预览图均不纳入版本管理。主机回归只覆盖函数级行为，不替代真机中断时序、接线、声音和 LCD 实屏验证。
