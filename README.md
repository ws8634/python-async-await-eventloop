# asyncio 事件循环演示

## 运行方式

```bash
python asyncio_demo.py
```

或者如果设置了执行权限：
```bash
./asyncio_demo.py
```

---

## 目录结构

```
.
├── asyncio_demo.py    # 主演示脚本
└── README.md          # 本文档
```

---

## 核心概念解释

### 1. 事件循环的调度机制

事件循环（Event Loop）是 asyncio 的核心。它本质上是一个 `while True` 循环，不断地：
1. 检查哪些任务/协程已经"准备好"可以执行
2. 调度这些任务运行
3. 处理定时器、IO事件等

#### 一次运行周期的详细过程（结合代码示例）

在 `demo_event_loop_scheduling()` 函数中，我们可以观察到完整的调度过程：

```python
# 阶段1：创建任务
task_a = asyncio.create_task(task_with_yield("任务A", 3))
task_b = asyncio.create_task(task_with_yield("任务B", 2))
task_c = asyncio.create_task(task_with_timer("任务C", 0.1))
```

**`asyncio.create_task()` 做了什么？**
- 将协程包装成一个 `Task` 对象
- 将这个 Task 添加到事件循环的**就绪队列（Ready Queue）**
- 返回 Task 对象，可以稍后 `await`

**就绪队列此时的状态：**
```
[TaskA, TaskB, TaskC]  <-- 按创建顺序排队
```

---

### 2. 任务如何让出控制权

在 `task_with_yield()` 函数中：
```python
async def task_with_yield(name: str, steps: int) -> str:
    for i in range(steps):
        log(f"[{name}] 执行步骤 {i+1}/{steps}")
        await asyncio.sleep(0)  # <-- 关键：让出控制权
    return f"{name} completed"
```

**`await asyncio.sleep(0)` 的作用：**
1. 向事件循环注册一个"0秒后唤醒"的定时器
2. 当前任务**立即让出**事件循环的控制权
3. 任务被重新放入就绪队列的**末尾**

**调度过程示例：**
```
初始就绪队列: [TaskA, TaskB, TaskC]

循环周期1:
  → 取 TaskA 执行
  → TaskA 执行 step-1
  → TaskA 遇到 await asyncio.sleep(0)，让出控制权
  → TaskA 重新加入就绪队列末尾
  
就绪队列变为: [TaskB, TaskC, TaskA]

循环周期2:
  → 取 TaskB 执行
  → TaskB 执行 step-1
  → TaskB 遇到 await asyncio.sleep(0)，让出控制权
  → TaskB 重新加入就绪队列末尾
  
就绪队列变为: [TaskC, TaskA, TaskB]

...以此类推
```

---

### 3. 定时器与下一次唤醒的关系

在 `task_with_timer()` 函数中：
```python
async def task_with_timer(name: str, delay: float) -> str:
    log(f"[{name}] 开始，将等待 {delay} 秒")
    await asyncio.sleep(delay)  # <-- 注册定时器
    log(f"[{name}] 等待完成")
    return f"{name} completed"
```

**`await asyncio.sleep(delay)` 的完整流程：**

#### 步骤1：注册定时器
- 事件循环内部维护一个**定时器堆（Timer Heap）**
- 新定时器按"到时时间"排序插入堆中
- 最早到时的定时器在堆顶

#### 步骤2：让出控制权
- 当前任务从就绪队列移除
- 任务状态变为"等待定时器"

#### 步骤3：事件循环计算"下一次唤醒时间"
```python
# 伪代码
next_wakeup_time = None

if 定时器堆不为空:
    next_wakeup_time = 最早的定时器到时时间
    # 即：当前时间 + 最小的delay

if 有IO操作在等待:
    # IO可能随时就绪，不能无限等
    next_wakeup_time = min(next_wakeup_time, some_timeout)

if next_wakeup_time is None:
    # 没有定时器，也没有IO？那可能永久阻塞
    next_wakeup_time = infinity
```

#### 步骤4：阻塞等待（如果需要）
```python
# 伪代码
if 就绪队列为空:
    # 没有可以立即执行的任务
    # 阻塞直到：
    #   a) 某个定时器到时
    #   b) 某个IO操作完成
    #   c) 被其他机制唤醒（如 run_in_executor 的任务完成）
    
    sleep_duration = next_wakeup_time - current_time
    os.poll(timeout=sleep_duration)  # 或类似的系统调用
```

