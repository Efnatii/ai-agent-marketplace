"""Create a small workbook and its Code Mode cell with an absolute, quoted input path."""
from pathlib import Path
from openpyxl import Workbook,load_workbook
import argparse,json
def create(destination):
    root=Path(destination).resolve(strict=True)
    book=root/'Ведомость.xlsx'
    cell=root/'bill-cell.js'
    template=(Path(__file__).resolve().parent/'javascript/bill-cell.js').read_text('utf8')
    if not root.is_dir() or template.count('INPUTFILE')!=1:raise ValueError('Проверьте каталог и пример bill-cell.js')
    if book.exists()or cell.exists():raise FileExistsError('Выберите пустой каталог для ведомости и ячейки.')
    sheet=[('Позиция','Наименование','Штук','Цена'),('QF1','Автомат',3,1280.30),('KM2','Контактор',2,2190.20)]
    aux=[('Код','Цепь','Проверено'),('Э7','AUX','Да')]
    w=Workbook()
    w.active.title='Аппараты'
    for row in sheet:w.active.append(row)
    w.create_sheet('Контроль')
    for row in aux:w['Контроль'].append(row)
    with book.open('xb') as fp:w.save(fp)
    w.close()
    saved=load_workbook(book,read_only=True)
    try:
        if list(saved['Аппараты'].values)!=sheet or list(saved['Контроль'].values)!=aux:
            raise ValueError('Содержимое книги не совпало')
    finally:saved.close()
    with cell.open('x',encoding='utf8',newline='\n')as fp:
        fp.write(template.replace('INPUTFILE',json.dumps(book.as_posix(),ensure_ascii=False)))
    print('Ведомость.xlsx + bill-cell.js')
if __name__=='__main__':
    p=argparse.ArgumentParser(description='Подготовить книгу и код проверки для четырёх сред Native.')
    p.add_argument('directory',help='Существующий каталог для двух новых файлов')
    create(p.parse_args().directory)
