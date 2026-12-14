# EXT-01-C0 · 2026-12-14 · offline research modification (AGPL-3.0)
"""数据加载：M15 K 线 + tick。时间对齐、tick 价格还原。"""
from __future__ import annotations
import functools
import numpy as np
import pandas as pd
from . import config as C

# 实盘钩子：设为 callable(m15_close_time_s, n) -> DataFrame 时，
# h1_closed_before 改从它取 H1（例如币安实时 K 线）。回测时保持 None。
H1_PROVIDER = None


def replay_market():
    return None

def load_m15():
    raise RuntimeError("local history disabled")

def load_h1():
    raise RuntimeError("closed input required")

def ticks_in_bar(*args, **kwargs):
    raise RuntimeError("tick archive disabled")

def _ema(close: pd.Series, n: int) -> pd.Series:
    """EMA。递推只依赖过去的收盘价，无未来函数。
    第 i 根的值只用到 close[0..i]。"""
    return close.ewm(span=n, adjust=False, min_periods=n).mean()


def h1_closed_before(m15_time_s: int, n: int | None = None) -> pd.DataFrame:
    """取在给定 M15 时间点之前"已经完整收盘"的 H1，最近 n 根。
    防未来函数：只要 close_time <= m15_time_s 的 H1（当前还在走的那根 H1 不给）。
    m15_time_s 用该 M15 根的收盘时间(time+900)判断。
    实盘时设置 H1_PROVIDER 钩子，改从实时行情取。"""
    if H1_PROVIDER is not None:
        return H1_PROVIDER(m15_time_s, n)
    h = load_h1()
    closed = h[h["close_time"] <= m15_time_s]
    if n:
        closed = closed.tail(n)
    return closed.reset_index(drop=True)


def _atr(df: pd.DataFrame, n: int) -> pd.Series:
    """Wilder ATR。"""
    h, l, c = df["high"], df["low"], df["close"]
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1.0 / n, adjust=False, min_periods=n).mean()


def is_train(ts: int) -> bool:
    return ts < C.TRAIN_END


def is_test(ts: int) -> bool:
    return ts >= C.TEST_START


