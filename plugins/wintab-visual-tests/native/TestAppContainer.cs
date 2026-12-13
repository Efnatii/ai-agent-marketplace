using System;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Security.Principal;
using Microsoft.Win32.SafeHandles;

internal sealed class TestAppContainer : IDisposable
{
    private const int SecurityCapabilitiesAttribute = 0x00020009;
    private const int ChildProcessPolicyAttribute = 0x0002000E;
    private const int ChildProcessRestricted = 1;
    private const int ProcessChildProcessPolicy = 13;
    private const int AllApplicationPackagesPolicyAttribute = 0x0002000F;
    private const int AllApplicationPackagesOptOut = 1;
    private const uint TokenQuery = 0x0008;
    private const uint TokenDuplicate = 0x0002;
    private const int TokenCapabilities = 30;
    private const int TokenAppContainerSid = 31;
    private IntPtr sid;
    private IntPtr attributeList;
    private IntPtr capabilities;
    private IntPtr packagesPolicy;
    private IntPtr childPolicy;

    internal bool LessPrivileged { get; private set; }

    [StructLayout(LayoutKind.Sequential)]
    private struct GenericMapping
    {
        public uint Read, Write, Execute, All;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct PrivilegeSet
    {
        public uint Count, Control, LuidLow;
        public int LuidHigh;
        public uint Attributes;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct SecurityCapabilities
    {
        public IntPtr Sid, Capabilities;
        public uint Count, Reserved;
    }

    [DllImport("userenv.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
    private static extern int CreateAppContainerProfile(string name, string display, string description,
        IntPtr capabilities, uint count, out IntPtr sid);

    [DllImport("userenv.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
    private static extern int DeleteAppContainerProfile(string name);

    [DllImport("userenv.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
    private static extern int GetAppContainerFolderPath(string sid, out IntPtr path);

    [DllImport("advapi32.dll")]
    private static extern IntPtr FreeSid(IntPtr sid);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool InitializeProcThreadAttributeList(IntPtr list, int count, int flags, ref IntPtr bytes);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool UpdateProcThreadAttribute(IntPtr list, uint flags, IntPtr key, IntPtr value,
        IntPtr bytes, IntPtr previous, IntPtr returned);

    [DllImport("kernel32.dll")]
    private static extern void DeleteProcThreadAttributeList(IntPtr list);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool GetProcessMitigationPolicy(IntPtr process, int policy, out uint value, IntPtr size);

    [DllImport("advapi32.dll", SetLastError = true)]
    private static extern bool OpenProcessToken(IntPtr process, uint access, out SafeFileHandle token);

    [DllImport("advapi32.dll", SetLastError = true)]
    private static extern bool GetTokenInformation(SafeFileHandle token, int information, IntPtr buffer,
        int size, out int needed);

    [DllImport("advapi32.dll", SetLastError = true)]
    private static extern bool DuplicateToken(SafeFileHandle token, int impersonationLevel, out SafeFileHandle copy);

    [DllImport("advapi32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool ConvertStringSecurityDescriptorToSecurityDescriptor(
        string sddl, uint revision, out IntPtr descriptor, IntPtr size);

    [DllImport("advapi32.dll", SetLastError = true)]
    private static extern bool AccessCheck(IntPtr descriptor, SafeFileHandle token, uint desired,
        ref GenericMapping mapping, out PrivilegeSet privileges, ref uint privilegeBytes,
        out uint granted, out bool allowed);

    [DllImport("kernel32.dll")]
    private static extern IntPtr LocalFree(IntPtr memory);

    internal static string Name(Guid testJob)
    {
        if (testJob == Guid.Empty) throw new ArgumentException("AppContainer requires a test job.");
        return "WinTabVisualTests.Container." + testJob.ToString("N");
    }

    internal static void Delete(Guid testJob)
    {
        Marshal.ThrowExceptionForHR(DeleteAppContainerProfile(Name(testJob)));
    }

    internal TestAppContainer(Guid testJob, bool lessPrivileged)
    {
        Marshal.ThrowExceptionForHR(CreateAppContainerProfile(Name(testJob), "Win+Tab test profile",
            "Disposable AppContainer for a Win+Tab test job", IntPtr.Zero, 0, out sid));
        LessPrivileged = lessPrivileged;
    }

    internal SecurityIdentifier Sid { get { return new SecurityIdentifier(sid); } }

    internal void UseProfileDirectories(ProcessStartInfo info)
    {
        IntPtr path;
        Marshal.ThrowExceptionForHR(GetAppContainerFolderPath(Sid.Value, out path));
        try
        {
            string local = Marshal.PtrToStringUni(path);
            if (String.IsNullOrEmpty(local))
                throw new InvalidOperationException("Windows did not return the test profile directory.");
            string roaming = Path.Combine(local, "Roaming");
            string temporary = Path.Combine(local, "Temp");
            Directory.CreateDirectory(roaming);
            Directory.CreateDirectory(temporary);
            var environment = info.EnvironmentVariables;
            if (!environment.ContainsKey("APPDATA")) environment["APPDATA"] = roaming;
            // CreateProcess appends the AppContainer location to the local app data base.
            environment["LOCALAPPDATA"] = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            if (!environment.ContainsKey("TEMP")) environment["TEMP"] = temporary;
            if (!environment.ContainsKey("TMP")) environment["TMP"] = environment["TEMP"];
        }
        finally { Marshal.FreeCoTaskMem(path); }
    }

    internal IntPtr PrepareAttributes(bool blockChildProcesses)
    {
        IntPtr size = IntPtr.Zero;
        int count = 1 + (LessPrivileged ? 1 : 0) + (blockChildProcesses ? 1 : 0);
        InitializeProcThreadAttributeList(IntPtr.Zero, count, 0, ref size);
        if (size == IntPtr.Zero) throw new Win32Exception(Marshal.GetLastWin32Error());
        var storage = Marshal.AllocHGlobal(size);
        if (!InitializeProcThreadAttributeList(storage, count, 0, ref size))
        {
            int error = Marshal.GetLastWin32Error();
            Marshal.FreeHGlobal(storage);
            throw new Win32Exception(error, "Could not initialize AppContainer startup attributes.");
        }
        attributeList = storage;
        int length = Marshal.SizeOf(typeof(SecurityCapabilities));
        capabilities = Marshal.AllocHGlobal(length);
        Marshal.StructureToPtr(new SecurityCapabilities { Sid = sid }, capabilities, false);
        if (!UpdateProcThreadAttribute(attributeList, 0, new IntPtr(SecurityCapabilitiesAttribute),
            capabilities, new IntPtr(length), IntPtr.Zero, IntPtr.Zero))
            throw new Win32Exception(Marshal.GetLastWin32Error(), "Could not set AppContainer startup attributes.");
        if (LessPrivileged)
        {
            packagesPolicy = Marshal.AllocHGlobal(sizeof(uint));
            Marshal.WriteInt32(packagesPolicy, AllApplicationPackagesOptOut);
            if (!UpdateProcThreadAttribute(attributeList, 0, new IntPtr(AllApplicationPackagesPolicyAttribute),
                packagesPolicy, new IntPtr(sizeof(uint)), IntPtr.Zero, IntPtr.Zero))
                throw new Win32Exception(Marshal.GetLastWin32Error(), "Could not opt out of All Application Packages.");
        }
        if (blockChildProcesses)
        {
            childPolicy = Marshal.AllocHGlobal(sizeof(uint));
            Marshal.WriteInt32(childPolicy, ChildProcessRestricted);
            if (!UpdateProcThreadAttribute(attributeList, 0, new IntPtr(ChildProcessPolicyAttribute),
                childPolicy, new IntPtr(sizeof(uint)), IntPtr.Zero, IntPtr.Zero))
                throw new Win32Exception(Marshal.GetLastWin32Error(), "Could not restrict direct child process creation.");
        }
        return attributeList;
    }

    internal static void VerifyChildPolicy(IntPtr process)
    {
        uint flags;
        if (!GetProcessMitigationPolicy(process, ProcessChildProcessPolicy, out flags, new IntPtr(sizeof(uint))))
            throw new Win32Exception(Marshal.GetLastWin32Error(), "Could not read the child process policy.");
        // Require enforcement, not an audit or an exception for secure processes.
        if (flags != ChildProcessRestricted)
            throw new InvalidOperationException("Windows did not confirm the requested child process restriction.");
    }

    internal void AllowActionDirectory(string path)
    {
        if (String.IsNullOrEmpty(path)) return;
        var directory = new DirectoryInfo(path);
        var io = directory.Parent;
        var run = io == null ? null : io.Parent;
        if (io == null || run == null || io.Name != "io" || !directory.Exists ||
            (directory.Attributes & FileAttributes.ReparsePoint) != 0 ||
            (io.Attributes & FileAttributes.ReparsePoint) != 0 || (run.Attributes & FileAttributes.ReparsePoint) != 0)
            throw new InvalidOperationException("The AppContainer action directory must belong to the current run.");
        using (var label = Process.Start(new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "icacls.exe"),
            "\"" + directory.FullName + "\" /setintegritylevel \"(OI)(CI)L\"")
        {
            UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardOutput = true, RedirectStandardError = true
        }))
        {
            if (!label.WaitForExit(5000))
            {
                label.Kill();
                label.WaitForExit();
                throw new TimeoutException("Timed out setting the test action directory integrity label.");
            }
            if (label.ExitCode != 0)
                throw new InvalidOperationException("Could not label the test action directory. " + label.StandardError.ReadToEnd());
        }
        // The adapter reads the run record to honor review holds. Its writable directory is separate.
        Grant(run, FileSystemRights.ReadAndExecute);
        Grant(directory, FileSystemRights.Modify);
    }

    private void Grant(DirectoryInfo directory, FileSystemRights access)
    {
        var rules = directory.GetAccessControl(AccessControlSections.Access);
        rules.AddAccessRule(new FileSystemAccessRule(Sid, access,
            InheritanceFlags.ContainerInherit | InheritanceFlags.ObjectInherit, PropagationFlags.None, AccessControlType.Allow));
        directory.SetAccessControl(rules);
    }

    internal static void VerifyToken(IntPtr process, SecurityIdentifier expected, bool lessPrivileged)
    {
        SafeFileHandle token;
        if (!OpenProcessToken(process, TokenQuery | (lessPrivileged ? TokenDuplicate : 0u), out token))
            throw new Win32Exception(Marshal.GetLastWin32Error(), "Could not inspect the test process token.");
        using (token)
        {
            int size;
            GetTokenInformation(token, TokenAppContainerSid, IntPtr.Zero, 0, out size);
            if (size < IntPtr.Size) throw new Win32Exception(Marshal.GetLastWin32Error(), "Could not read the AppContainer SID.");
            IntPtr data = Marshal.AllocHGlobal(size);
            try
            {
                if (!GetTokenInformation(token, TokenAppContainerSid, data, size, out size))
                    throw new Win32Exception(Marshal.GetLastWin32Error(), "Could not read the AppContainer SID.");
                var actual = Marshal.ReadIntPtr(data);
                if (actual == IntPtr.Zero || !expected.Equals(new SecurityIdentifier(actual)))
                    throw new InvalidOperationException("The process does not have the expected AppContainer SID.");
            }
            finally { Marshal.FreeHGlobal(data); }
            GetTokenInformation(token, TokenCapabilities, IntPtr.Zero, 0, out size);
            if (size < sizeof(uint))
                throw new Win32Exception(Marshal.GetLastWin32Error(), "Could not read the AppContainer capabilities.");
            IntPtr groups = Marshal.AllocHGlobal(size);
            try
            {
                if (!GetTokenInformation(token, TokenCapabilities, groups, size, out size) ||
                    Marshal.ReadInt32(groups) != 0)
                    throw new InvalidOperationException("The test process has unexpected AppContainer capabilities.");
            }
            finally { Marshal.FreeHGlobal(groups); }
            if (lessPrivileged) VerifyLessPrivilegedAccess(token);
        }
    }

    private static void VerifyLessPrivilegedAccess(SafeFileHandle token)
    {
        // Check a private descriptor in memory. Bit 1 is for all app packages;
        // bit 2 is for restricted app packages. The low label matches the token.
        const string descriptorText =
            "O:SYG:SYD:(A;;0x3;;;AU)(A;;0x1;;;AC)(A;;0x2;;;S-1-15-2-2)S:(ML;;NW;;;LW)";
        IntPtr descriptor;
        if (!ConvertStringSecurityDescriptorToSecurityDescriptor(descriptorText, 1, out descriptor, IntPtr.Zero))
            throw new Win32Exception(Marshal.GetLastWin32Error(), "Could not create the LPAC test descriptor.");
        try
        {
            SafeFileHandle identification;
            if (!DuplicateToken(token, 1, out identification))
                throw new Win32Exception(Marshal.GetLastWin32Error(), "Could not duplicate the LPAC test token.");
            using (identification)
            {
                var mapping = new GenericMapping { Read = 1, Write = 2, All = 3 };
                uint bytes = (uint)Marshal.SizeOf(typeof(PrivilegeSet));
                PrivilegeSet privileges;
                uint granted;
                bool allowed;
                if (!AccessCheck(descriptor, identification, 0x02000000, ref mapping,
                    out privileges, ref bytes, out granted, out allowed))
                    throw new Win32Exception(Marshal.GetLastWin32Error(), "Could not verify LPAC access.");
                if (!allowed || (granted & 3) != 2)
                    throw new InvalidOperationException("The process token did not opt out of All Application Packages.");
            }
        }
        finally { LocalFree(descriptor); }
    }

    public void Dispose()
    {
        if (attributeList != IntPtr.Zero)
        {
            DeleteProcThreadAttributeList(attributeList);
            Marshal.FreeHGlobal(attributeList);
        }
        if (capabilities != IntPtr.Zero) Marshal.FreeHGlobal(capabilities);
        if (packagesPolicy != IntPtr.Zero) Marshal.FreeHGlobal(packagesPolicy);
        if (childPolicy != IntPtr.Zero) Marshal.FreeHGlobal(childPolicy);
        if (sid != IntPtr.Zero) FreeSid(sid);
    }
}
