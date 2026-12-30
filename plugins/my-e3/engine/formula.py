"""Small expression language and series/parallel transformations. No eval."""
import ast
import functools
from itertools import product
import operator
import re

def parse(text):
    if type(text) is not str or not 1<=len(text.strip())<=400:raise ValueError('Длина формулы 1…400')
    if not re.fullmatch(r'[a-zA-Z0-9_ &|~()\t\r\n]+',text):raise ValueError('Неизвестный символ в логической функции')
    try:node=ast.parse(text.strip(),mode='eval').body
    except (SyntaxError,RecursionError) as exc:raise ValueError('Некорректная формула') from exc
    if sum(1 for _ in ast.walk(node))>75:raise ValueError('Разбейте формулу на меньшие функции')
    def walk(x):
        if isinstance(x,ast.Name) and re.fullmatch('[A-Z][A-Z0-9_]{0,15}',x.id):return x.id
        if isinstance(x,ast.UnaryOp) and isinstance(x.op,(ast.Invert,ast.Not)):return ('!',walk(x.operand))
        if isinstance(x,ast.BoolOp) and isinstance(x.op,(ast.And,ast.Or)):
            return ('&' if isinstance(x.op,ast.And)else '|',*map(walk,x.values))
        if isinstance(x,ast.BinOp) and isinstance(x.op,(ast.BitAnd,ast.BitOr)):
            return ('&' if isinstance(x.op,ast.BitAnd)else '|',walk(x.left),walk(x.right))
        raise ValueError('Разрешены только A…Z, & | ~, and or not и скобки. Вычисляемый код запрещён.')
    tree=walk(node)
    # The compact profile has its own eight-input project gate in ledger.
    # A cabinet's truth table is local to the synthesized branch.
    if len(names(tree))>18:raise ValueError('В одной формуле более 18 аргументов. Выделите общее условие.')
    return tree
def names(t):return {t} if isinstance(t,str)else set().union(*(names(x)for x in t[1:]))
def ref(t,b):
    if isinstance(t,str):return b[t]
    if t[0]=='!':return not ref(t[1],b)
    return (all if t[0]=='&' else any)(ref(x,b)for x in t[1:])
def flatten(op,children,unique=False):
    arr=[]
    for c in children:arr.extend(c[1:]if c[0]==op else [c])
    arr=sorted(set(arr)if unique else arr,key=str)
    return arr[0]if len(arr)==1 else (op,*arr)
def normalize(t,inv=False):
    if isinstance(t,str):return ('nc'if inv else'no',t)
    if t[0]=='!':return normalize(t[1],not inv)
    op=({'&':'|','|':'&'}[t[0]])if inv else t[0]
    return flatten(op,[normalize(k,inv)for k in t[1:]])
def simplify(t):
    if t[0]not in('&','|'):return t
    op=t[0];dual='|' if op=='&' else '&'
    x=flatten(op,[simplify(k)for k in t[1:]],True)
    if x[0]!=op:return x
    groups=[set(v[1:])if v[0]==dual else {v}for v in x[1:]]
    groups=[k for k in groups if not any(j<k for j in groups)]
    common=set.intersection(*groups)if len(groups)>1 else set()
    if common and all(k-common for k in groups):
        inner=flatten(op,[flatten(dual,k-common,True)for k in groups],True)
        return flatten(dual,[*common,inner],True)
    return flatten(op,[flatten(dual,k,True)for k in groups],True)
def expand(t):
    if t[0]not in ('&','|'):return t
    children=[expand(v)for v in t[1:]]
    if t[0]=='|':return flatten('|',children,True)
    pools=[v[1:]if v[0]=='|'else[v]for v in children]
    if functools.reduce(operator.mul,[len(p)for p in pools],1)>16:raise OverflowError
    return flatten('|',[flatten('&',a,True)for a in product(*pools)],True)
def duplicate(t,key):
    if t[0]not in ('&','|'):return ('&',t,t) if t==('no',key)else t
    return flatten(t[0],[duplicate(v,key) for v in t[1:]])
def leaves(t):
    if t[0]in('no','nc'):return [t]
    return [w for a in t[1:]for w in leaves(a)]