#### 步骤5：定时器到时，任务重新就绪
- 当系统时间达到定时器的到时时间
- 事件循环检查定时器堆，把已到期的定时器对应的任务
- 重新加入**就绪队列**
- 任务可以被再次调度执行

---

## 两种任务类型的对比

### IO密集型 vs CPU密集型

| 特性 | IO密集型 | CPU密集型 |
|------|----------|-----------|
| 典型操作 | 网络请求、文件读写、数据库查询 | 数学计算、数据处理、编解码 |
| 时间消耗 | 等待外部响应 | CPU计算 |
| 空闲时间 | 多（等待时CPU空闲） | 少（CPU持续忙碌） |
| asyncio适用性 | 非常适合 | 不适合直接用 |

---

### IO密集型任务：正确 vs 错误写法

#### ✅ 正确写法：使用异步IO

```python
async def io_task_async(name: str, delay: float) -> str:
    log(f"[{name}] 开始 (异步IO)")
    await asyncio.sleep(delay)  # ✅ 让出控制权
    log(f"[{name}] 完成")
    return f"{name} done"
```

**关键：** `asyncio.sleep()` 是非阻塞的，会让出事件循环。

**实际中的等价物：**
- `await aiohttp.get(url)` - 异步HTTP请求
- `await asyncio.open_connection()` - 异步网络连接
- `await aiomysql.connect()` - 异步数据库连接

#### ❌ 错误写法1：在async函数中用同步阻塞

```python
async def bad_async_task(name: str, delay: float) -> str:
    log(f"[{name}] 开始")
    time.sleep(delay)  # ❌ 阻塞！不会让出控制权
    log(f"[{name}] 完成")
    return f"{name} done"
```

**问题：**
- 虽然用了 `async def`，但 `time.sleep()` 是同步阻塞的
- 执行期间，事件循环完全被卡住
- 其他任务、定时器、IO事件都无法处理

**常见陷阱：**
```python
async def fetch_data(url):
    import requests
    response = requests.get(url)  # ❌ requests是同步库！
    return response.text
```

#### ❌ 错误写法2：同步函数"假装"异步

```python
def io_task_sync(name: str, delay: float) -> str:
    log(f"[{name}] 开始")
    time.sleep(delay)
    log(f"[{name}] 完成")
    return f"{name} done"

# 即使这样用，也不能真正并发
results = await asyncio.gather(
    loop.run_in_executor(None, io_task_sync, "A", 2),
    loop.run_in_executor(None, io_task_sync, "B", 1),
)
# 注意：上面虽然用了 gather，但每个 run_in_executor 是顺序 await 的
```

---

### CPU密集型任务：正确 vs 错误写法

#### ❌ 错误写法：直接在事件循环中运行

```python
async def blocking_cpu_task() -> float:
    log(f"[CPU任务] 开始")
    # ❌ 错误：CPU密集型任务直接运行
    result = cpu_heavy_work(5_000_000, "CPU任务")
    log(f"[CPU任务] 完成")
    return result
```

**问题（演示4中可观察到）：**
- 监控任务的心跳不是每秒一次
- CPU计算期间，事件循环完全被阻塞
- 定时器不准时，IO无响应

#### ✅ 正确写法：使用 run_in_executor

```python
async def non_blocking_cpu_task(executor: ThreadPoolExecutor) -> float:
    log(f"[CPU任务] 开始")
    loop = asyncio.get_running_loop()
    # ✅ 正确：把CPU任务提交到线程池
    result = await loop.run_in_executor(
        executor,
        cpu_heavy_work,
        5_000_000,
        "CPU任务"
    )
    log(f"[CPU任务] 完成")
    return result
```

**工作原理：**

```
事件循环线程 (MainThread)              线程池线程 (ThreadPoolExecutor-0_0)
─────────────────────────              ─────────────────────────────────────
     │
     ├─── loop.run_in_executor(...) ────>
     │                                    │
     │   (继续执行其他任务)                │   cpu_heavy_work(...)
     │   monitor_task() 打印心跳          │   (CPU密集计算)
     │   await asyncio.sleep(1)          │
     │   (让出控制权)                      │
     │                                    │
     <─── 任务完成，通过管道通知 ───────────
     │
     ├─── 继续处理结果
     │
```

