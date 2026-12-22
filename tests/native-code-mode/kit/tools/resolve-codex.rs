//! Resolve only the registered Codex Desktop for this Windows user.
//! The caller also checks package family, architecture and the launcher files.
use std::{io, path::PathBuf, ptr};

#[link(name = "kernel32")]
extern "system" {
    fn GetPackagesByPackageFamily(family: *const u16, count: *mut u32, names: *mut *mut u16,
                                  len: *mut u32, buffer: *mut u16) -> i32;
    fn GetPackagePathByFullName(name: *const u16, len: *mut u32, buffer: *mut u16) -> i32;
}

fn ok(status: i32) -> io::Result<()> {
    if status == 0 { Ok(()) } else { Err(io::Error::from_raw_os_error(status)) }
}

fn main() -> io::Result<()> {
    let family: Vec<u16> = "OpenAI.Codex_2p2nqsd0c76g0\0".encode_utf16().collect();
    let (mut count, mut length) = (0, 0);
    // SAFETY: NUL-terminated UTF-16, first query obtains sizes. The API checks
    // both capacities on the second call in case the registration changed.
    let first = unsafe { GetPackagesByPackageFamily(family.as_ptr(), &mut count,
                                ptr::null_mut(), &mut length, ptr::null_mut()) };
    if first != 122 { ok(first)?; }
    if count == 0 || count > 512 || length == 0 || length > 1024*1024 {
        return Err(io::Error::other("No unambiguous Codex Desktop registration"));
    }
    let mut buffer = vec![0u16; length as usize];
    let mut names = vec![ptr::null_mut(); count as usize];
    unsafe { ok(GetPackagesByPackageFamily(family.as_ptr(), &mut count, names.as_mut_ptr(),
                                           &mut length, buffer.as_mut_ptr()))?; }
    let mut installed = Vec::new();
    for &name in &names[..count as usize] {
        let start = (name as usize).checked_sub(buffer.as_ptr() as usize).ok_or_else(
            || io::Error::other("Invalid package name"))? / 2;
        let inside = buffer.get(start..).ok_or_else(|| io::Error::other("Invalid package offset"))?;
        let n = inside.iter().position(|&x| x == 0).ok_or_else(|| io::Error::other("Invalid package name"))?;
        let id = String::from_utf16_lossy(&inside[..n]);
        let Some(version) = id.strip_prefix("OpenAI.Codex_").and_then(|x| x.strip_suffix("_x64__2p2nqsd0c76g0")) else { continue };
        let Ok(parts) = version.split('.').map(|x| x.parse::<u16>()).collect::<Result<Vec<_>, _>>() else { continue };
        if parts.len() != 4 { continue; }
        let mut path = vec![0u16;32768];
        let mut size = path.len() as u32;
        // SAFETY: name points into live buffer and is NUL terminated. Use the
        // typed slice at the checked offset instead of trusting the raw pointer.
        unsafe { ok(GetPackagePathByFullName(inside.as_ptr(), &mut size, path.as_mut_ptr()))?; }
        let end = path.iter().position(|&x| x==0).ok_or_else(|| io::Error::other("Invalid package path"))?;
        let root = PathBuf::from(String::from_utf16_lossy(&path[..end]));
        let resources = root.join("app").join("resources");
        if root.file_name() == Some(id.as_ref()) && resources.join("codex.exe").is_file()
            && resources.join(r"cua_node\bin\node_repl.exe").is_file() {
            installed.push((parts,root));
        }
    }
    let (_, root) = installed.into_iter().max().ok_or_else(|| io::Error::other("Codex Desktop x64 with node_repl is required"))?;
    println!("{}", root.display());
    Ok(())
}
