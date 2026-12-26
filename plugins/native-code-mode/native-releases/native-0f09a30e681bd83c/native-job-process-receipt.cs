using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using Microsoft.Win32.SafeHandles;

// Reads process information only from verified members of this launch's Job Object.
internal sealed class JobProcessReceipt : IDisposable
{
    const uint NewProcess = 6, ExitProcess = 7, AbnormalExitProcess = 8, Infinite = 0xffffffff;
    const uint ProcessQueryLimitedInformation = 0x1000, Synchronize = 0x100000, WaitTimeout = 258;
    const int RecordLimit = 64, SessionRecordLimit = 512, ExitObservationBudgetMs = 50;
    const int ProcessCommandLineInformation = 60, CommandLineCapacity = 65536 + 32;

    [StructLayout(LayoutKind.Sequential)]
    struct CompletionPort { public IntPtr key, port; }
    [StructLayout(LayoutKind.Sequential)]
    struct Accounting {
        public long userTime, kernelTime, intervalUserTime, intervalKernelTime;
        public uint pageFaultCount, totalProcesses, activeProcesses, terminatedProcesses;
    }
    [StructLayout(LayoutKind.Sequential)]
    struct ProcessBasicInformation {
        public int exitStatus;
        public IntPtr peb, affinity;
        public int priority;
        public UIntPtr processId, parentId;
    }
    [StructLayout(LayoutKind.Sequential)]
    struct UnicodeString {
        public ushort length, maximumLength;
        public IntPtr buffer;
    }

    [UnmanagedFunctionPointer(CallingConvention.Winapi)]
    delegate int QueryProcessInformation(IntPtr process, int kind, out ProcessBasicInformation info, uint size, IntPtr written);
    [UnmanagedFunctionPointer(CallingConvention.Winapi)]
    delegate int QueryCommandLine(IntPtr process, int kind, IntPtr info, uint size, out uint written);