**演示5中可观察到的现象：**
- 监控任务的心跳每秒一次，准时
- 事件循环保持响应
- CPU计算在线程池中"默默"进行

---

## 适配边界：什么时候用 run_in_executor？

### 规则1：IO密集型任务

| 情况 | 推荐做法 | 示例 |
|------|----------|------|
| 有对应的异步库 | 直接用异步库 | `aiohttp` 替代 `requests` |
| 没有异步库，但操作很快 | 可能可以直接用（但要小心） | 读取小文件 |
| 没有异步库，操作可能慢 | 用 `run_in_executor` | 调用第三方同步SDK |

### 规则2：CPU密集型任务

| 情况 | 推荐做法 | 原因 |
|------|----------|------|
| 计算时间 < 1ms | 可能可以直接用 | 阻塞时间可以忽略 |
| 计算时间 > 10ms | **必须**用 `run_in_executor` | 会明显影响事件循环响应 |
| 计算时间不确定 | 用 `run_in_executor` | 安全第一 |

### 规则3：简单判断方法

**问自己：这个函数在执行期间，CPU是在忙碌计算，还是在等待？**

- **在等待**（网络、磁盘、数据库）→ 这是IO密集型
  - 优先找异步库（aiohttp, aiomysql, aiofiles 等）
  - 没有异步库 → 考虑 `run_in_executor`

- **在计算**（循环、数学运算、数据处理）→ 这是CPU密集型
  - 计算量大 → **必须** `run_in_executor`
  - 计算量小 → 可以直接用，但要监控

### 代码中的判断示例

```python
async def process_data(data):
    # 判断1：这个操作是IO还是CPU？
    # response = requests.get(url)  # IO，但同步，应该用aiohttp或run_in_executor
    
    # 判断2：这个操作会阻塞多久？
    # result = heavy_calculation(data)  # CPU，可能很久，应该用run_in_executor
    
    # 判断3：有没有异步替代方案？
    # with open('file.txt') as f:  # 同步IO
    #     content = f.read()
    # 应该用 aiofiles 或者 run_in_executor
    
    pass
```

---

## 可观察的优化对比

### 对比1：asyncio.sleep vs time.sleep

**运行演示1和演示3，观察输出：**

| 指标 | asyncio.sleep (演示1) | time.sleep (演示3) |
|------|----------------------|-------------------|
| 总耗时 | ~3秒 | ~6秒 |
| 任务完成顺序 | 任务B(1s) → 任务A(2s) → 任务C(3s) | 任务A → 任务B → 任务C（顺序执行） |
| 事件循环状态 | 始终响应 | 每个任务期间完全阻塞 |

**时间线对比：**

```
asyncio.sleep (并发):
时间    0.0s    1.0s    2.0s    3.0s
        │       │       │       │
任务A   ├───────────────────────┤ (等待2s)
任务B   ├───────┤               (等待1s，先完成)
任务C   ├───────────────────────────────┤ (等待3s)
        │       │       │       │
        开始   任务B    任务A    任务C
             完成    完成     完成

time.sleep (串行):
时间    0.0s    2.0s    3.0s    6.0s
        │       │       │       │
任务A   ├───────┤               (阻塞2s)
任务B           ├───┤           (阻塞1s)
任务C               ├───────────┤ (阻塞3s)
        │       │       │       │
        开始   任务A    任务B    任务C
             完成    完成     完成
```

### 对比2：CPU任务直接运行 vs run_in_executor

**运行演示4和演示5，观察监控任务的心跳：**

| 指标 | 直接运行 (演示4) | run_in_executor (演示5) |
|------|-----------------|------------------------|
| 监控心跳间隔 | 不均匀，可能被延迟 | 均匀，每秒一次 |
| 事件循环响应 | CPU计算期间无响应 | 始终响应 |
| 线程使用 | 仅主线程 | 主线程 + 线程池线程 |

**关键观察点（看日志中的线程名）：**
- 演示4：`[MainThread]` 同时运行监控和CPU任务
- 演示5：`[MainThread]` 运行监控，`[ThreadPoolExecutor-0_0]` 运行CPU任务

---

## 各个演示的预期输出说明

