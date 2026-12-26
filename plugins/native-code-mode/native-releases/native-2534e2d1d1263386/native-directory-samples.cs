using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Threading;

// One optional observer inside the inherited sandbox, only while this
// PowerShell job is launching programs. No wait on the job's listener.
// Only the Job Object listener supplies process IDs. Never parse child data.
internal sealed class DirectorySamples {
    readonly string python;
    readonly Action<string> publish;
    readonly Queue<string> requests = new Queue<string>();
    bool closed, running;

    internal DirectorySamples(string python, Action<string> publish) {
        this.python = python;
        this.publish = publish;
    }

    internal void Request(uint root, string identity) {
        lock (requests) {
            if (closed || requests.Count >= 32) return;
            requests.Enqueue(identity);
            if (running) { Monitor.Pulse(requests); return; }
            running = true;
            ThreadPool.QueueUserWorkItem(delegate { Observe(root); });
        }
    }

    string Next() {
        lock (requests) {
            if (!closed && requests.Count == 0) Monitor.Wait(requests, 2500);
            if (!closed && requests.Count > 0) return requests.Dequeue();
            running = false;
            return null;
        }
    }

    internal void Close() {
        lock (requests) {
            closed = true;
            requests.Clear();
            Monitor.PulseAll(requests);
        }
    }

    void Observe(uint root) {
        try {
            string script = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "directory-sampler", "observe.py");
            if (!File.Exists(script) || !Path.IsPathRooted(python) || !File.Exists(python) ||
                    !String.Equals(Path.GetFileName(python), "python.exe", StringComparison.OrdinalIgnoreCase)) {
                Close(); return;
            }
            string request = Next();
            if (request == null) return;
            int owner;
            using (var self = Process.GetCurrentProcess()) owner = self.Id;
            var options = new ProcessStartInfo {
                FileName = python, UseShellExecute = false, CreateNoWindow = true,
                WorkingDirectory = Path.GetDirectoryName(script),
                Arguments = "-I -S -B -u \"" + script + "\" " + owner.ToString(CultureInfo.InvariantCulture)
                    + " " + root.ToString(CultureInfo.InvariantCulture) + " \"" + Path.Combine(Environment.SystemDirectory, "whoami.exe") + "\"",
                RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true
            };
            using (var reader = Process.Start(options)) {
                reader.BeginErrorReadLine();
                using (var input = reader.StandardInput)
                using (var output = reader.StandardOutput) {
                    input.AutoFlush = true;
                    while (request != null) {
                        input.WriteLine(request);
                        string encoded = output.ReadLine();
                        if (encoded == null || encoded.Length > 5464) { Close(); return; }
                        if (encoded != "-") publish("cwd " + request + " " + encoded);
                        request = Next();
                    }
                }
            }
        } catch (Exception) {
            // A missing runtime or denied observation never changes the real job.
            Close();
        }
    }
}
