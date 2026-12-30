CREATE TABLE visited(url TEXT PRIMARY KEY NOT NULL, canonical TEXT NOT NULL, first_seen TEXT NOT NULL, item TEXT NOT NULL, status INTEGER, disposition TEXT NOT NULL DEFAULT 'skip' CHECK(disposition IN ('skip','revisit','block')), evidence TEXT NOT NULL);

CREATE INDEX visited_canonical ON visited(canonical);

CREATE TABLE candidates(batch TEXT NOT NULL, url TEXT NOT NULL, canonical TEXT NOT NULL, PRIMARY KEY(batch,url));

CREATE VIEW fresh AS SELECT batch,MIN(url) AS url,canonical FROM candidates AS incoming WHERE NOT EXISTS(SELECT 1 FROM visited WHERE disposition IN('skip','block') AND (url=incoming.url OR canonical=incoming.canonical)) GROUP BY batch,canonical;

CREATE VIEW goggles AS SELECT '|'||url||'|$discard' AS rule FROM visited WHERE disposition IN('skip','block') AND length(url)<488 AND url NOT GLOB '*[$|*^]*' ORDER BY url;

CREATE VIEW domains AS SELECT substr(substr(url,instr(url,'//')+2),1,instr(substr(url,instr(url,'//')+2)||'/','/')-1) AS domain, count(*) AS urls FROM visited GROUP BY domain;
