# -*- coding: utf-8 -*-
"""网络韧性层：线程级硬超时（防接口卡死）+ 指数退避重试。

线程级超时原因：akshare/requests 偶发挂起无法中断，daemon线程超时后
直接放弃不阻塞进程退出。
"""
import threading
import time


class NetworkTimeout(Exception):
    pass


def call_with_timeout(fn, args=(), kwargs=None, timeout: float = 30.0):
    """在线程里执行fn，超时抛NetworkTimeout（线程自身daemon化放弃）。"""
    box = {}

    def runner():
        try:
            box["ok"] = fn(*args, **(kwargs or {}))
        except Exception as e:  # noqa: BLE001 - 原样传递给主线程
            box["err"] = e

    t = threading.Thread(target=runner, daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        raise NetworkTimeout(f"调用超时({timeout}s): {getattr(fn, '__name__', fn)}")
    if "err" in box:
        raise box["err"]
    if "ok" not in box:
        raise NetworkTimeout("调用无返回")
    return box["ok"]


def robust_call(fn, args=(), kwargs=None, timeout: float = 30.0,
                retries: int = 3, base_delay: float = 1.0,
                silent: bool = False):
    """超时+重试组合；全部失败返回None（fetcher负责降级到备源/demo）。"""
    kwargs = kwargs or {}
    last_err = None
    for i in range(max(1, retries)):
        try:
            return call_with_timeout(fn, args=args, kwargs=kwargs, timeout=timeout)
        except Exception as e:  # noqa: BLE001
            last_err = e
            if i < retries - 1:
                time.sleep(base_delay * (2 ** i))
    if not silent:
        print(f"[data] 调用失败({getattr(fn, '__name__', fn)}): {last_err}")
    return None
