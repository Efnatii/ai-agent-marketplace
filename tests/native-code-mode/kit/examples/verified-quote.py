"""Export a *test* bill only after complete reconciliation. The original workbook is read-only."""
import argparse, json, math, hashlib, sys, re, os
from pathlib import Path
from decimal import Decimal
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from io import BytesIO
def check(ok,label):
    if not ok:raise ValueError(label)
def digest(f):
    with f.open('rb')as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def export(summary,book,output):
    check(summary.get('ok')is True and summary.get('amount')is not None and summary.get('exclusions')==[], 'Состав ещё не подтверждён.')
    check(summary['step_hash']==summary['inputs']['step'] and digest(book)==summary['inputs']['book'],'Изменились входные данные.')
    check(summary['api']['complete']and summary['sdk']and summary['solid_occurrences']>0,'Проверьте источник модели.')
    check(output.suffix.lower()=='.xlsx','Укажите новый XLSX.')
    src=openpyxl.load_workbook(book,read_only=True,data_only=True,keep_links=False)
    try:
        data=list(src['Аппараты'].values)
        check(tuple(data[0])==('Позиция','Наименование','Штук','Цена'),'Изменилась структура исходной ведомости.')
        check((summary['drawing'],summary['circuit'],'Да')in list(src['Контроль'].values),'Не совпадает обозначение цепи.')
    finally:src.close()
    keys=summary['labels']
    check(len(keys)==len(data)-1==len(summary['rows']) and len(set(keys))==len(keys),'Расходится число позиций.')
    facts={r['tag']:r for r in summary['rows']}
    check(set(facts)==set(keys)=={r[0]for r in data[1:]},'Не совпадают теги.')
    dst=openpyxl.Workbook();sheet=dst.active;sheet.title='КП';sheet.freeze_panes='C4'
    sheet.merge_cells('A1:F1')
    sheet['A1']='Испытательная ведомость · Э7 / AUX · цены из контрольной книги'
    sheet['A1'].font=Font(bold=True,size=14,color='14344A')
    sheet.row_dimensions[1].height=34
    headers=['Позиция','Наименование','Штук','Цена','Стоимость','Расчёт, руб.']
    sheet.append([]);sheet.append(headers)
    total=Decimal(0)
    for n,(tag,label,qty,rate)in enumerate(data[1:],4):
        check(isinstance(tag,str)and isinstance(label,str)and type(qty)is int and type(rate)in (int,float)and math.isfinite(rate),'Проверьте типы входных данных.')
        check(qty>=0 and rate>=0,'Проверьте количество и цену.')
        value=qty*Decimal(str(rate))
        check(qty==Decimal(facts[tag]['quantity'])and value==Decimal(facts[tag]['amount']),'Неподтверждённая строка '+tag)
        sheet.append([tag,label,qty,rate,f'=C{n}*D{n}',value])
        for k in 'AB':sheet[k+str(n)].data_type='s'
        total+=value
    check(total==Decimal(summary['amount']),'Не совпал контрольный итог.')
    end=sheet.max_row;sheet.append(['Итого',None,None,None,f'=SUM(E4:E{end})',total])
    for col,width in enumerate([18,32,12,18,21,23],1):sheet.column_dimensions[get_column_letter(col)].width=width
    for idx in [3,sheet.max_row]:
        for cell in sheet[idx]:
            cell.font=Font(color='FFFFFF',bold=True)
            cell.fill=PatternFill('solid',fgColor='194662');cell.alignment=Alignment(vertical='center')
        sheet.row_dimensions[idx].height=23
    for row in sheet.iter_rows(min_row=4,min_col=4,max_col=6):
        for cell in row:cell.number_format='#,##0.00'
    sheet.auto_filter.ref='A3:F'+str(end)
    provenance=dst.create_sheet('Контроль Э7')
    provenance.column_dimensions['A'].width=31;provenance.column_dimensions['B'].width=82
    provenance.append(['Код и цепь',summary['drawing']+' / '+summary['circuit']])
    provenance.append(['Проверка КОМПАС',summary['api']['template']])
    provenance.append(['Вхождения тел',summary['solid_occurrences']])
    provenance.append(['Назначение', 'Число тел не используется для подсчёта аппаратов.'])
    for key in ('book','pdf','step','geometry'):provenance.append([key,summary['inputs'][key]])
    for row in provenance:
        for cell in row:
            if isinstance(cell.value,str):cell.data_type='s'
    buffer=BytesIO()
    dst.save(buffer);dst.close();buffer.seek(0)
    audit=openpyxl.load_workbook(buffer,read_only=True,data_only=False)
    try:
        lines=list(audit['КП'].values)
        check(lines[-1][4]==f'=SUM(E4:E{end})'and Decimal(str(lines[-1][5]))==total,'Неверная сохранённая сумма.')
        check(all(r[4]==f'=C{n}*D{n}'and Decimal(str(r[5]))==Decimal(facts[r[0]]['amount'])for n,r in enumerate(lines[3:-1],4)),'Неверная сохранённая формула.')
    finally:audit.close()
    check(digest(book)==summary['inputs']['book'],'Исходная книга изменилась при экспорте.')
    with output.open('xb') as s:s.write(buffer.getvalue())
    return dict(file=output.name,total=str(total),rows=len(facts),sha256=digest(output))
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    for k in ('proof','input','output'):a.add_argument(k,type=Path)
    p=a.parse_args()
    print(json.dumps(export(json.loads(p.proof.read_bytes()),p.input,p.output),ensure_ascii=False))
