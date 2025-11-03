#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
将 Excel (.xlsx) 人工成绩文件预处理为 DBF 文件，供 scripts/import_manual.py 使用。

输入：/home/lzx/lib/xm/test.xlsx
输出：项目根目录 data/Z13GS2.dbf

Excel 列：保密号、科目、题目、分数、分点
DBF 列：ksh, mh, zgtzf, T13-15, t13_1, t14_1, t15_1, T16, t16_1, T17, t17_1, T18, t18_1, qk

规则：
- 保密号 -> ksh（字符串）
- mh 从 0 开始计数（字符串）
- zgtzf 为该保密号的分数总和（四题之和；若缺失则为 0.00）
- 题目为 T13-15 的行：
  - T13-15 列写该行的分数
  - 分点形如 "1(0,0,0)"，括号内三值依次写入 t13_1、t14_1、t15_1
- 题目为 T16/T17/T18 的行：
  - 对应 T16/T17/T18 列写该行的分数
  - 分点形如 "1(15)"，括号内一值写入 t16_1/t17_1/t18_1
- qk 一律为 0
- 列名大小写与 import_manual.py 解析规则保持一致（T* 大写，t* 小写，ksh/mh/zgtzf/qk 小写）

注意：本脚本自带简易 DBF 写出实现（dBase III），字段名按给定大小写写入。
"""

import os
import re
import sys
from pathlib import Path
from typing import List, Dict, Any

import pandas as pd

PROJECT_ROOT = Path(__file__).parent.parent
INPUT_XLSX = Path('/home/lzx/lib/xm/test.xlsx')
OUTPUT_DIR = PROJECT_ROOT / 'data'
OUTPUT_DBF = OUTPUT_DIR / 'Z13GS2.dbf'


def _build_dbf_bytes(columns: List[tuple], rows: List[Dict[str, Any]], encoding: str = 'gbk') -> bytes:
    """
    生成一个简单的 dBase III (DBF) 文件字节。

    Args:
        columns: 列定义列表 [(name, type, size, decimal)]，type: 'C'|'N'|'L'
        rows: 行数据列表 [dict]
        encoding: 字符串字段编码（默认 gbk）

    Returns:
        bytes: DBF 文件内容
    """
    import io
    import struct
    from datetime import datetime

    # 记录长度（删除标记 + 字段长度之和）
    record_len = 1 + sum(col[2] for col in columns)

    # 计算每个字段的偏移（address）
    offsets: List[int] = []
    cur = 1  # 记录首字节为删除标记
    for _, _, size, _ in columns:
        offsets.append(cur)
        cur += size

    # 头与记录长度
    field_desc_len = 32
    header_len = 32 + field_desc_len * len(columns) + 1

    buf = io.BytesIO()

    # 文件头（dBASE III）
    version = 0x03
    today = datetime.today()
    year = today.year - 1900
    header = struct.pack(
        '<BBBBIHH20x',
        version,
        year,
        today.month,
        today.day,
        len(rows),
        header_len,
        record_len,
    )
    buf.write(header)

    # 字段描述：严格32字节结构 <11scI BB 14x>
    for (name, ftype, size, dec), addr in zip(columns, offsets):
        # dBASE 限制字段名最多 11 字节，这里保留原大小写
        name_bytes = (name[:11]).encode('ascii', errors='ignore')
        name_padded = name_bytes + b'\x00' * (11 - len(name_bytes))
        field = struct.pack(
            '<11scIBB14x',
            name_padded,
            ftype.encode('ascii'),
            addr,
            size,
            dec,
        )
        buf.write(field)

    # 头部结束标记
    buf.write(b'\r')

    def encode_field(value, ftype, size, dec):
        if ftype == 'C':
            text = '' if value is None else str(value)
            raw = text.encode(encoding, errors='ignore')[:size]
            return raw.ljust(size, b' ')
        if ftype == 'N':
            if value is None:
                s = ''.rjust(size, ' ')
            else:
                if (dec or 0) > 0 and isinstance(value, (float, int)):
                    fmt = f'{{:>{size}.{dec}f}}'
                    s = fmt.format(float(value))
                else:
                    s = f"{value}".rjust(size, ' ')
                if len(s) > size:
                    s = s[:size]
            return s.encode('ascii', errors='ignore')
        if ftype == 'L':
            ch = b'?' if value is None else (b'T' if bool(value) else b'F')
            return ch
        return b' ' * size

    # 记录
    for r in rows:
        buf.write(b' ')  # 未删除标记
        for name, ftype, size, dec in columns:
            v = r.get(name)
            buf.write(encode_field(v, ftype, size, dec))

    # 文件结束标记
    buf.write(b'\x1A')
    return buf.getvalue()


def parse_points(s: Any) -> List[float]:
    """从分点字符串中解析括号内的数字序列，返回浮点列表。"""
    if s is None:
        return []
    try:
        s = str(s)
    except Exception:
        return []
    m = re.search(r'\(([^)]*)\)', s)
    if not m:
        return []
    inner = m.group(1)
    parts = [p.strip() for p in inner.split(',') if p.strip() != '']
    vals: List[float] = []
    for p in parts:
        try:
            vals.append(float(p))
        except Exception:
            vals.append(0.0)
    return vals


def main():
    # 读取 Excel
    if not INPUT_XLSX.exists():
        print(f'输入文件不存在: {INPUT_XLSX}')
        sys.exit(1)

    df = pd.read_excel(INPUT_XLSX, dtype={'保密号': str, '题目': str}, engine='openpyxl')
    # 规范列名
    if '保密号' not in df.columns or '题目' not in df.columns:
        print('Excel 缺少必要列：保密号 或 题目')
        sys.exit(1)
    if '分数' not in df.columns:
        df['分数'] = 0.0
    if '分点' not in df.columns:
        df['分点'] = None

    # 以保密号聚合
    secrets = list(dict.fromkeys(df['保密号'].astype(str)))

    rows_out: List[Dict[str, Any]] = []
    for idx, ksh in enumerate(secrets):
        row = {
            'ksh': ksh,
            'mh': str(idx),
            'zgtzf': 0.0,
            'T13-15': None,
            't13_1': None,
            't14_1': None,
            't15_1': None,
            'T16': None,
            't16_1': None,
            'T17': None,
            't17_1': None,
            'T18': None,
            't18_1': None,
            'qk': 0,
        }

        sub = df[df['保密号'].astype(str) == ksh]
        total_sum = 0.0
        for _, rec in sub.iterrows():
            q = str(rec.get('题目', '')).strip()
            score = rec.get('分数', None)
            try:
                score_val = float(score) if score is not None else None
            except Exception:
                score_val = None
            points = parse_points(rec.get('分点', None))

            if q == 'T13-15':
                row['T13-15'] = score_val
                if len(points) >= 3:
                    row['t13_1'] = points[0]
                    row['t14_1'] = points[1]
                    row['t15_1'] = points[2]
                elif len(points) == 2:
                    row['t13_1'] = points[0]
                    row['t14_1'] = points[1]
                elif len(points) == 1:
                    row['t13_1'] = points[0]
                if score_val is not None:
                    total_sum += score_val
            elif q == 'T16':
                row['T16'] = score_val
                if len(points) >= 1:
                    row['t16_1'] = points[0]
                if score_val is not None:
                    total_sum += score_val
            elif q == 'T17':
                row['T17'] = score_val
                if len(points) >= 1:
                    row['t17_1'] = points[0]
                if score_val is not None:
                    total_sum += score_val
            elif q == 'T18':
                row['T18'] = score_val
                if len(points) >= 1:
                    row['t18_1'] = points[0]
                if score_val is not None:
                    total_sum += score_val
            else:
                pass
        row['zgtzf'] = round(total_sum, 2)
        rows_out.append(row)

    # 列定义
    columns = [
        ('ksh', 'C', 32, 0),
        ('mh', 'C', 32, 0),
        ('zgtzf', 'N', 10, 2),
        ('T13-15', 'N', 10, 2),
        ('t13_1', 'N', 10, 2),
        ('t14_1', 'N', 10, 2),
        ('t15_1', 'N', 10, 2),
        ('T16', 'N', 10, 2),
        ('t16_1', 'N', 10, 2),
        ('T17', 'N', 10, 2),
        ('t17_1', 'N', 10, 2),
        ('T18', 'N', 10, 2),
        ('t18_1', 'N', 10, 2),
        ('qk', 'N', 3, 0),
    ]

    # 写出 DBF
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    content = _build_dbf_bytes(columns, rows_out, encoding='gbk')
    with open(OUTPUT_DBF, 'wb') as f:
        f.write(content)
    print(f'已生成 DBF 文件: {OUTPUT_DBF}，记录数: {len(rows_out)}')


if __name__ == '__main__':
    main()