    [DllImport("kernel32.dll")] static extern IntPtr CreateIoCompletionPort(IntPtr file, IntPtr port, IntPtr key, uint concurrency);
    [DllImport("kernel32.dll")] static extern bool SetInformationJobObject(IntPtr job, int kind, ref CompletionPort info, uint size);
    [DllImport("kernel32.dll")] static extern bool QueryInformationJobObject(IntPtr job, int kind, out Accounting info, uint size, IntPtr written);
    [DllImport("kernel32.dll")] static extern bool GetQueuedCompletionStatus(IntPtr port, out uint message, out IntPtr key, out IntPtr processId, uint timeout);
    [DllImport("kernel32.dll")] static extern bool PostQueuedCompletionStatus(IntPtr port, uint message, IntPtr key, IntPtr processId);
    [DllImport("kernel32.dll")] static extern IntPtr OpenProcess(uint access, bool inherit, uint processId);
    [DllImport("kernel32.dll")] static extern bool IsProcessInJob(IntPtr process, IntPtr job, out bool inJob);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern bool QueryFullProcessImageName(IntPtr process, uint flags, StringBuilder name, ref uint size);
    [DllImport("kernel32.dll")] static extern uint WaitForSingleObject(IntPtr handle, uint timeout);
    [DllImport("kernel32.dll")] static extern bool GetExitCodeProcess(IntPtr process, out uint code);
    [DllImport("kernel32.dll")] static extern bool GetProcessTimes(IntPtr process, out long creation, out long exit, out long kernel, out long user);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern IntPtr GetModuleHandle(string name);
    [DllImport("kernel32.dll", ExactSpelling = true)] static extern IntPtr GetProcAddress(IntPtr module, string name);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr handle);
    [DllImport("kernel32.dll")] static extern IntPtr LocalFree(IntPtr handle);
    [DllImport("shell32.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
    static extern IntPtr CommandLineToArgvW(string commandLine, out int count);

    sealed class Member {
        internal uint id;
        internal IntPtr handle;
        internal string image;
        internal bool activeBeforeClose;
        internal bool exitReported;
        internal RegisteredWaitHandle completion;
        internal WaitHandle processWait;
    }

    sealed class ProcessWaitHandle : WaitHandle {
        internal ProcessWaitHandle(IntPtr handle) {
            SafeWaitHandle = new SafeWaitHandle(handle, false);
        }
    }

    readonly IntPtr job, port;
    readonly List<Member> children = new List<Member>();
    readonly HashSet<uint> visited = new HashSet<uint>();
    readonly Thread listener;
    readonly FileStream output;
    readonly Action<string> updates;
    readonly QueryProcessInformation queryParent;
    readonly QueryCommandLine queryCommandLine;
    readonly object completionGate = new object();
    bool acceptCompletion = true;
    bool updatesFailed;
    bool limitReported;
    uint rootId;
    DirectorySamples samples;

    internal void EnableDirectories(string python) {
        if (updates != null && !string.IsNullOrEmpty(python))
            samples = new DirectorySamples(python, updates);
    }

    JobProcessReceipt(IntPtr job, IntPtr port, FileStream output, Action<string> updates) {
        this.job = job;
        this.port = port;
        this.output = output;
        this.updates = updates;
        if (updates != null) {
            IntPtr library = GetModuleHandle("ntdll.dll");
            IntPtr entryPoint = library == IntPtr.Zero ? IntPtr.Zero : GetProcAddress(library, "NtQueryInformationProcess");
            if (entryPoint != IntPtr.Zero) {
                queryParent = (QueryProcessInformation)Marshal.GetDelegateForFunctionPointer(entryPoint, typeof(QueryProcessInformation));
                queryCommandLine = (QueryCommandLine)Marshal.GetDelegateForFunctionPointer(entryPoint, typeof(QueryCommandLine));
            }
        }
        listener = new Thread(Listen) { IsBackground = true };
    }

    internal static JobProcessReceipt TryCreate(IntPtr job, string file) {
        FileStream output;
        try {
            output = new FileStream(file, FileMode.Open, FileAccess.Write, FileShare.Read);
        } catch (IOException) { return null; }
        catch (UnauthorizedAccessException) { return null; }
        var receipt = TryAttach(job, output, null);
        if (receipt == null) output.Dispose();
        return receipt;
    }

    internal static JobProcessReceipt TryObserve(IntPtr job, Action<string> updates) {
        return TryAttach(job, null, updates);
    }

    static JobProcessReceipt TryAttach(IntPtr job, FileStream output, Action<string> updates) {
        var port = CreateIoCompletionPort(new IntPtr(-1), IntPtr.Zero, IntPtr.Zero, 1);
        if (port != IntPtr.Zero) {
            var association = new CompletionPort { key = new IntPtr(1), port = port };
            if (SetInformationJobObject(job, 7, ref association, (uint)Marshal.SizeOf(typeof(CompletionPort))))
                return new JobProcessReceipt(job, port, output, updates);
            CloseHandle(port);
        }
        return null;
    }

    internal void Start(uint root) {
        rootId = root;
        listener.Start();
    }

    void Listen() {
        uint message;
        IntPtr key, value;
        // The zero key is the owner's stop marker. Accepted process handles stay
        // open through collection so their identifiers cannot be recycled.
        while (GetQueuedCompletionStatus(port, out message, out key, out value, updates == null ? 3601000 : Infinite) && key != IntPtr.Zero) {
            uint id = unchecked((uint)value.ToInt64());
            if (updates != null && (message == ExitProcess || message == AbnormalExitProcess)) {
                var existing = children.Find(child => child.id == id);
                if (existing != null) RecordExit(existing, 0);
                continue;
            }
            if (message != NewProcess || id == rootId || visited.Contains(id)) continue;
            if (visited.Count >= (updates == null ? RecordLimit : SessionRecordLimit)) {
                if (updates != null && !limitReported) {
                    Update("limit");
                    limitReported = true;
                }
                continue;
            }
            visited.Add(id);
            var handle = OpenProcess(ProcessQueryLimitedInformation | Synchronize, false, id);
            if (handle == IntPtr.Zero) continue;
            bool member;
            uint size = 1024;
            var image = new StringBuilder((int)size);
            if (IsProcessInJob(handle, job, out member) && member && QueryFullProcessImageName(handle, 0, image, ref size)) {
                var child = new Member { id = id, handle = handle, image = image.ToString() };
                children.Add(child);
                if (updates != null) {
                    RecordStart(child);
                    child.processWait = new ProcessWaitHandle(handle);
                    // The Windows completion port can omit exit notifications.
                    // Wait for this verified process handle and serialize the write
                    // on the same thread that wrote the start record.
                    child.completion = ThreadPool.RegisterWaitForSingleObject(child.processWait,
                        ProcessSignaled, id, Timeout.Infinite, true);
                }
            } else {
                CloseHandle(handle);
            }
        }
    }

    void Update(string line) {
        if (updatesFailed) return;
        try {
            updates(line);
        }
        catch (IOException) { updatesFailed = true; }
    }

    void ProcessSignaled(object state, bool timedOut) {
        lock (completionGate) {
            if (acceptCompletion)
                PostQueuedCompletionStatus(port, ExitProcess, new IntPtr(1), new IntPtr((long)(uint)state));
        }
    }

    void RecordStart(Member child) {
        ProcessBasicInformation basic;
        string parent = queryParent != null
            && queryParent(child.handle, 0, out basic, (uint)Marshal.SizeOf(typeof(ProcessBasicInformation)), IntPtr.Zero) == 0
            && basic.processId.ToUInt64() == child.id
            ? Number(basic.parentId.ToUInt64()) : "?";
        long creation, exit, kernel, user;
        string started = GetProcessTimes(child.handle, out creation, out exit, out kernel, out user) && creation > 0
            ? Number((ulong)creation) : "?";
        string arguments = ReadArguments(child.handle);
        Update("start " + Number(child.id) + " " + parent + " " + started + " " +
            Convert.ToBase64String(Encoding.UTF8.GetBytes(child.image)) +
            (arguments == null ? "" : " " + arguments));
        if (samples != null && started != "?" && parent != "?" &&
            !string.Equals(child.image, Path.Combine(Environment.SystemDirectory,"conhost.exe"), StringComparison.OrdinalIgnoreCase) &&
            WaitForSingleObject(child.handle, 0) == WaitTimeout)
            samples.Request(rootId, Number(child.id) + " " + started);
    }

    string ReadArguments(IntPtr verifiedProcess) {
        if (queryCommandLine == null) return null;
        // This optional information class is available without a VM-read handle.
        // A process can exit before the query, so path and exit observations stand alone.
        IntPtr data = Marshal.AllocHGlobal(CommandLineCapacity);
        try {
            uint used;
            if (queryCommandLine(verifiedProcess, ProcessCommandLineInformation, data, CommandLineCapacity, out used) != 0)
                return null;
            int headerSize = Marshal.SizeOf(typeof(UnicodeString));
            if (used < headerSize || used > CommandLineCapacity) return null;
            var value = (UnicodeString)Marshal.PtrToStructure(data, typeof(UnicodeString));
            long start = value.buffer.ToInt64() - data.ToInt64();
            if (value.length == 0 || (value.length & 1) != 0 || value.length > value.maximumLength ||
                start < headerSize || start > used || value.length > used - start)
                return null;
            string line = Marshal.PtrToStringUni(value.buffer, value.length / sizeof(char));
            if (line.IndexOf('\0') >= 0) return null;
            return PackArguments(line);
        } finally {
            Marshal.FreeHGlobal(data);
        }
    }

    static string PackArguments(string line) {
        int count;
        IntPtr argv = CommandLineToArgvW(line, out count);
        if (argv == IntPtr.Zero) return null;
        try {
            if (count < 1) return null;
            // Only the verified image identifies the process. The leading marker
            // represents argv[0]. The final slot lets the JS renderer show omissions.
            var tokens = new StringBuilder("argv");
            for (int i = 1; i < Math.Min(count, 14); i++) {
                string token = Marshal.PtrToStringUni(Marshal.ReadIntPtr(argv, i * IntPtr.Size));
                tokens.Append('\0').Append(i == 13 ? "…" : BoundArgument(token));
            }
            return Convert.ToBase64String(Encoding.UTF8.GetBytes(tokens.ToString()));
        } finally {
            LocalFree(argv);
        }
    }

    static string BoundArgument(string token) {
        if (token.Length <= 96) {
            bool printableAscii = true;
            foreach (char character in token) {
                if (character >= ' ' && character <= '~') continue;
                printableAscii = false;
                break;
            }
            if (printableAscii) return token;
        }
        // Keep the option marker so the formatter can treat the next token
        // conservatively when an option's arity is unknown.
        return token.StartsWith("-", StringComparison.Ordinal) ? "-…" : "…";
    }

    void RecordExit(Member child, uint wait) {
        if (child.exitReported || WaitForSingleObject(child.handle, wait) != 0) return;
        uint code;
        long creation, exit, kernel, user;
        string ended = GetProcessTimes(child.handle, out creation, out exit, out kernel, out user) && exit > 0
            ? Number((ulong)exit) : "?";
        string status = GetExitCodeProcess(child.handle, out code) ? Number(code) : "?";
        Update("exit " + Number(child.id) + " " + ended + " " + status);
        child.exitReported = true;
    }

    static string Number(ulong value) { return value.ToString(CultureInfo.InvariantCulture); }

    bool StopListening() {
        if (!listener.IsAlive) return true;
        PostQueuedCompletionStatus(port, 0, IntPtr.Zero, IntPtr.Zero);
        return listener.Join(50);
    }

    internal static bool HasLiveMembers(IntPtr handle) {
        Accounting stats;
        if (!QueryInformationJobObject(handle, 1, out stats, (uint)Marshal.SizeOf(typeof(Accounting)), IntPtr.Zero))
            throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
        return stats.activeProcesses != 0;
    }

    internal bool TryFinishCollection(out uint processCount) {
        processCount = 0;
        if (!StopListening()) return false;
        Accounting stats;
        if (!QueryInformationJobObject(job, 1, out stats, (uint)Marshal.SizeOf(typeof(Accounting)), IntPtr.Zero)
            || stats.totalProcesses < 1) return false;
        processCount = stats.totalProcesses - 1;
        foreach (var child in children)
            child.activeBeforeClose = WaitForSingleObject(child.handle, 0) == WaitTimeout;
        return true;
    }

    internal void Write(string nonce, uint processCount) {
        // The job is now closed. A child may still be finishing termination.
        // Spend a single wait budget across all children, never per child.
        var elapsed = Stopwatch.StartNew();
        if (updates != null) {
            foreach (var child in children)
                RecordExit(child, (uint)Math.Max(0, ExitObservationBudgetMs - elapsed.ElapsedMilliseconds));
            Update("end " + Number(processCount));
            return;
        }
        try {
            using (var writer = new StreamWriter(output, new UTF8Encoding(false), 4096, true)) {
                writer.WriteLine("native-windows-job-v2 " + nonce);
                writer.WriteLine(processCount.ToString(System.Globalization.CultureInfo.InvariantCulture));
                foreach (var child in children) {
                    uint code;
                    uint remaining = (uint)Math.Max(0, ExitObservationBudgetMs - elapsed.ElapsedMilliseconds);
                    string status = WaitForSingleObject(child.handle, remaining) == 0 && GetExitCodeProcess(child.handle, out code)
                        ? code.ToString(System.Globalization.CultureInfo.InvariantCulture) : "?";
                    writer.WriteLine((child.activeBeforeClose ? "+" : "") + status + " " +
                        Convert.ToBase64String(Encoding.UTF8.GetBytes(child.image)));
                }
                writer.WriteLine("end");
            }
        } catch (IOException) { /* Observations must never replace the child's result. */ }
    }

    public void Dispose() {
        if (samples != null) samples.Close();
        if (StopListening()) {
            if (output != null) output.Dispose();
            lock (completionGate) {
                acceptCompletion = false;
                CloseHandle(port);
            }
            foreach (var child in children) {
                if (child.completion != null) child.completion.Unregister(null);
                if (child.processWait != null) child.processWait.Dispose();
                CloseHandle(child.handle);
            }
        }
    }
}
