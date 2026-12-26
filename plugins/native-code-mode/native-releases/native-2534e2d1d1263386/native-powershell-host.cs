using System;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using System.Management.Automation;
using System.Management.Automation.Host;

namespace Codex.Native
{
    public sealed class PowerShellCellHost : PSHost
    {
        private readonly Guid instanceId = Guid.NewGuid();
        private readonly CultureInfo culture = CultureInfo.CurrentCulture;
        private readonly CultureInfo uiCulture = CultureInfo.CurrentUICulture;
        private readonly Version version;

        public PowerShellCellHost(Version version)
        {
            this.version = version;
        }

        public int ExitCode { get; private set; }
        [DllImport("kernel32.dll")]
        private static extern void GetSystemTimePreciseAsFileTime(out long timestamp);

        public string ProcessTimestamp()
        {
            long timestamp;
            GetSystemTimePreciseAsFileTime(out timestamp);
            return timestamp.ToString(CultureInfo.InvariantCulture);
        }

        public void BeginCell() { ExitCode = 0; }
        public override void SetShouldExit(int exitCode) { ExitCode = exitCode; }

        public void ForwardStreams(PowerShell pipeline)
        {
            Forward(pipeline.Streams.Information, Console.Out);
            Forward(pipeline.Streams.Warning, Console.Error);
            Forward(pipeline.Streams.Verbose, Console.Error);
            Forward(pipeline.Streams.Debug, Console.Error);
            Forward(pipeline.Streams.Error, Console.Error);
        }

        private static void Forward<T>(PSDataCollection<T> records, TextWriter writer)
        {
            // Forward records before an interrupted cell can lose its in-memory streams.
            records.DataAdding += (sender, args) =>
            {
                writer.WriteLine(args.ItemAdded);
                writer.Flush();
            };
        }

        public override string Name { get { return "Default Host"; } }
        public override Version Version { get { return version; } }
        public override Guid InstanceId { get { return instanceId; } }
        public override CultureInfo CurrentCulture { get { return culture; } }
        public override CultureInfo CurrentUICulture { get { return uiCulture; } }
        public override PSHostUserInterface UI { get { return null; } }

        public override void NotifyBeginApplication() { }
        public override void NotifyEndApplication() { }
        public override void EnterNestedPrompt() { throw new NotSupportedException(); }
        public override void ExitNestedPrompt() { throw new NotSupportedException(); }
    }
}
