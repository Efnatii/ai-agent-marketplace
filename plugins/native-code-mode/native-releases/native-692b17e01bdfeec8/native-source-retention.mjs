// Auxiliary indexes only. No source text, arguments, titles or raw session IDs.
// The original record format is unchanged. Older readers keep the same limits.
export const sourceIndexSchema = [
    'CREATE TABLE IF NOT EXISTS source_heat (idx INTEGER PRIMARY KEY, scope TEXT NOT NULL, name TEXT UNIQUE NOT NULL, until INTEGER NOT NULL)',
    'CREATE TABLE IF NOT EXISTS source_losses (idx INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, expires INTEGER NOT NULL, reason TEXT NOT NULL)',
    'CREATE TABLE IF NOT EXISTS source_keys (signature TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE) WITHOUT ROWID',
    'CREATE TABLE IF NOT EXISTS source_names (idx INTEGER PRIMARY KEY, scope TEXT NOT NULL, name TEXT UNIQUE NOT NULL, target TEXT NOT NULL, expires INTEGER NOT NULL, info BLOB NOT NULL)',
    'CREATE INDEX IF NOT EXISTS source_alias_target ON source_names(target)',
    'CREATE INDEX IF NOT EXISTS source_alias_scope ON source_names(scope,idx)'
].join(';')+';';

