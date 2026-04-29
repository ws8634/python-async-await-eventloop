#!/usr/bin/env python3
"""
asyncio 事件循环演示脚本
展示并发vs阻塞、IO密集型vs CPU密集型任务的不同表现
"""

import asyncio
import time
import threading
from concurrent.futures import ThreadPoolExecutor


def log(msg: str) -> None:
    """带时间戳的日志输出"""
    timestamp = time.strftime("%H:%M:%S")
    thread_name = threading.current_thread().name
    print(f"[{timestamp}] [{thread_name}] {msg}")


# ==================== 第一部分：IO密集型任务对比 ====================

async def io_task_async(name: str, delay: float) -> str:
    """
    异步IO任务 - 使用 asyncio.sleep
    这是真正的异步IO等待，会让出事件循环控制权
    """
    log(f"[{name}] 开始 (异步IO, 等待{delay}秒)")
    await asyncio.sleep(delay)
    log(f"[{name}] 完成 (异步IO)")
    return f"{name} done"


def io_task_sync(name: str, delay: float) -> str:
    """
    同步IO任务 - 使用 time.sleep
    这会阻塞整个事件循环，其他协程无法执行
    """
    log(f"[{name}] 开始 (同步IO, 等待{delay}秒)")
    time.sleep(delay)
    log(f"[{name}] 完成 (同步IO)")
    return f"{name} done"


async def demo_io_async() -> None:
    """
    演示：异步IO并发
    使用 asyncio.gather 并发运行多个异步IO任务
    """
    log("=" * 50)
    log("【演示1】异步IO并发 (asyncio.sleep)")
    log("预期：3个任务几乎同时开始，总耗时≈3秒（不是6秒）")
    log("=" * 50)
    
    start = time.time()
    
    tasks = [
        io_task_async("任务A", 2.0),
        io_task_async("任务B", 1.0),
        io_task_async("任务C", 3.0),
    ]
    
    results = await asyncio.gather(*tasks)
    
    elapsed = time.time() - start
    log(f"所有任务完成，结果: {results}")
    log(f"总耗时: {elapsed:.2f}秒")
    log(f"观察：虽然总等待时间是6秒（2+1+3），但实际只花了约3秒！")
    log("")


async def demo_io_sync() -> None:
    """
    演示：同步IO阻塞
    使用 time.sleep，会阻塞整个事件循环
    """
    log("=" * 50)
    log("【演示2】同步IO阻塞 (time.sleep)")
    log("预期：任务依次执行，总耗时=6秒（2+1+3）")
    log("=" * 50)
    
    start = time.time()
    
    # 注意：这里虽然用了asyncio.gather，但任务内部是同步阻塞的
    # 实际上并不能真正并发
    loop = asyncio.get_running_loop()
    results = [
        await loop.run_in_executor(None, io_task_sync, "任务A", 2.0),
        await loop.run_in_executor(None, io_task_sync, "任务B", 1.0),
        await loop.run_in_executor(None, io_task_sync, "任务C", 3.0),
    ]
    
    elapsed = time.time() - start
    log(f"所有任务完成，结果: {results}")
    log(f"总耗时: {elapsed:.2f}秒")
    log(f"观察：每个任务阻塞了事件循环，必须等待前一个完成")
    log("")


async def demo_io_vs_async_blocking() -> None:
    """
    演示：在async函数中误用同步阻塞
    这是最常见的错误模式
    """
    log("=" * 50)
    log("【演示3】async函数内误用同步阻塞 (常见错误)")
    log("预期：虽然用了async/await，但time.sleep会阻塞事件循环")
    log("=" * 50)
    
    async def bad_async_task(name: str, delay: float) -> str:
        """这是一个"假"异步函数 - 内部用了阻塞调用"""
        log(f"[{name}] 开始 (假异步, time.sleep)")
        time.sleep(delay)  # ❌ 错误：在async函数中使用阻塞调用
        log(f"[{name}] 完成 (假异步)")
        return f"{name} done"
    
    start = time.time()
    
    tasks = [
        bad_async_task("任务A", 2.0),
        bad_async_task("任务B", 1.0),
        bad_async_task("任务C", 3.0),
    ]
    
    results = await asyncio.gather(*tasks)
    
    elapsed = time.time() - start
    log(f"所有任务完成，结果: {results}")
    log(f"总耗时: {elapsed:.2f}秒")
    log(f"观察：虽然用了asyncio.gather，但每个任务都阻塞了事件循环")
    log(f"关键区别：asyncio.sleep 会让出控制权，time.sleep 不会！")
    log("")


