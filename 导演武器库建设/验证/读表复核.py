"""另用 openpyxl 从读表端检查回填副本，不保存或重新计算公式。"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter


BASE=Path(__file__).resolve().parents[1]


def verify(target):
    src=BASE/'建设与验收台账.xlsx'
    assert target.resolve()!=src.resolve()
    old,new=[openpyxl.load_workbook(path,data_only=False) for path in (src,target)]
    assert len(old.sheetnames)==11 and old.sheetnames==new.sheetnames
    totals=Counter()
    pages={}
    for pos,title in enumerate(old.sheetnames):
        a,b=old[title],new[title]
        n=b.max_column
        assert b.max_row==a.max_row and n==a.max_column+2
        assert a.freeze_panes==b.freeze_panes and not b.sheet_state=='hidden'
        for row in a:
            for cell in row:
                if cell.value is not None:
                    other=b[cell.coordinate]
                    assert other.value==cell.value and (cell.data_type=='f')==(other.data_type=='f'),(title,cell.coordinate)
                    totals['原有非空']+=1
                    if cell.data_type=='f':
                        totals['原公式']+=1
                if cell.hyperlink:
                    assert b[cell.coordinate].hyperlink.location==cell.hyperlink.location
        for i in range(1,b.max_row+1):
            for j in range(1,n+1):
                c=b.cell(i,j)
                if c.value is not None and (j>a.max_column or a.cell(i,j).value is None):
                    assert c.data_type=='s' and str(c.value).strip()
                    totals['新增及补写']+=1
        if pos==0:
            for i,s in enumerate(new.sheetnames[1:],6):
                col=get_column_letter(new[s].max_column-1)
                assert b.cell(i,n-1).hyperlink.location==f"'{s}'!{col}3"
                totals['复验导航']+=1
            continue
        assert b.auto_filter.ref==f'A3:{get_column_letter(n)}{b.max_row}'
        assert b.cell(3,n-1).value=='本次复验' and b.cell(3,n).value=='证据位置'
        assert b.column_dimensions[get_column_letter(n)].width>=60
        counts=Counter()
        for i in range(4,b.max_row+1):
            key=b.cell(i,1).value
            state=b.cell(i,n-1).value
            proof=b.cell(i,n)
            assert state and proof.value and proof.alignment.wrap_text and b.row_dimensions[i].height<=409
            if key in ('T18','T19','T20','07.5'):
                assert state=='待实图'
                totals['单列待图']+=1
            if key=='复核.1':
                assert state=='待专业复核'
                totals['单列签审']+=1
            counts[state]+=1
            totals['业务行']+=1
        pages[title]=dict(最右列=get_column_letter(n),行数=b.max_row-3,分类=counts)
    assert totals==dict(原有非空=12998,原公式=9,新增及补写=4313,业务行=1032,复验导航=10,单列待图=4,单列签审=1),totals
    return dict(读取程序='openpyxl '+openpyxl.__version__,原簿摘要=hashlib.sha256(src.read_bytes()).hexdigest(),
                副本摘要=hashlib.sha256(target.read_bytes()).hexdigest(),工作表=len(new.sheetnames),合计=totals,明细=pages)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--副本',type=Path,default=BASE/'建设与验收台账_复验.xlsx')
    print(json.dumps(verify(ap.parse_args().副本),ensure_ascii=False,indent=2))
