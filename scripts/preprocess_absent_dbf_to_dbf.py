#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
将缺考 DBF（字段：kmh, ksh, km）转换/追加为 import_manual.py 可读取的标准 DBF：

输出列：
ksh, mh, zgtzf, T13-15, t13_1, t14_1, t15_1, T16, t16_1, T17, t17_1, T18, t18_1, qk

规则：
- ksh 直接沿用缺考文件的 ksh；
- mh 从指定起点开始递增（默认 18331），也可自动对齐现有输出文件记录数；
- 所有分数字段置 0.00；zgtzf=0.00；qk=1（缺考标记）。

用法示例：
1) 仅生成缺考版（不追加）：
   python scripts/preprocess_absent_dbf_to_dbf.py -i /path/to/absent.dbf -o data/Z13GS2_absent.dbf -s 18331

2) 追加到现有 data/Z13GS2.dbf（自动对齐 mh 起点为现有记录数）：
   python scripts/preprocess_absent_dbf_to_dbf.py -i /path/to/absent.dbf -o data/Z13GS2.dbf --append

注意：import_manual.py 每次导入会清空 exam_id 对应的 manual_students 和 manual_scores 后重导，
如需合并现有数据与缺考数据，请先生成/追加到同一个 Z13GS2.dbf 再运行 import_manual.py。
"""

import argparse
from pathlib import Path
from typing import List, Dict, Any

from dbfread import DBF


def _build_dbf_bytes(columns: List[tuple], rows: List[Dict[str, Any]], encoding: str = 'gbk') -> bytes:
    """生成 dBase III (DBF) 文件字节，字段头 32字节结构：<11scIBB14x>。"""
    import io
    import struct
    from datetime import datetime

    record_len = 1 + sum(col[2] for col in columns)
    # 计算字段偏移（记录内地址）
    offsets: List[int] = []
    cur = 1
    for _, _, size, _ in columns:
        offsets.append(cur)
        cur += size

    field_desc_len = 32
    header_len = 32 + field_desc_len * len(columns) + 1

    buf = io.BytesIO()

    # 文件头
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

    # 字段头
    for (name, ftype, size, dec), addr in zip(columns, offsets):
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

    for r in rows:
        buf.write(b' ')  # 未删除
        for name, ftype, size, dec in columns:
            v = r.get(name)
            buf.write(encode_field(v, ftype, size, dec))

    buf.write(b'\x1A')
    return buf.getvalue()


def load_existing_rows(output_path: Path, encoding: str = 'gbk') -> List[Dict[str, Any]]:
    """读取现有输出 DBF 的所有行，若不存在则返回空列表。"""
    if not output_path.exists():
        return []
    table = DBF(str(output_path), encoding=encoding)
    rows: List[Dict[str, Any]] = []
    for row in table:
        rows.append(dict(row))
    return rows


def main():
    parser = argparse.ArgumentParser(description='将缺考 DBF 转换/追加为 import_manual 可读取的标准 DBF')
    parser.add_argument('-i', '--input', required=True, help='缺考 DBF 路径（包含 kmh, ksh, km 列）')
    parser.add_argument('-o', '--output', default=str(Path('data') / 'Z13GS2.dbf'), help='输出 DBF 路径，默认 data/Z13GS2.dbf')
    parser.add_argument('-s', '--start-mh', type=int, default=18331, help='mh 起始值（默认 18331）')
    parser.add_argument('--append', action='store_true', help='若输出文件存在，则在其后追加缺考数据（自动计算 mh 起点）')
    parser.add_argument('--encoding', default='gbk', help='DBF 文本编码，默认 gbk')
    args = parser.parse_args()

    input_path = Path(args.input)
    output_path = Path(args.output)

    if not input_path.exists():
        raise FileNotFoundError(f'缺考 DBF 不存在: {input_path}')

    # 输出列定义（与 import_manual 一致）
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

    # 读取现有输出（若 append）
    existing_rows = load_existing_rows(output_path, encoding=args.encoding) if args.append else []
    start_mh = len(existing_rows) if args.append else args.start_mh

    # 读取缺考 DBF（字段大小写不确定，转小写访问）
    absent_table = DBF(str(input_path), encoding=args.encoding, lowernames=True)

    new_rows: List[Dict[str, Any]] = []
    cur_mh = start_mh
    for row in absent_table:
        ksh = str(row.get('ksh') or row.get('KSH') or '').strip()
        if not ksh:
            continue
        out = {
            'ksh': ksh,
            'mh': str(cur_mh),
            'zgtzf': 0.0,
            'T13-15': 0.0,
            't13_1': 0.0,
            't14_1': 0.0,
            't15_1': 0.0,
            'T16': 0.0,
            't16_1': 0.0,
            'T17': 0.0,
            't17_1': 0.0,
            'T18': 0.0,
            't18_1': 0.0,
            'qk': 1,
        }
        new_rows.append(out)
        cur_mh += 1

    # 合并并写出
    all_rows = existing_rows + new_rows
    output_path.parent.mkdir(parents=True, exist_ok=True)
    content = _build_dbf_bytes(columns, all_rows, encoding=args.encoding)
    with open(output_path, 'wb') as f:
        f.write(content)

    print(f'已写出: {output_path}，原有记录={len(existing_rows)}，追加缺考={len(new_rows)}，总记录={len(all_rows)}，mh起点={start_mh}')


if __name__ == '__main__':
    main()