# ==================== 第二部分：CPU密集型任务对比 ====================

def cpu_heavy_work(iterations: int, name: str) -> float:
    """
    CPU密集型任务 - 纯计算
    这类任务不等待IO，会一直占用CPU
    """
    log(f"[{name}] 开始CPU计算 ({iterations}次循环)")
    result = 0.0
    for i in range(iterations):
        result += (i ** 0.5)  # 一些计算密集型操作
    log(f"[{name}] 完成CPU计算")
    return result


async def demo_cpu_blocking() -> None:
    """
    演示：CPU密集型任务直接在事件循环中运行
    这会阻塞事件循环，其他任务无法响应
    """
    log("=" * 50)
    log("【演示4】CPU密集型任务阻塞事件循环")
    log("预期：CPU任务运行时，事件循环无法处理其他任务")
    log("=" * 50)
    
    async def monitor_task() -> None:
        """监控任务 - 每秒打印一次，看看是否被阻塞"""
        for i in range(5):
            log(f"[监控] 心跳 {i+1}")
            await asyncio.sleep(1.0)
    
    async def blocking_cpu_task() -> float:
        """直接在事件循环中运行CPU密集型任务"""
        log(f"[CPU任务] 开始 (将阻塞事件循环)")
        # ❌ 错误：CPU密集型任务不应该直接在事件循环中运行
        result = cpu_heavy_work(5_000_000, "CPU任务")
        log(f"[CPU任务] 完成")
        return result
    
    start = time.time()
    
    # 同时运行监控任务和CPU任务
    # 但CPU任务会阻塞事件循环，监控任务无法正常工作
    results = await asyncio.gather(
        monitor_task(),
        blocking_cpu_task(),
    )
    
    elapsed = time.time() - start
    log(f"总耗时: {elapsed:.2f}秒")
    log(f"观察：监控任务的心跳可能不是每秒一次，而是被CPU任务阻塞了")
    log(f"问题：CPU密集型任务不应该直接运行在事件循环线程中")
    log("")


async def demo_cpu_with_executor() -> None:
    """
    演示：CPU密集型任务使用 run_in_executor
    这是正确的做法 - 把CPU任务放到线程池/进程池中
    """
    log("=" * 50)
    log("【演示5】CPU密集型任务使用 run_in_executor (正确做法)")
    log("预期：CPU任务在线程池中运行，事件循环保持响应")
    log("=" * 50)
    
    async def monitor_task() -> None:
        """监控任务 - 每秒打印一次"""
        for i in range(5):
            log(f"[监控] 心跳 {i+1}")
            await asyncio.sleep(1.0)
    
    async def non_blocking_cpu_task(executor: ThreadPoolExecutor) -> float:
        """使用 run_in_executor 运行CPU密集型任务"""
        log(f"[CPU任务] 开始 (使用executor，不会阻塞事件循环)")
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
    
    start = time.time()
    
    # 创建线程池
    with ThreadPoolExecutor(max_workers=2) as executor:
        # 同时运行监控任务和CPU任务
        # 这次CPU任务不会阻塞事件循环
        results = await asyncio.gather(
            monitor_task(),
            non_blocking_cpu_task(executor),
        )
    
    elapsed = time.time() - start
    log(f"总耗时: {elapsed:.2f}秒")
    log(f"观察：监控任务的心跳应该是每秒一次，事件循环保持响应")
    log(f"关键：run_in_executor 把CPU任务放到了其他线程，事件循环线程不被阻塞")
    log("")


# ==================== 第三部分：事件循环调度机制演示 ====================

