using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.Principal;
using System.Text;
using System.Threading;
using Microsoft.Win32.SafeHandles;

internal sealed class TestProcessJob : IDisposable
{
    private const int FileNotFound = 2;
    private const int AlreadyExists = 183;
    private const int MoreData = 234;
    private const uint QueryAccess = 0x0004;
    private const uint TerminateAccess = 0x0008;
    private const uint CreateSuspended = 0x00000004;
    private const uint CreateUnicodeEnvironment = 0x00000400;
    private const uint ExtendedStartupInfoPresent = 0x00080000;
    private const uint CreateNoWindow = 0x08000000;
    private const uint UseShowWindow = 0x00000001;
    private const int BasicAccountingInformation = 1;
    private const int BasicProcessIdList = 3;
    private const int ExtendedLimitInformation = 9;
    private const int CpuRateControlInformation = 15;
    private const uint CpuHardCap = 0x1 | 0x4; // ENABLE | HARD_CAP
    private const uint KillOnJobClose = 0x00002000;
    private static readonly Dictionary<Guid, TestProcessJob> OwnedJobs = new Dictionary<Guid, TestProcessJob>();
    private readonly SafeFileHandle handle;
    internal SecurityIdentifier ContainerSid { get; private set; }
    private bool lessPrivilegedContainer;