### 演示1：异步IO并发 (asyncio.sleep)
```
[时间戳] [MainThread] 【演示1】异步IO并发 (asyncio.sleep)
[时间戳] [MainThread] 预期：3个任务几乎同时开始，总耗时≈3秒（不是6秒）
[时间戳] [MainThread] [任务A] 开始 (异步IO, 等待2.0秒)
[时间戳] [MainThread] [任务B] 开始 (异步IO, 等待1.0秒)
[时间戳] [MainThread] [任务C] 开始 (异步IO, 等待3.0秒)
... (约1秒后)
[时间戳] [MainThread] [任务B] 完成 (异步IO)
... (约1秒后)
[时间戳] [MainThread] [任务A] 完成 (异步IO)
... (约1秒后)
[时间戳] [MainThread] [任务C] 完成 (异步IO)
[时间戳] [MainThread] 总耗时: 3.xx秒
[时间戳] [MainThread] 观察：虽然总等待时间是6秒（2+1+3），但实际只花了约3秒！
```

### 演示3：async函数内误用同步阻塞
```
[时间戳] [MainThread] 【演示3】async函数内误用同步阻塞 (常见错误)
[时间戳] [MainThread] 预期：虽然用了async/await，但time.sleep会阻塞事件循环
[时间戳] [MainThread] [任务A] 开始 (假异步, time.sleep)
... (阻塞2秒，期间无任何输出)
[时间戳] [MainThread] [任务A] 完成 (假异步)
[时间戳] [MainThread] [任务B] 开始 (假异步, time.sleep)
... (阻塞1秒)
[时间戳] [MainThread] [任务B] 完成 (假异步)
[时间戳] [MainThread] [任务C] 开始 (假异步, time.sleep)
... (阻塞3秒)
[时间戳] [MainThread] [任务C] 完成 (假异步)
[时间戳] [MainThread] 总耗时: 6.xx秒
[时间戳] [MainThread] 关键区别：asyncio.sleep 会让出控制权，time.sleep 不会！
```

### 演示4：CPU密集型任务阻塞事件循环
```
[时间戳] [MainThread] 【演示4】CPU密集型任务阻塞事件循环
[时间戳] [MainThread] 预期：CPU任务运行时，事件循环无法处理其他任务
[时间戳] [MainThread] [监控] 心跳 1
[时间戳] [MainThread] [CPU任务] 开始 (将阻塞事件循环)
[时间戳] [MainThread] [CPU任务] 开始CPU计算 (5000000次循环)
... (CPU计算期间，监控任务无法执行)
[时间戳] [MainThread] [CPU任务] 完成CPU计算
[时间戳] [MainThread] [CPU任务] 完成
[时间戳] [MainThread] [监控] 心跳 2  <-- 注意：这里可能已经过了不止1秒
[时间戳] [MainThread] [监控] 心跳 3
...
[时间戳] [MainThread] 总耗时: x.xx秒
[时间戳] [MainThread] 观察：监控任务的心跳可能不是每秒一次，而是被CPU任务阻塞了
```

### 演示5：CPU密集型任务使用 run_in_executor
```
[时间戳] [MainThread] 【演示5】CPU密集型任务使用 run_in_executor (正确做法)
[时间戳] [MainThread] 预期：CPU任务在线程池中运行，事件循环保持响应
[时间戳] [MainThread] [监控] 心跳 1
[时间戳] [MainThread] [CPU任务] 开始 (使用executor，不会阻塞事件循环)
[时间戳] [ThreadPoolExecutor-0_0] [CPU任务] 开始CPU计算 (5000000次循环)
[时间戳] [MainThread] [监控] 心跳 2  <-- 准时！每秒一次
[时间戳] [MainThread] [监控] 心跳 3
[时间戳] [ThreadPoolExecutor-0_0] [CPU任务] 完成CPU计算
[时间戳] [MainThread] [CPU任务] 完成
[时间戳] [MainThread] [监控] 心跳 4
[时间戳] [MainThread] [监控] 心跳 5
[时间戳] [MainThread] 总耗时: 5.xx秒
[时间戳] [MainThread] 观察：监控任务的心跳应该是每秒一次，事件循环保持响应
```

