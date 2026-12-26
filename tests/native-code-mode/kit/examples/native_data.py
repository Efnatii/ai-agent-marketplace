"""Named data on an existing Native MCP connection. All I/O is explicit."""
from dataclasses import dataclass
from native_client import checked

MAX_SAFE=2**53-1

@dataclass(frozen=True)
class Pin:
    name:str
    version:int
    def __post_init__(self):
        if not self.name or type(self.name)is not str or type(self.version)is not int or not 0<self.version<=MAX_SAFE:
            raise ValueError('Нужны имя и точная версия')
    def part(self,*path,start=None,count=None):
        def position(n):return type(n)is int and 0<=n<=MAX_SAFE
        if any(not isinstance(k,str)and not position(k)for k in path):raise ValueError('Некорректный путь')
        data={'name':self.name,'version':self.version}
        if path:data['path']=list(path)
        if start is not None or count is not None:
            if not position(start)or not position(count):raise ValueError('Укажите start и count вместе')
            data.update(start=start,count=count)
        return data

class Data:
    def __init__(self,client):
        self.client=client

    async def _control(self,title,operation,**fields):
        result=checked(await self.client.call_tool('js',dict(title=title,values=operation,output_format='raw',**fields)))
        if not isinstance(result.structuredContent,dict):raise ValueError('Нет квитанции Native')
        return result.structuredContent

    async def put(self,inputs,*,replace=None):
        names=list(inputs)
        opts={}
        if replace is not None:
            if names!=[replace.name]:raise ValueError('Заменить можно одно значение с тем же именем')
            opts['if_version']=replace.version
        data=await self._control('Сохранить данные для повторного использования','put',inputs=inputs,**opts)
        versions=data['versions']
        if set(names)!=versions.keys():raise ValueError('Состав квитанции изменился')
        return {n:Pin(n,versions[n])for n in names}

    async def read(self,**selection):
        parts={k:v.part()if isinstance(v,Pin)else v for k,v in selection.items()}
        data=await self._control('Прочитать выбранные значения','read',load_parts=parts)
        if data['values'].keys()!=parts.keys():raise ValueError('Неполный ответ')
        return data['values']

    async def capture(self,job,name,stream='stdout'):
        if stream not in ('stdout','stderr'):raise ValueError('Неверный поток')
        previous=job.structuredContent
        data=await self._control('Сохранить поток без передачи страниц','capture',
            job_id=previous['job_id'],stream=stream,save_as=name)
        source=data['source']
        if any(source[k]!=v for k,v in (('stream',stream),('job_id',previous['job_id']),
                ('exit_code',previous.get('exit_code')),('state',previous['state']))):
            raise ValueError('Изменилась задача')
        expected=previous.get('streams',{}).get(stream) or {}
        if any(k in expected and expected[k]!=source[k]for k in ('sha256','bytes')):
            raise ValueError('Изменились данные')
        return Pin(name,data['versions'][name]),source

    async def drop(self,pin):
        data=await self._control('Освободить сохранённое значение','drop',save_as=pin.name,if_version=pin.version)
        if (data['dropped']['name'],data['dropped']['version'])!=(pin.name,pin.version):
            raise ValueError('Неверная версия удалённого значения')
