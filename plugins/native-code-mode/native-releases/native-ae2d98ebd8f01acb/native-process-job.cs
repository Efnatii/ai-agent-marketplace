// Controls only processes already inside the invoking Codex sandbox.
// EOF on the parent pipe cancels the process tree. Only a language host gets input.
using System;
using System.ComponentModel;
using System.Collections.Concurrent;
using System.IO;
using Microsoft.Win32.SafeHandles;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

internal static class NativeJob {
    const uint CreateSuspended = 4, CreateNoWindow = 0x08000000, StartUseStdHandles = 0x100;
    const uint KillOnJobClose = 0x2000, DuplicateSameAccess = 2;
    const uint Infinite = 0xffffffff, WaitTimeout = 258;
    const int JobObjectExtendedLimitInformation = 9;

    [StructLayout(LayoutKind.Sequential)] struct BasicLimits {
        public long processTime, jobTime; public uint flags;
        public UIntPtr minimumWorkingSet, maximumWorkingSet;
        public uint activeProcessLimit;
        public UIntPtr affinity; public uint priority, schedulingClass;
    }
    [StructLayout(LayoutKind.Sequential)] struct IoCounters {
        public ulong readOperations, writeOperations, otherOperations, readBytes, writeBytes, otherBytes;
    }
    [StructLayout(LayoutKind.Sequential)] struct ExtendedLimits {
        public BasicLimits basic; public IoCounters io;
        public UIntPtr processMemory, jobMemory, peakProcess, peakJob;
    }
    [StructLayout(LayoutKind.Sequential)] struct Security {
        public int size; public IntPtr descriptor;
        [MarshalAs(UnmanagedType.Bool)] public bool inherit;
    }
    [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)] struct Startup {
        public int size; public string reserved, desktop, title;
        public uint x,y,xSize,ySize,xChars,yChars,fill,flags;
        public short show,reservedLength;
        public IntPtr reservedPointer, stdin, stdout, stderr;
    }
    [StructLayout(LayoutKind.Sequential)] struct ProcessInfo {
        public IntPtr process, thread; public uint processId, threadId;
    }

    [DllImport("kernel32.dll", SetLastError=true)] static extern bool CreatePipe(out IntPtr read,out IntPtr write,ref Security security,uint size);
    [DllImport("kernel32.dll", SetLastError=true)] static extern bool SetHandleInformation(IntPtr handle,uint mask,uint flags);
    [DllImport("kernel32.dll", SetLastError=true)] static extern IntPtr CreateJobObjectW(IntPtr security, IntPtr name);
    [DllImport("kernel32.dll", SetLastError=true)] static extern bool SetInformationJobObject(IntPtr job,int kind,ref ExtendedLimits limits,uint size);
    [DllImport("kernel32.dll", SetLastError=true)] static extern bool AssignProcessToJobObject(IntPtr job,IntPtr process);
    [DllImport("kernel32.dll", SetLastError=true)] static extern bool TerminateJobObject(IntPtr job,uint code);
    [DllImport("kernel32.dll", SetLastError=true)] static extern bool TerminateProcess(IntPtr process,uint code);
    [DllImport("kernel32.dll", SetLastError=true)] static extern bool CloseHandle(IntPtr handle);
    [DllImport("kernel32.dll", SetLastError=true)] static extern IntPtr GetStdHandle(int channel);
    [DllImport("kernel32.dll")] static extern IntPtr GetCurrentProcess();
    [DllImport("kernel32.dll", SetLastError=true)] static extern bool DuplicateHandle(IntPtr srcProc,IntPtr src,IntPtr dstProc,out IntPtr dst,uint access,bool inherit,uint options);
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, ExactSpelling=true, SetLastError=true)] static extern IntPtr CreateFileW(string filename,uint access,uint share,ref Security security,uint mode,uint flags,IntPtr template);
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, ExactSpelling=true, SetLastError=true)] static extern bool CreateProcessW(string app,StringBuilder command,IntPtr psec,IntPtr tsec,bool inherit,uint flags,IntPtr env,string cwd,ref Startup startup,out ProcessInfo process);
    [DllImport("kernel32.dll", SetLastError=true)] static extern uint ResumeThread(IntPtr thread);
    [DllImport("kernel32.dll", SetLastError=true)] static extern uint WaitForSingleObject(IntPtr handle,uint millis);
    [DllImport("kernel32.dll", SetLastError=true)] static extern bool GetExitCodeProcess(IntPtr process,out uint code);

    static IntPtr DuplicateStandard(int channel) {
        IntPtr duplicate, current=GetCurrentProcess();
        if (!DuplicateHandle(current,GetStdHandle(channel),current,out duplicate,0,true,DuplicateSameAccess)) throw Error("stdio");
        return duplicate;
    }

    static Exception Error(string operation) {
        return new Win32Exception(Marshal.GetLastWin32Error(), operation + " failed (" + Marshal.GetLastWin32Error() + ").");
    }
    static void AppendArgument(StringBuilder result,string arg) {
        result.Append('"');
        int slashes=0;
        foreach(char c in arg) {
            if(c=='\\') { ++slashes; continue; }
            if(c=='"') result.Append('\\', slashes + 1);
            result.Append('\\',slashes).Append(c);
            slashes=0;
        }
        result.Append('\\',slashes * 2).Append('"');
    }
    static bool Valid(IntPtr h) { return h!=IntPtr.Zero && h!=new IntPtr(-1); }
    static void Close(ref IntPtr h) { if(Valid(h)) { CloseHandle(h); h=IntPtr.Zero; } }

    // The launcher forwards stderr. The child gets a distinct pipe so its
    // original bytes cannot impersonate supervisor records on that stream.
    sealed class SessionErrorStream {
        readonly Stream destination = Console.OpenStandardError();
        readonly object gate = new object();
        readonly byte[] header = new byte[3];
        bool closed;

        internal SessionErrorStream(string nonce) {
            byte[] greeting = Encoding.ASCII.GetBytes("\0native-windows-job-session-v2 " + nonce + "\0");
            try {
                destination.Write(greeting,0,greeting.Length);
                destination.Flush();
            } catch(IOException) { closed = true; }
        }

        void Write(byte kind, byte[] bytes, int count) {
            lock(gate) {
                if(closed) return;
                if(kind==2) closed = true;
                header[0] = kind;
                header[1] = (byte)count;
                header[2] = (byte)(count >> 8);
                try {
                    destination.Write(header,0,header.Length);
                    if(count != 0) destination.Write(bytes,0,count);
                    destination.Flush();
                } catch(IOException) { closed = true; }
            }
        }

        internal void Forward(SafeFileHandle read) {
            using(read) {
                try {
                    using(var pipe = new FileStream(read,FileAccess.Read,4096,false)) {
                        var bytes = new byte[4096];
                        int count;
                        while((count = pipe.Read(bytes,0,bytes.Length)) > 0) Write(0,bytes,count);
                    }
                } catch(IOException) { }
            }
        }

        internal void Process(string line) {
            byte[] bytes = Encoding.ASCII.GetBytes(line);
            Write(1,bytes,bytes.Length);
        }

        internal void Complete() { Write(2,null,0); }
    }

    static int Main(string[] args) {
        uint timeout=Infinite;
        bool session=args.Length>0 && args[0]=="--session";
        bool hasDirectory=args.Length>3 && args[1]=="--cwd";
        string directory=hasDirectory ? args[2] : null;
        int next=hasDirectory ? 3 : 1;
        // A managed background task belongs to this sandbox job, never to the
        // session's idle timer. Keep KillOnJobClose even after its leader exits.
        bool keepTree=!session && args.Length>next && args[next]=="--keep-tree";
        if(keepTree) next++;
        string receiptFile=null, receiptNonce=null, streamNonce=null;
        bool invalidStreamMode=false;
        if(args.Length>next+2 && args[next]=="--process-receipt") {
            receiptFile=args[next+1]; receiptNonce=args[next+2];
            next+=3;
        } else if(args.Length>next+1 && (args[next]=="--session-receipt" || args[next]=="--process-stream-receipt")) {
            invalidStreamMode=(args[next]=="--session-receipt")!=session;
            streamNonce=args[next+1];
            next+=2;
        }
        string directoryPython = null;
        if (streamNonce != null && args.Length > next+2 && args[next]=="--observe-directories") {
            directoryPython = args[next+1];
            next += 2;
        }
        int program=next+1;
        Guid nonce;
        if(args.Length<=program || (!session && (!UInt32.TryParse(args[0],out timeout) || timeout<1 || timeout>3600000)) || args[next]!="--" || !Path.IsPathRooted(args[program]) || (hasDirectory && !Path.IsPathRooted(directory)) || (receiptFile!=null && (session || !Path.IsPathRooted(receiptFile) || receiptNonce.Length!=36)) || invalidStreamMode || (streamNonce!=null && !Guid.TryParseExact(streamNonce,"D",out nonce))) {
            Console.Error.WriteLine("Usage: native-process-job (timeout-ms | --session) [--cwd absolute-directory] [--keep-tree] [--process-receipt file nonce | --process-stream-receipt nonce | --session-receipt nonce] -- absolute-program [arg ...]");
            return 125;
        }
        IntPtr job=IntPtr.Zero, input=IntPtr.Zero, output=IntPtr.Zero, error=IntPtr.Zero;
        IntPtr inputWriter=IntPtr.Zero;
        IntPtr errorReader=IntPtr.Zero;
        var child=new ProcessInfo();
        bool assigned=false, cancelled=false;
        JobProcessReceipt receipt=null;
        SessionErrorStream sessionError=null;
        Thread errorForwarder=null;
        string failure=null;
        try {
            job=CreateJobObjectW(IntPtr.Zero,IntPtr.Zero);
            if(!Valid(job)) throw Error("CreateJobObjectW");
            var limits=new ExtendedLimits();
            limits.basic.flags=KillOnJobClose;
            if(!SetInformationJobObject(job,JobObjectExtendedLimitInformation,ref limits,(uint)Marshal.SizeOf(typeof(ExtendedLimits)))) throw Error("SetInformationJobObject");
            if(receiptFile!=null) receipt=JobProcessReceipt.TryCreate(job,receiptFile);
            var security=new Security();
            security.size=Marshal.SizeOf(typeof(Security)); security.inherit=true;
            if(session) {
                if(!CreatePipe(out input,out inputWriter,ref security,0)) throw Error("CreatePipe");
                if(!SetHandleInformation(inputWriter,1,0)) throw Error("SetHandleInformation");
            } else {
                input=CreateFileW("NUL",0x80000000,3,ref security,3,0,IntPtr.Zero);
                if(!Valid(input)) throw Error("CreateFileW(NUL)");
            }
            output=DuplicateStandard(-11);
            if(streamNonce!=null) {
                if(!CreatePipe(out errorReader,out error,ref security,0)) throw Error("CreatePipe(stderr)");
                if(!SetHandleInformation(errorReader,1,0)) throw Error("SetHandleInformation(stderr)");
                sessionError=new SessionErrorStream(streamNonce);
                receipt=JobProcessReceipt.TryObserve(job,sessionError.Process);
                if (receipt!=null) receipt.EnableDirectories(directoryPython);
            } else {
                error=DuplicateStandard(-12);
            }
            var startup=new Startup();
            startup.size=Marshal.SizeOf(typeof(Startup)); startup.flags=StartUseStdHandles;
            startup.stdin=input;startup.stdout=output;startup.stderr=error;
            var line=new StringBuilder();
            for(int i=program;i<args.Length;i++){ if(i>program)line.Append(' '); AppendArgument(line,args[i]); }
            // This directory is applied to the child after Codex applies its sandbox.
            if(!CreateProcessW(args[program],line,IntPtr.Zero,IntPtr.Zero,true,CreateSuspended | CreateNoWindow,IntPtr.Zero,directory,ref startup,out child)) throw Error("CreateProcessW");
            if(!AssignProcessToJobObject(job,child.process)) throw Error("AssignProcessToJobObject");
            assigned=true;
            if(sessionError!=null) {
                Close(ref error);
                var read=new SafeFileHandle(errorReader,true);
                errorReader=IntPtr.Zero;
                errorForwarder=new Thread(() => sessionError.Forward(read)) { IsBackground=true };
                errorForwarder.Start();
            }
            if(receipt!=null) receipt.Start(child.processId);
            var ownedJob=job;
            var gate=new object(); // Do not use the job handle after it is closed.
            bool active=true;
            Close(ref input);
            BlockingCollection<byte[]> pending=session ? new BlockingCollection<byte[]>() : null;
            if(session) {
                var downstream=new SafeFileHandle(inputWriter,true);
                inputWriter=IntPtr.Zero;
                var forward=new Thread(delegate() {
                    try {
                        using(var outputPipe=new FileStream(downstream,FileAccess.Write,4096,false)) {
                            foreach(var packet in pending.GetConsumingEnumerable()) {
                                outputPipe.Write(packet,0,packet.Length);
                                outputPipe.Flush();
                            }
                        }
                    } catch(IOException) { lock(gate) { if(active) TerminateJobObject(ownedJob,130); } }
                });
                forward.IsBackground=true;
                forward.Start();
            }
            // Keep reading the parent pipe even if writing to the kernel blocks.
            var cancel=new Thread(delegate() {
                try {
                    using(var control=Console.OpenStandardInput()) {
                        if(!session) control.ReadByte();
                        else {
                            var buffer=new byte[4096];
                            int count;
                            while((count=control.Read(buffer,0,buffer.Length))>0) {
                                var packet=new byte[count];
                                Buffer.BlockCopy(buffer,0,packet,0,count);
                                pending.Add(packet);
                            }
                        }
                    }
                } catch(IOException) {
                } finally {
                    lock(gate) { if(active) { cancelled=true; TerminateJobObject(ownedJob,130); } }
                    if(session) pending.CompleteAdding();
                }
            });
            cancel.IsBackground=true;
            cancel.Start();
            var elapsed=System.Diagnostics.Stopwatch.StartNew();
            if(ResumeThread(child.thread)==Infinite) throw Error("ResumeThread");
            uint wait=WaitForSingleObject(child.process,timeout);
            if(keepTree && wait==0) {
                // The leader does not own the lifetime of a service. A bounded
                // wait covers its children and grandchildren in the same job.
                int interval=20;
                while(JobProcessReceipt.HasLiveMembers(job)) {
                    lock(gate) { if(cancelled) break; }
                    long remaining=(long)timeout-elapsed.ElapsedMilliseconds;
                    if(remaining<=0) { wait=WaitTimeout; break; }
                    Thread.Sleep((int)Math.Min(remaining,interval));
                    interval=Math.Min(interval*2,200);
                }
            }
            lock(gate) {
                active=false;
                if(wait==WaitTimeout && !TerminateJobObject(job,124)) throw Error("TerminateJobObject");
            }
            uint processCount;
            if(receipt!=null && receipt.TryFinishCollection(out processCount)) {
                Close(ref job);
                receipt.Write(receiptNonce,processCount);
            }
            if(wait==WaitTimeout) return 124;
            if(keepTree && cancelled) return 130;
            if(wait!=0) throw Error("WaitForSingleObject");
            uint code;
            if(!GetExitCodeProcess(child.process,out code)) throw Error("GetExitCodeProcess");
            return unchecked((int)code);
        } catch(Exception e) {
            if(!assigned && Valid(child.process)) TerminateProcess(child.process,125);
            failure=e.Message;
            return 125;
        } finally {
            if(receipt!=null) receipt.Dispose();
            Close(ref job);Close(ref child.thread);Close(ref child.process);
            Close(ref input);Close(ref inputWriter);Close(ref output);Close(ref error);
            Close(ref errorReader);
            // Closing the job closes the descendants' inherited write ends.
            if(errorForwarder==null || errorForwarder.Join(500)) {
                if(sessionError!=null) sessionError.Complete();
                if(failure!=null) Console.Error.WriteLine(failure);
            }
        }
    }
}