### 演示6：事件循环调度机制
```
[时间戳] [MainThread] 【演示6】事件循环调度机制
[时间戳] [MainThread] 展示：任务排队、控制权让出、定时器与唤醒的关系

--- 阶段1：创建并调度任务 ---
[时间戳] [MainThread] 说明：asyncio.create_task() 会把任务加入事件循环的就绪队列

--- 阶段2：等待所有任务完成 ---
[时间戳] [MainThread] 说明：事件循环会按顺序调度就绪队列中的任务
[时间戳] [MainThread] 调度规则：
...

[时间戳] [MainThread] [任务A] 执行步骤 1/3
[时间戳] [MainThread] [任务B] 执行步骤 1/2
[时间戳] [MainThread] [任务C] 开始，将等待 0.1 秒
[时间戳] [MainThread] [任务A] 执行步骤 2/3
[时间戳] [MainThread] [任务B] 执行步骤 2/2
[时间戳] [MainThread] [任务A] 执行步骤 3/3
... (0.1秒后)
[时间戳] [MainThread] [任务C] 等待完成

[时间戳] [MainThread] 任务执行顺序记录: ['任务A-step-1', '任务B-step-1', '任务A-step-2', '任务B-step-2', '任务A-step-3', '任务C-woke']
```

---

## 参考实现

**运行命令：**
```bash
python asyncio_demo.py
```

**脚本功能：**
- **演示1**：使用 `asyncio.sleep` 的异步IO并发，展示3个任务总耗时≈3秒（而非6秒）
- **演示3**：在async函数中误用 `time.sleep` 的反例，展示阻塞导致总耗时≈6秒
- **演示4**：CPU密集型任务直接运行在事件循环中，展示监控心跳被阻塞的现象
- **演示5**：CPU密集型任务使用 `run_in_executor` 放到线程池，展示监控心跳保持每秒一次
- **演示6**：事件循环调度机制演示，展示任务如何通过 `await asyncio.sleep(0)` 让出控制权，以及定时器与任务唤醒的关系

**关键观察点：**
1. 对比演示1和演示3的总耗时，理解 `asyncio.sleep` 与 `time.sleep` 的本质区别
2. 对比演示4和演示5的监控心跳间隔，理解为什么CPU密集型任务需要 `run_in_executor`
3. 观察演示6的任务执行顺序，理解事件循环如何调度就绪队列中的任务
4. 注意日志中的线程名（`MainThread` vs `ThreadPoolExecutor-*`），理解 `run_in_executor` 的工作机制

---

## 总结

### asyncio 的核心思想

1. **单线程协作式多任务**
   - 所有协程都在**同一个线程**（事件循环线程）中运行
   - 任务之间通过 `await` **主动让出**控制权
   - 不是抢占式，是协作式

2. **事件循环的职责**
   - 维护就绪队列、定时器堆、IO等待列表
   - 调度任务执行
   - 处理定时器到时
   - 处理IO事件完成
   - 计算下一次唤醒时间

3. **两种阻塞的区别**

| 阻塞类型 | 示例 | 对事件循环的影响 | 解决方案 |
|----------|------|------------------|----------|
| **同步阻塞** | `time.sleep()`, `requests.get()` | ❌ 完全卡住，无法处理任何事情 | 用异步库，或 `run_in_executor` |
| **异步等待** | `await asyncio.sleep()`, `await aiohttp.get()` | ✅ 让出控制权，继续处理其他任务 | 这是正确用法 |

### 最佳实践检查清单

✅ **写async代码前问自己：**
- [ ] 这个函数内部有没有阻塞调用？
- [ ] 如果有，有没有异步替代方案？
- [ ] 如果没有异步替代方案，是否需要用 `run_in_executor`？
- [ ] 这个函数是IO密集型还是CPU密集型？
- [ ] 如果是CPU密集型，计算量有多大？

✅ **代码审查要点：**
- [ ] 检查 `async def` 函数内部是否有 `time.sleep()`、同步IO调用
- [ ] 检查CPU密集型计算是否直接运行在事件循环中
- [ ] 确认 `run_in_executor` 的使用场景是否正确
- [ ] 确认是否有对应的异步库可以替代同步调用

✅ **调试技巧：**
- [ ] 在关键位置打印线程名（如示例中的 `log()` 函数）
- [ ] 添加"心跳"任务来监控事件循环是否被阻塞
- [ ] 对比 `asyncio.sleep` 和 `time.sleep` 的行为差异
- [ ] 观察总耗时是否符合预期（并发应该比串行快）