const maximumRows = 2048;
const perScope = 256;
const heatPeriod = 30 * 60_000;
export function retention(db, owner, digest, now, until, maximum, helpers) {
    const {encodeAlias,decodeAlias,decode}=helpers;
    const hash = ref=>digest('name',ref);
    const run=(sql,...p)=>db.prepare(sql).run(...p);
    const one=(sql,...p)=>db.prepare(sql).get(...p);
    const all=(sql,...p)=>db.prepare(sql).all(...p);
    function rowFor(name) {
        return one('SELECT name,expires,body FROM source_versions WHERE scope=? AND name=? AND expires>? AND expires<=?',owner,name,now,until);
    }
    function locate(ref) {
        const name=hash(ref);
        const direct=rowFor(name);
        if(direct)return decode(direct,'body');
        const alias=one('SELECT name,target,expires,info FROM source_names WHERE scope=? AND name=? AND expires>? AND expires<=?',owner,name,now,until);
        if(!alias)return;
        const row=rowFor(alias.target);
        if(!row)return;
        const proof=decodeAlias(alias);
        const value=decode(row,'body');
        if(proof?.target!==row.name || proof?.stamp!==value.viewSecret || !proof?.stamp)
            throw Error('Повреждена ссылка на версию.');
        return value;
    }
    function limits() {
        return {used:one('SELECT count(*) n FROM source_versions WHERE scope=? AND expires>? AND expires<=?',owner,now,until).n,
            limit:perScope,ttl_days:7,hot_limit:16,hot_minutes:30};
    }
    function explain(ref) {
        const name=hash(ref);
        const expired=one('SELECT 1 FROM source_versions WHERE name=? AND expires<=? UNION ALL SELECT 1 FROM source_names WHERE name=? AND expires<=? LIMIT 1',name,now,name,now);
        const reason=expired?'expired':one('SELECT reason FROM source_losses WHERE name=? AND expires>?',name,now)?.reason??'unknown';
        return {reason,...limits()};
    }
    // The preference covers a bounded number of actively reused heads only.
    // Never pin an ancestor over a newer revision. Absolute expiry is fixed.
    function heat(ref) {
        const name=hash(ref);
        const row=one('SELECT v.expires,h.until FROM source_versions v LEFT JOIN source_heat h ON v.name=h.name WHERE v.scope=? AND v.name=? AND NOT EXISTS(SELECT 1 FROM source_versions w WHERE w.scope=v.scope AND w.branch=v.branch AND w.seq>v.seq)',owner,name);
        if(!row||row.until>now+heatPeriod-60_000)return;
        run('INSERT OR REPLACE INTO source_heat(scope,name,until) VALUES(?,?,?)',owner,name,Math.min(row.expires,now+heatPeriod));
        run('DELETE FROM source_heat WHERE until<=? OR idx IN (SELECT idx FROM source_heat WHERE scope=? ORDER BY idx DESC LIMIT -1 OFFSET 16) OR idx IN (SELECT idx FROM source_heat ORDER BY idx DESC LIMIT -1 OFFSET 128)',now,owner);
    }
    function keyFor(key) {return digest('role',key)}
    function equivalent(key) {
        const row=one('SELECT v.name,v.body,v.expires FROM source_keys k JOIN source_versions v ON v.name=k.name WHERE k.signature=? AND v.scope=? AND v.expires>? AND v.expires<=? AND NOT EXISTS(SELECT 1 FROM source_versions w WHERE w.scope=v.scope AND w.branch=v.branch AND w.seq>v.seq)',keyFor(key),owner,now,until);
        return row&&decode(row,'body');
    }
    function recordLoss(name,reason) {
        run('INSERT OR REPLACE INTO source_losses(name,expires,reason) VALUES(?,?,?)',name,until,reason);
    }
    function trimHistory() {
        run('DELETE FROM source_losses WHERE expires<=? OR idx IN (SELECT idx FROM source_losses ORDER BY idx DESC LIMIT -1 OFFSET 4096)',now);
    }
    function alias(ref,target) {
        const name=hash(ref),dest=hash(target.ref);
        const {expires}=one('SELECT expires FROM source_versions WHERE scope=? AND name=?',owner,dest);
        const proof=encodeAlias(name,expires,{target:dest,stamp:target.viewSecret});
        run('DELETE FROM source_names WHERE name=?',name);
        run('INSERT INTO source_names(scope,name,target,expires,info) VALUES(?,?,?,?,?)',owner,name,dest,expires,proof);
        const victims=all('SELECT name FROM source_names WHERE scope=? ORDER BY idx DESC LIMIT -1 OFFSET 256',owner);
        const count=one('SELECT count(*) n FROM source_names').n;
        if(count>maximumRows)victims.push(...all('SELECT name FROM source_names ORDER BY idx LIMIT ?',count-maximumRows));
        for(const victim of victims){
            recordLoss(victim.name,'alias');
            run('DELETE FROM source_names WHERE name=?',victim.name);
        }
        if(victims.length)trimHistory();
    }
    let lost=false;
    function remove(row,reason) {
        recordLoss(row.name,reason);
        for(const alias of all('SELECT name FROM source_names WHERE target=?',row.name))recordLoss(alias.name,reason);
        run('DELETE FROM source_names WHERE target=?',row.name);
        run('DELETE FROM source_keys WHERE name=?',row.name);
        run('DELETE FROM source_heat WHERE name=?',row.name);
        run('DELETE FROM source_versions WHERE seq=?',row.seq);
        lost=true;
    }
    function prune(name) {
        for(const r of all('SELECT name,seq FROM source_versions WHERE expires<=?',now))remove(r,'expired');
        run('DELETE FROM source_names WHERE name=?',name);
        run('DELETE FROM source_losses WHERE name=?',name);
    }
    function finish(name,branch,key) {
        if(key)run('INSERT OR REPLACE INTO source_keys(signature,name) VALUES(?,?)',keyFor(key),name);
        run('DELETE FROM source_heat WHERE scope=? AND name IN (SELECT name FROM source_versions WHERE scope=? AND branch=? AND name<>?)',owner,owner,branch,name);
        const order=' ORDER BY (v.name=?) DESC, coalesce(h.until>?,0) DESC, v.seq DESC';
        const source=' FROM source_versions v LEFT JOIN source_heat h ON h.name=v.name';
        // Index-only counts on the fast path. Never scan the payloads unless
        // the occupied pages can exceed the byte cap.
        if(one('SELECT count(*) n FROM source_versions WHERE scope=?',owner).n>perScope)
            for(const r of all('SELECT v.name,v.seq'+source+' WHERE v.scope=?'+order+' LIMIT -1 OFFSET 256',owner,name,now))remove(r,'scope');
        if(one('SELECT count(*) n FROM source_versions').n>maximumRows)
            for(const r of all('SELECT v.name,v.seq'+source+order+' LIMIT -1 OFFSET 2048',name,now))remove(r,'global');
        const bound=one('PRAGMA main.page_size').page_size*(one('PRAGMA main.page_count').page_count-one('PRAGMA main.freelist_count').freelist_count);
        if(!(Number.isSafeInteger(bound)&&bound>0&&bound<=maximum) &&
            one('SELECT sum(length(body)+length(info)) AS bytes FROM source_versions').bytes>maximum){
            const query='SELECT name,seq FROM (SELECT v.name,v.seq,sum(length(v.body)+length(v.info)) OVER ('+order+') AS size'+source+') WHERE size>?';
            for(const r of all(query,name,now,maximum))remove(r,'bytes');
        }
        if(lost){
            trimHistory();
            // Older writers may have evicted entries without the new indexes.
            run('DELETE FROM source_keys WHERE NOT EXISTS(SELECT 1 FROM source_versions v WHERE v.name=source_keys.name)');
        }
    }
    return {get:locate,explain,limits,heat,equivalent,alias,prune,finish};
}