    [StructLayout(LayoutKind.Sequential)]
    private struct StartupInfo
    {
        public int Size;
        public IntPtr Reserved, Desktop, Title;
        public uint X, Y, XSize, YSize, CharsX, CharsY, FillAttribute, Flags;
        public ushort ShowWindow, ReservedBytes;
        public IntPtr ReservedData, StdInput, StdOutput, StdError;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct StartupInfoEx
    {
        public StartupInfo Startup;
        public IntPtr Attributes;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct ProcessInformation
    {
        public IntPtr Process, Thread;
        public int ProcessId, ThreadId;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct Accounting
    {
        public long UserTime, KernelTime, PeriodUserTime, PeriodKernelTime;
        public uint PageFaults, TotalProcesses, ActiveProcesses, TerminatedProcesses;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct CpuRate
    {
        public uint Flags, Rate;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct BasicLimits
    {
        public long ProcessTime, JobTime;
        public uint Flags;
        public UIntPtr MinimumWorkingSet, MaximumWorkingSet;
        public uint ActiveProcessLimit;
        public UIntPtr Affinity;
        public uint PriorityClass, SchedulingClass;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct ExtendedLimits
    {
        public BasicLimits Basic;
        public ulong ReadOperations, WriteOperations, OtherOperations, ReadBytes, WriteBytes, OtherBytes;
        public UIntPtr ProcessMemory, JobMemory, PeakProcessMemory, PeakJobMemory;
    }

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern SafeFileHandle CreateJobObject(IntPtr attributes, string name);

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern SafeFileHandle OpenJobObject(uint access, bool inherit, string name);

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool CreateProcess(string application, StringBuilder command, IntPtr processAttributes,
        IntPtr threadAttributes, bool inheritHandles, uint flags, IntPtr environment, string directory,
        ref StartupInfoEx startup, out ProcessInformation child);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool AssignProcessToJobObject(SafeFileHandle job, IntPtr process);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool IsProcessInJob(IntPtr process, SafeFileHandle job, out bool member);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool QueryInformationJobObject(SafeFileHandle job, int informationClass,
        out Accounting accounting, int size, IntPtr returnedLength);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool QueryInformationJobObject(SafeFileHandle job, int informationClass,
        IntPtr information, int size, IntPtr returnedLength);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool SetInformationJobObject(SafeFileHandle job, int informationClass,
        ref ExtendedLimits limits, int size);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool SetInformationJobObject(SafeFileHandle job, int informationClass,
        ref CpuRate rate, int size);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool QueryInformationJobObject(SafeFileHandle job, int informationClass,
        out CpuRate rate, int size, IntPtr returnedLength);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool QueryInformationJobObject(SafeFileHandle job, int informationClass,
        out ExtendedLimits limits, int size, IntPtr returnedLength);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool TerminateJobObject(SafeFileHandle job, uint exitCode);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool TerminateProcess(IntPtr process, uint exitCode);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern uint ResumeThread(IntPtr thread);

    [DllImport("kernel32.dll")]
    private static extern bool CloseHandle(IntPtr value);

    private TestProcessJob(SafeFileHandle handle)
    {
        this.handle = handle;
    }

    private static string Name(Guid id)
    {
        return "Local\\WinTabVisualTests-" + id.ToString("N");
    }

    public static TestProcessJob Create(Guid id, int cpuLimitPercent)
    {
        if (cpuLimitPercent < 0 || cpuLimitPercent > 100)
            throw new ArgumentOutOfRangeException("cpuLimitPercent");
        foreach (var existing in OwnedJobs.ToArray())
            if (existing.Value.ActiveProcesses() == 0) Release(existing.Key, existing.Value.ContainerSid != null);
        var job = CreateJobObject(IntPtr.Zero, Name(id));
        int error = Marshal.GetLastWin32Error();
        if (job.IsInvalid || error == AlreadyExists)
        {
            job.Dispose();
            throw new Win32Exception(error, "Could not create a new job for this test.");
        }
        var limits = new ExtendedLimits { Basic = new BasicLimits { Flags = KillOnJobClose } };
        if (!SetInformationJobObject(job, ExtendedLimitInformation, ref limits, Marshal.SizeOf(typeof(ExtendedLimits))))
        {
            error = Marshal.GetLastWin32Error();
            job.Dispose();
            throw new Win32Exception(error, "Could not set the test job's cleanup policy.");
        }
        var result = new TestProcessJob(job);
        try
        {
            if (cpuLimitPercent != 0)
            {
                var rate = new CpuRate { Flags = CpuHardCap, Rate = (uint)cpuLimitPercent * 100 };
                if (!SetInformationJobObject(job, CpuRateControlInformation, ref rate, Marshal.SizeOf(typeof(CpuRate))))
                    throw new Win32Exception(Marshal.GetLastWin32Error(), "Could not set the test job CPU limit.");
                result.VerifyCpuLimit(cpuLimitPercent);
            }
            OwnedJobs.Add(id, result);
            return result;
        }
        catch
        {
            result.Dispose();
            throw;
        }
    }

    private decimal? CpuLimit()
    {
        CpuRate rate;
        if (!QueryInformationJobObject(handle, CpuRateControlInformation, out rate,
            Marshal.SizeOf(typeof(CpuRate)), IntPtr.Zero))
            throw new Win32Exception(Marshal.GetLastWin32Error(), "Could not read the test job CPU limit.");
        if (rate.Flags != CpuHardCap) return null;
        return rate.Rate / 100m;
    }

    public void VerifyCpuLimit(int percent)
    {
        if (percent != 0 && CpuLimit() != percent)
            throw new InvalidOperationException("Windows did not confirm the requested test job CPU limit.");
    }

    public static void Release(Guid id, bool deleteProfile)
    {
        TestProcessJob job;
        if (OwnedJobs.TryGetValue(id, out job))
        {
            if (deleteProfile && job.ActiveProcesses() != 0)
            {
                job.Terminate();
                var elapsed = Stopwatch.StartNew();
                while (job.ActiveProcesses() != 0)
                {
                    if (elapsed.ElapsedMilliseconds > 3000)
                        throw new TimeoutException("Test processes still own the AppContainer profile.");
                    Thread.Sleep(25);
                }
            }
            OwnedJobs.Remove(id);
            job.Dispose();
        }
        if (deleteProfile) TestAppContainer.Delete(id);
    }

    public static void CloseWorkerJobs()
    {
        foreach (var existing in OwnedJobs.ToArray())
        {
            try { Release(existing.Key, existing.Value.ContainerSid != null); }
            catch { existing.Value.Dispose(); }
        }
    }

    public static TestProcessJob Open(Guid id, bool canTerminate)
    {
        var job = OpenJobObject(QueryAccess | (canTerminate ? TerminateAccess : 0), false, Name(id));
        if (!job.IsInvalid) return new TestProcessJob(job);
        int error = Marshal.GetLastWin32Error();
        job.Dispose();
        if (error == FileNotFound) return null;
        throw new Win32Exception(error, "Could not open this test job.");
    }

    public Process Start(ProcessStartInfo info, string quotedExecutable, Guid testJob,
        bool appContainer, bool lessPrivilegedAppContainer, string actionDirectory, bool blockChildProcesses = false)
    {
        if (blockChildProcesses && !appContainer)
            throw new InvalidOperationException("The child process restriction requires AppContainer.");
        using (var container = appContainer ? new TestAppContainer(testJob, lessPrivilegedAppContainer) : null)
        {
            if (container != null)
            {
                ContainerSid = container.Sid;
                lessPrivilegedContainer = container.LessPrivileged;
                container.UseProfileDirectories(info);
                container.AllowActionDirectory(actionDirectory);
            }
            return StartProcess(info, quotedExecutable, container, blockChildProcesses);
        }
    }

    private Process StartProcess(ProcessStartInfo info, string quotedExecutable, TestAppContainer container,
        bool blockChildProcesses)
    {
        var entries = info.EnvironmentVariables.Keys.Cast<string>().OrderBy(key => key, StringComparer.OrdinalIgnoreCase);
        string block = String.Join("\0", entries.Select(key => key + "=" + info.EnvironmentVariables[key])) + "\0";
        var attributes = container == null ? IntPtr.Zero : container.PrepareAttributes(blockChildProcesses);
        var startup = new StartupInfoEx
        {
            Startup = new StartupInfo
            {
                Size = Marshal.SizeOf(container == null ? typeof(StartupInfo) : typeof(StartupInfoEx)),
                Flags = UseShowWindow
            },
            Attributes = attributes
        };
        uint flags = CreateSuspended | CreateUnicodeEnvironment | CreateNoWindow;
        if (container != null) flags |= ExtendedStartupInfoPresent;
        var command = new StringBuilder(quotedExecutable + " " + info.Arguments);
        ProcessInformation child;
        var environment = Marshal.StringToHGlobalUni(block);
        try
        {
            if (!CreateProcess(info.FileName, command, IntPtr.Zero, IntPtr.Zero, false,
                flags, environment,
                info.WorkingDirectory, ref startup, out child))
            {
                int error = Marshal.GetLastWin32Error();
                throw new Win32Exception(error, "Could not start the test executable. Windows error " + error + ".");
            }
        }
        finally { Marshal.FreeHGlobal(environment); }

        Process process = null;
        try
        {
            if (!AssignProcessToJobObject(handle, child.Process))
                throw new Win32Exception(Marshal.GetLastWin32Error(), "Could not put the suspended test process in its own job.");
            if (ContainerSid != null) TestAppContainer.VerifyToken(child.Process, ContainerSid, lessPrivilegedContainer);
            if (blockChildProcesses) TestAppContainer.VerifyChildPolicy(child.Process);
            process = Process.GetProcessById(child.ProcessId);
            if (process.Handle == IntPtr.Zero)
                throw new InvalidOperationException("Could not keep the test process handle for exit diagnostics.");
            if (ResumeThread(child.Thread) == UInt32.MaxValue)
                throw new Win32Exception(Marshal.GetLastWin32Error(), "Could not start the test process thread.");
            return process;
        }
        catch
        {
            if (process != null) process.Dispose();
            TerminateProcess(child.Process, 1);
            throw;
        }
        finally
        {
            CloseHandle(child.Thread);
            CloseHandle(child.Process);
        }
    }

    private Accounting ReadAccounting()
    {
        Accounting accounting;
        if (!QueryInformationJobObject(handle, BasicAccountingInformation, out accounting,
            Marshal.SizeOf(typeof(Accounting)), IntPtr.Zero))
            throw new Win32Exception(Marshal.GetLastWin32Error(), "Could not count the test processes.");
        return accounting;
    }

    public uint ActiveProcesses()
    {
        return ReadAccounting().ActiveProcesses;
    }

    public object Resources()
    {
        ExtendedLimits limits;
        if (!QueryInformationJobObject(handle, ExtendedLimitInformation, out limits,
            Marshal.SizeOf(typeof(ExtendedLimits)), IntPtr.Zero))
            throw new Win32Exception(Marshal.GetLastWin32Error(), "Could not read test job memory usage.");
        var accounting = ReadAccounting();
        return new {
            cpu_limit_percent = CpuLimit(),
            cpu_time_ms = (accounting.UserTime + accounting.KernelTime) / TimeSpan.TicksPerMillisecond,
            peak_job_memory_bytes = limits.PeakJobMemory.ToUInt64()
        };
    }

    public HashSet<int> ProcessIds()
    {
        const int headerSize = 2 * sizeof(uint);
        for (int capacity = 32; ; capacity = checked(capacity * 2))
        {
            int size = checked(headerSize + capacity * IntPtr.Size);
            IntPtr buffer = Marshal.AllocHGlobal(size);
            try
            {
                if (!QueryInformationJobObject(handle, BasicProcessIdList, buffer, size, IntPtr.Zero))
                {
                    int error = Marshal.GetLastWin32Error();
                    if (error == MoreData) continue;
                    throw new Win32Exception(error, "Could not list the test processes.");
                }

                int count = Marshal.ReadInt32(buffer, sizeof(uint));
                if (count < Marshal.ReadInt32(buffer)) continue;
                var ids = new HashSet<int>();
                for (int i = 0; i < count; i++)
                    ids.Add(Marshal.ReadIntPtr(buffer, headerSize + i * IntPtr.Size).ToInt32());
                return ids;
            }
            finally { Marshal.FreeHGlobal(buffer); }
        }
    }

    public void CheckMember(Process process)
    {
        bool member;
        if (!IsProcessInJob(process.Handle, handle, out member) || !member)
            throw new InvalidOperationException("The recorded application process does not belong to this test job.");
        if (ContainerSid != null) TestAppContainer.VerifyToken(process.Handle, ContainerSid, lessPrivilegedContainer);
    }

    public void Terminate()
    {
        if (!TerminateJobObject(handle, 1))
            throw new Win32Exception(Marshal.GetLastWin32Error(), "Could not stop the test process tree.");
    }

    public void Dispose()
    {
        handle.Dispose();
    }
}
