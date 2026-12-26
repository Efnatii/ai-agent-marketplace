# Only the installer chooses a local catalog. An MCP argument cannot supply a database path.
function Test-InstantKnowledgeSource([string]$Python, [string]$Database, [switch]$Project) {
    if (-not [IO.Path]::IsPathFullyQualified($Database) -or $Database.StartsWith('\\') -or
        -not (Test-Path -LiteralPath $Database -PathType Leaf)) {
        throw 'Укажите полный путь к локальному файлу каталога 3.1.1.'
    }
    $source = (Get-Item -LiteralPath $Database).FullName
    $check = @'
import sqlite3,sys
from pathlib import Path
from contextlib import closing
with closing(sqlite3.connect(Path(sys.argv[1]).as_uri()+"?mode=ro",uri=True,timeout=1)) as db:
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("PRAGMA query_only=ON")
    if sys.argv[2] == "projects":
        db.execute("SELECT project_id,head_revision,last_completed_revision,last_accepted_revision FROM projects LIMIT 0")
        db.execute("SELECT alias_project_id,canonical_project_id FROM project_aliases LIMIT 0")
        db.execute("SELECT revision_id,project_id,parent_revision,storage_kind,source_sha256,payload FROM revisions LIMIT 0")
        db.execute("SELECT search_rowid,revision_id,canonical_project_id,symbol_id,kind,qualified_name,signature,summary,start_line,end_line,source_sha256 FROM project_revision_symbol_documents LIMIT 0")
        db.execute("SELECT rowid FROM project_revision_symbol_fts WHERE project_revision_symbol_fts MATCH ? LIMIT 0", ("test",))
    else:
        db.execute("SELECT id,revision,kind,title,body,summary,payload_json,search_payload_json FROM items WHERE deleted=0 AND status<>'deprecated' LIMIT 0")
        db.execute("SELECT item_id,title FROM items_fts LIMIT 0")
        db.execute("SELECT item_id,revision,parent_revision,operation,change_summary,created_at,is_base,delta_json,result_sha256 FROM knowledge_versions LIMIT 0")
'@
    $kind = if ($Project) { 'projects' } else { 'catalog' }
    & $Python -I -B -c $check $source $kind
    if ($LASTEXITCODE -ne 0) { throw 'Файл не прошёл проверку схемы каталога 3.1.1.' }
    return $source
}

function Set-InstantKnowledgeSource([string]$Root, [string]$Source, [string]$ProjectSource) {
    if (-not $Source -and -not $ProjectSource) { return }
    $dir = Join-Path $Root 'local/runtime/kompas-instant/reference'
    [IO.Directory]::CreateDirectory($dir) | Out-Null
    $target = Join-Path $dir 'catalog.json'
    $current = @{}
    if ([IO.File]::Exists($target)) {
        $current = Get-Content -LiteralPath $target -Raw -Encoding utf8 | ConvertFrom-Json -AsHashtable
        if ($current -isnot [Collections.IDictionary]) { throw 'Ожидалась привязка каталога Instant.' }
        if ((-not $Source -or $current['path'] -eq $Source) -and
            (-not $ProjectSource -or $current['projects'] -eq $ProjectSource)) { return }
    }
    if ($Source) { $current['path'] = $Source }
    if ($ProjectSource) { $current['projects'] = $ProjectSource }
    $id = [Guid]::NewGuid().ToString('N')
    $newFile = Join-Path $dir "catalog.$id.tmp"
    $body = $current | ConvertTo-Json -Compress
    try {
        [IO.File]::WriteAllText($newFile,$body,[Text.UTF8Encoding]::new($false))
        if ([IO.File]::Exists($target)) {
            $backup = Join-Path $Root "local/backups/kompas-instant/catalog-$id.json"
            [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($backup)) | Out-Null
            [IO.File]::Replace($newFile,$target,$backup)
        } else {
            [IO.File]::Move($newFile,$target)
        }
    } finally {
        if ([IO.File]::Exists($newFile)) { Remove-Item -LiteralPath $newFile -Force }
    }
    if ([IO.File]::ReadAllText($target) -cne $body) {
        throw 'После сохранения получена другая привязка каталога.'
    }
}