async def demo_event_loop_scheduling() -> None:
    """
    演示：事件循环的调度机制
    展示任务如何排队、如何让出控制权
    """
    log("=" * 50)
    log("【演示6】事件循环调度机制")
    log("展示：任务排队、控制权让出、定时器与唤醒的关系")
    log("=" * 50)
    
    task_results = []
    
    async def task_with_yield(name: str, steps: int) -> str:
        """
        一个会多次让出控制权的任务
        使用 await asyncio.sleep(0) 主动让出
        """
        for i in range(steps):
            log(f"[{name}] 执行步骤 {i+1}/{steps}")
            task_results.append(f"{name}-step-{i+1}")
            # await asyncio.sleep(0) 会立即让出控制权给其他准备好的任务
            # 这类似于协作式多任务中的"yield"
            await asyncio.sleep(0)
        return f"{name} completed"
    
    async def task_with_timer(name: str, delay: float) -> str:
        """
        一个使用定时器的任务
        展示 asyncio.sleep(delay) 如何注册定时器
        """
        log(f"[{name}] 开始，将等待 {delay} 秒")
        # asyncio.sleep(delay) 会：
        # 1. 向事件循环注册一个定时器
        # 2. 让出控制权
        # 3. 当定时器到时，任务被标记为"准备好"，重新加入调度队列
        await asyncio.sleep(delay)
        log(f"[{name}] 等待完成")
        task_results.append(f"{name}-woke")
        return f"{name} completed"
    
    log("\n--- 阶段1：创建并调度任务 ---")
    log("说明：asyncio.create_task() 会把任务加入事件循环的就绪队列")
    
    task_a = asyncio.create_task(task_with_yield("任务A", 3))
    task_b = asyncio.create_task(task_with_yield("任务B", 2))
    task_c = asyncio.create_task(task_with_timer("任务C", 0.1))
    
    log("\n--- 阶段2：等待所有任务完成 ---")
    log("说明：事件循环会按顺序调度就绪队列中的任务")
    log("调度规则：")
    log("  1. 每次从就绪队列取一个任务执行")
    log("  2. 任务遇到 await 时让出控制权")
    log("  3. 如果是 await asyncio.sleep(0)，任务重新加入就绪队列末尾")
    log("  4. 如果是 await asyncio.sleep(delay)，任务注册定时器，暂时离开就绪队列")
    log("  5. 定时器到时，任务重新加入就绪队列")
    
    await asyncio.gather(task_a, task_b, task_c)
    
    log(f"\n任务执行顺序记录: {task_results}")
    log("")
    log("事件循环一次运行周期的调度过程：")
    log("  1. 检查就绪队列中有哪些任务")
    log("  2. 选择一个任务执行（通常是FIFO，但实现可能优化）")
    log("  3. 任务执行到下一个 await 点，让出控制权")
    log("  4. 检查有没有已到期的定时器，把对应任务加入就绪队列")
    log("  5. 检查有没有已完成的IO操作，把对应任务加入就绪队列")
    log("  6. 计算下一次唤醒时间（最近的定时器到时时间）")
    log("  7. 如果就绪队列为空，阻塞等待直到下一个定时器到时或有IO事件")
    log("  8. 重复以上步骤")
    log("")
    log("定时器与唤醒的关系：")
    log("  - asyncio.sleep(delay) 本质是注册一个 future + 定时器")
    log("  - 事件循环的'下一次唤醒时间' = 所有定时器中最早的到时时间")
    log("  - 如果没有定时器且没有IO，事件循环可能永久阻塞")
    log("  - run_in_executor 的任务完成时，会通过某种机制（如管道写入）唤醒事件循环")
    log("")


# ==================== 主入口 ====================

async def main() -> None:
    """主函数 - 运行所有演示"""
    log("=" * 60)
    log("asyncio 事件循环演示")
    log("=" * 60)
    log("")
    
    # IO密集型对比
    await demo_io_async()
    await demo_io_vs_async_blocking()
    
    # CPU密集型对比
    await demo_cpu_blocking()
    await demo_cpu_with_executor()
    
    # 事件循环调度机制
    await demo_event_loop_scheduling()
    
    log("=" * 60)
    log("所有演示完成")
    log("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
