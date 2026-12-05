# 请求 71 的摄像头 I/O 分层图

下图从设备端开始。前三个节点说明 Android 摄像头的分层；带毫秒数的节点均来自第六轮真实墙面帧 71，以 CameraX 分析回调开始为 0。主进程 PID 6150，AI 服务 PID 6228。

```mermaid
flowchart TD
    A["摄像头硬件事件"] --> B["内核驱动"]
    B --> C["Camera HAL 与系统相机服务"]
    C --> D["主进程 · CameraX 分析回调 0 ms"]
    D --> E["主进程 · 入队 27.236 ms"]
    E --> F["主进程 · 发送 Binder 请求 67.932 ms"]
    F --> G["AI 服务 · 接纳 68.550 ms"]
    G --> H["工作线程 6357 · 开始执行 68.868 ms"]
    H --> I["AI 服务 · 发出结果 259.592 ms"]
    I --> J["主进程 · 记录远端结果 259.706 ms"]
    J --> K["主线程 · 应用结果 260.466 ms"]
```

这次工作线程执行了 190.724 ms，Perfetto 显示其中 190.449 ms 在 CPU 上运行。入队到分派另用了 40.285 ms（分派时刻 67.521 ms）。图中终点为主线程应用结果的埋点；屏幕实际发光时刻与底层 IRQ 时刻均未采样。上述数字描述这一次请求，批次性能见[各轮窗口统计](../evidence/m6/e0-e6-fixed-v3/INDEX.md)。[逐事件时间戳](../evidence/m6/e0-e6-fixed-v3/run-06/events.jsonl) · [请求与调度核对](../evidence/m6/e0-e6-fixed-v3/run-06/request-witness.json)
