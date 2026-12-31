-- Сверка всех зарегистрированных версий. Открывать реестр только для чтения.
.bail on
.timeout 15000
CREATE TEMP TABLE audit AS
 WITH probes AS (
 SELECT replace(value->>'$.filename',char(92),'/') n,lower(value->>'$.sha256') h,cast(value->>'$.filesize' AS INTEGER) bytes
 FROM json_each(cast(readfile('inspection.json') AS TEXT),'$.files')),
 actual AS (
 SELECT substr(n,length(o.root)+length('/Файлы/Версии/')+1) f,h,p.bytes b FROM probes p CROSS JOIN options o)
 SELECT coalesce(r.file,a.f) name,r.sha256 expected,a.h measured,r.bytes wanted,a.b found,
 CASE WHEN r.file IS NULL THEN 'not-registered' WHEN a.f IS NULL THEN 'missing'
 WHEN coalesce(a.h,'')<>r.sha256 OR coalesce(a.b,-1)<>r.bytes THEN 'changed'
 ELSE 'ok' END result FROM receipts r FULL OUTER JOIN actual a ON a.f=r.file;
.once integrity.json
SELECT json_object('utc',strftime('%Y-%m-%dT%H:%M:%fZ','now'),'total',count(*),'passed',count(*) FILTER(WHERE result='ok'),
 'errors',json_group_array(json_object('name',name,'reason',result,'expected',expected,'measured',measured))
 FILTER(WHERE result<>'ok')) FROM audit;
SELECT result,count(*) FROM audit GROUP BY result;
CREATE TEMP TABLE checks(ok INTEGER NOT NULL CHECK(ok=1));
INSERT INTO checks SELECT NOT EXISTS(SELECT 1 FROM audit WHERE result<>'ok');
