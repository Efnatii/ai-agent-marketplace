using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
using System.Windows.Automation;

public static partial class TestDesktop
{
    private sealed class UiaTypeLibrary : ITypeLibImporterNotifySink
    {
        private const int ReadWithoutRegistration = 2;

        [DllImport("oleaut32.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
        private static extern int LoadTypeLibEx(string path, int registration, out ITypeLib library);

        internal static Assembly Load()
        {
            ITypeLib library;
            Marshal.ThrowExceptionForHR(LoadTypeLibEx(
                Path.Combine(Environment.SystemDirectory, "UIAutomationCore.dll"), ReadWithoutRegistration, out library));
            try
            {
                return new TypeLibConverter().ConvertTypeLibToAssembly(library, "WinTabUiaInterop.dll",
                    TypeLibImporterFlags.None, new UiaTypeLibrary(), null, null, "WinTabUia", null);
            }
            finally { Marshal.ReleaseComObject(library); }
        }

        public void ReportEvent(ImporterEventKind kind, int code, string message)
        {
            if (kind == ImporterEventKind.ERROR_REFTOINVALIDTYPELIB)
                throw new InvalidOperationException(message);
        }

        public Assembly ResolveRef(object library)
        {
            throw new InvalidOperationException("The Windows UI Automation library requires an external type library.");
        }
    }

    private static Type UiaType(Assembly interop, string name)
    {
        return interop.GetType("WinTabUia." + name, true);
    }

    private static object UiaCall(Type type, object target, string name, params object[] arguments)
    {
        return type.GetMethod(name).Invoke(target, arguments);
    }

    private static void VerifyButtonWindow(Guid active, Guid desktop, int pid, long started, long handle,
        Guid jobId, IntPtr expectedForeground)
    {
        CheckWindow(active, desktop, pid, started, handle);
        using (var job = TestProcessJob.Open(jobId, false))
        using (var process = Process.GetProcessById(pid))
        {
            if (job == null || process.HasExited || process.StartTime.ToUniversalTime().Ticks != started)
                throw new InvalidOperationException("The verified button requires its original test process tree.");
            job.CheckMember(process);
        }
        if (GetForegroundWindow() != expectedForeground)
            throw new InvalidOperationException("Foreground changed during the UI Automation request. Check the effect before retrying.");
    }

    public static object InvokeUiaButton(Guid active, Guid desktop, int pid, long started, long handle,
        Guid jobId, string automationId, string actionHold, Action verifyReview)
    {
        var foreground = GetForegroundWindow();
        VerifyButtonWindow(active, desktop, pid, started, handle, jobId, foreground);
        var interop = UiaTypeLibrary.Load();
        var api = UiaType(interop, "IUIAutomation2");
        var element = UiaType(interop, "IUIAutomationElement");
        var client = Activator.CreateInstance(UiaType(interop, "CUIAutomation8Class"));
        var focus = api.GetProperty("AutoSetFocus");
        focus.SetValue(client, 0, null);
        if ((int)focus.GetValue(client, null) != 0)
            throw new InvalidOperationException("Windows did not disable automatic UI Automation focus.");

        var id = UiaCall(api, client, "CreatePropertyCondition", AutomationElement.AutomationIdProperty.Id, automationId);
        var owner = UiaCall(api, client, "CreatePropertyCondition", AutomationElement.ProcessIdProperty.Id, pid);
        var buttonType = UiaCall(api, client, "CreatePropertyCondition", AutomationElement.ControlTypeProperty.Id, ControlType.Button.Id);
        var selector = UiaCall(api, client, "CreateAndCondition", id, owner);
        selector = UiaCall(api, client, "CreateAndCondition", selector, buttonType);
        var root = UiaCall(api, client, "ElementFromHandle", new IntPtr(handle));
        var descendants = Enum.Parse(UiaType(interop, "TreeScope"), "TreeScope_Descendants");
        var controls = UiaCall(element, root, "FindAll", descendants, selector);
        var array = UiaType(interop, "IUIAutomationElementArray");
        if ((int)array.GetProperty("Length").GetValue(controls, null) != 1)
            throw new InvalidOperationException("The AutomationId must select exactly one test button.");
        var button = UiaCall(array, controls, "GetElement", 0);
        if ((string)element.GetProperty("CurrentFrameworkId").GetValue(button, null) != "WPF" ||
            (string)element.GetProperty("CurrentClassName").GetValue(button, null) != "Button" ||
            (int)element.GetProperty("CurrentIsEnabled").GetValue(button, null) == 0)
            throw new InvalidOperationException("Only enabled, verified standard WPF buttons are supported.");
        var pattern = UiaCall(element, button, "GetCurrentPattern", InvokePattern.Pattern.Id);
        if (pattern == null)
            throw new InvalidOperationException("The verified test button does not expose an Invoke pattern.");

        VerifyButtonWindow(active, desktop, pid, started, handle, jobId, foreground);
        verifyReview();
        if (File.Exists(actionHold))
            throw new InvalidOperationException("The UI Automation request was paused before dispatch.");
        UiaCall(UiaType(interop, "IUIAutomationInvokePattern"), pattern, "Invoke");
        VerifyButtonWindow(active, desktop, pid, started, handle, jobId, foreground);
        return new { AutomationId = automationId, Invoked = true, AutoSetFocus = false };
    }
}
