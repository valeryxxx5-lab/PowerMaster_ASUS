using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Text;
using System.Threading;
using Microsoft.Win32;

[assembly: AssemblyTitle("PowerMaster_BootLimit")]
[assembly: AssemblyProduct("PowerMaster ASUS TUF")]
[assembly: AssemblyVersion("0.2.66.0")]
[assembly: AssemblyFileVersion("0.2.66.0")]

namespace PowerMasterBootLimit
{
    internal static class Program
    {
        private const uint GENERIC_READ = 0x80000000;
        private const uint GENERIC_WRITE = 0x40000000;
        private const uint FILE_READ_DATA = 0x00000001;
        private const uint FILE_WRITE_DATA = 0x00000002;
        private const uint FILE_READ_ATTRIBUTES = 0x00000080;
        private const uint SYNCHRONIZE = 0x00100000;
        private const uint FILE_SHARE_READ = 0x00000001;
        private const uint FILE_SHARE_WRITE = 0x00000002;
        private const uint OPEN_EXISTING = 3;
        private const uint OPEN_ALWAYS = 4;
        private const uint FILE_ATTRIBUTE_NORMAL = 0x00000080;
        private const uint FILE_ATTRIBUTE_REPARSE_POINT = 0x00000400;
        private const uint FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000;
        private const uint INVALID_FILE_ATTRIBUTES = 0xFFFFFFFF;
        private const uint IOCTL_ATKACPI_DEVS = 0x0022240C;
        private const uint FILE_BEGIN = 0;
        private const uint FILE_END = 2;
        private const long MAX_LOG_BYTES = 64 * 1024;

        private static readonly IntPtr INVALID_HANDLE_VALUE = new IntPtr(-1);

        [StructLayout(LayoutKind.Sequential)]
        private struct BY_HANDLE_FILE_INFORMATION
        {
            public uint dwFileAttributes;
            public System.Runtime.InteropServices.ComTypes.FILETIME ftCreationTime;
            public System.Runtime.InteropServices.ComTypes.FILETIME ftLastAccessTime;
            public System.Runtime.InteropServices.ComTypes.FILETIME ftLastWriteTime;
            public uint dwVolumeSerialNumber;
            public uint nFileSizeHigh;
            public uint nFileSizeLow;
            public uint nNumberOfLinks;
            public uint nFileIndexHigh;
            public uint nFileIndexLow;
        }

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern IntPtr CreateFileW(
            string lpFileName,
            uint dwDesiredAccess,
            uint dwShareMode,
            IntPtr lpSecurityAttributes,
            uint dwCreationDisposition,
            uint dwFlagsAndAttributes,
            IntPtr hTemplateFile);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool DeviceIoControl(
            IntPtr hDevice,
            uint dwIoControlCode,
            byte[] lpInBuffer,
            uint nInBufferSize,
            byte[] lpOutBuffer,
            uint nOutBufferSize,
            out uint lpBytesReturned,
            IntPtr lpOverlapped);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool CloseHandle(IntPtr hObject);

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern uint GetFileAttributesW(string lpFileName);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool GetFileInformationByHandle(
            IntPtr hFile,
            out BY_HANDLE_FILE_INFORMATION lpFileInformation);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool SetFilePointerEx(
            IntPtr hFile,
            long liDistanceToMove,
            out long lpNewFilePointer,
            uint dwMoveMethod);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool SetEndOfFile(IntPtr hFile);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool ReadFile(
            IntPtr hFile,
            byte[] lpBuffer,
            uint nNumberOfBytesToRead,
            out uint lpNumberOfBytesRead,
            IntPtr lpOverlapped);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool WriteFile(
            IntPtr hFile,
            byte[] lpBuffer,
            uint nNumberOfBytesToWrite,
            out uint lpNumberOfBytesWritten,
            IntPtr lpOverlapped);

        private sealed class LimitCandidate
        {
            public long TimestampMs;
            public int Limit;
            public string Source;
        }

        private static int Main(string[] args)
        {
            if (!HasApplyFlag(args))
            {
                return 2;
            }

            int? cliLimit = ParseCliLimit(args);
            string source;
            int targetLimit = ResolveBootLimit(cliLimit, out source);

            const string devicePath = @"\\.\ATKACPI\ASLDSRV";
            byte[] inBuf = new byte[16];
            BitConverter.GetBytes(0x53564544u).CopyTo(inBuf, 0);  // "DEVS"
            BitConverter.GetBytes(8u).CopyTo(inBuf, 4);
            BitConverter.GetBytes(0x00120057u).CopyTo(inBuf, 8);
            BitConverter.GetBytes((uint)targetLimit).CopyTo(inBuf, 12);

            byte[] outBuf = new byte[1024];
            const int maxAttempts = 25;

            for (int attempt = 1; attempt <= maxAttempts; attempt++)
            {
                IntPtr handle = CreateFileW(
                    devicePath,
                    GENERIC_READ | GENERIC_WRITE,
                    FILE_SHARE_READ | FILE_SHARE_WRITE,
                    IntPtr.Zero,
                    OPEN_EXISTING,
                    FILE_ATTRIBUTE_NORMAL,
                    IntPtr.Zero);

                if (handle != INVALID_HANDLE_VALUE && handle != IntPtr.Zero)
                {
                    try
                    {
                        Array.Clear(outBuf, 0, outBuf.Length);
                        uint bytesReturned;
                        bool ok = DeviceIoControl(
                            handle,
                            IOCTL_ATKACPI_DEVS,
                            inBuf,
                            (uint)inBuf.Length,
                            outBuf,
                            (uint)outBuf.Length,
                            out bytesReturned,
                            IntPtr.Zero);

                        uint resCode = (bytesReturned >= 4) ? BitConverter.ToUInt32(outBuf, 0) : 0u;
                        int err = ok ? 0 : Marshal.GetLastWin32Error();
                        if (ok && bytesReturned >= 4 && resCode == 1)
                        {
                            WriteBootLog(string.Format(
                                "Native BootLimit OK: limit={0}% source={1} attempt={2}/{3} res={4}",
                                targetLimit, source, attempt, maxAttempts, resCode));
                            return 0;
                        }

                        if (attempt == maxAttempts)
                        {
                            if (ok)
                            {
                                WriteBootLog(string.Format(
                                    "Native BootLimit DEVS rejected: limit={0}% source={1} attempt={2}/{3} bytes={4} res={5}",
                                    targetLimit, source, attempt, maxAttempts, bytesReturned, resCode));
                            }
                            else
                            {
                                WriteBootLog(string.Format(
                                    "Native BootLimit IOCTL failed after {0} attempts: limit={1}% source={2} err={3}",
                                    maxAttempts, targetLimit, source, err));
                            }
                            return 1;
                        }
                    }
                    finally
                    {
                        CloseHandle(handle);
                    }
                }
                else
                {
                    int err = Marshal.GetLastWin32Error();
                    if (attempt == maxAttempts)
                    {
                        WriteBootLog(string.Format(
                            "Native BootLimit CreateFileW failed after {0} attempts: limit={1}% source={2} err={3}",
                            maxAttempts, targetLimit, source, err));
                        return 1;
                    }
                }

                if (attempt < maxAttempts)
                {
                    Thread.Sleep(200);
                }
            }

            return 1;
        }

        private static bool HasApplyFlag(string[] args)
        {
            if (args == null) return false;
            for (int i = 0; i < args.Length; i++)
            {
                if (string.Equals(args[i], "--apply-boot-limit", StringComparison.OrdinalIgnoreCase))
                {
                    return true;
                }
            }
            return false;
        }

        private static int? ParseCliLimit(string[] args)
        {
            if (args == null) return null;
            for (int i = 0; i < args.Length - 1; i++)
            {
                if (string.Equals(args[i], "--limit", StringComparison.OrdinalIgnoreCase))
                {
                    int val;
                    if (int.TryParse(args[i + 1], out val) && IsValidLimit(val))
                    {
                        return val;
                    }
                }
            }
            return null;
        }

        private static bool IsValidLimit(int val)
        {
            return val == 60 || val == 80 || val == 100;
        }

        private static int ResolveBootLimit(int? cliLimit, out string source)
        {
            if (cliLimit.HasValue && IsValidLimit(cliLimit.Value))
            {
                source = "CLI";
                return cliLimit.Value;
            }

            // 1. Canonical PowerMaster_ASUS key (HKLM64\SOFTWARE\PowerMaster_ASUS\Battery)
            const string canonicalSubkey = @"SOFTWARE\PowerMaster_ASUS\Battery";
            var canonicalCandidates = new List<LimitCandidate>();
            ReadRegistryView(RegistryView.Registry64, "HKLM64_PM", canonicalSubkey, canonicalCandidates);
            if (canonicalCandidates.Count > 0)
            {
                source = canonicalCandidates[0].Source;
                return canonicalCandidates[0].Limit;
            }

            // 2. Fallback: legacy ASUS Optimization keys (HKLM64 / HKLM32)
            const string subkey = @"SOFTWARE\ASUS\ASUS System Control Interface\AsusOptimization";
            var candidates = new List<LimitCandidate>();

            ReadRegistryView(RegistryView.Registry64, "HKLM64", subkey, candidates);
            ReadRegistryView(RegistryView.Registry32, "HKLM32", subkey, candidates);

            if (candidates.Count > 0)
            {
                bool hasTimestamps = false;
                for (int i = 0; i < candidates.Count; i++)
                {
                    if (candidates[i].TimestampMs > 0)
                    {
                        hasTimestamps = true;
                        break;
                    }
                }

                if (hasTimestamps)
                {
                    candidates.Sort((a, b) => b.TimestampMs.CompareTo(a.TimestampMs));
                    source = candidates[0].Source;
                    return candidates[0].Limit;
                }

                if (candidates.Count > 1 && candidates[0].Limit != candidates[1].Limit)
                {
                    for (int i = 0; i < candidates.Count; i++)
                    {
                        if (candidates[i].Limit != 60)
                        {
                            source = candidates[i].Source;
                            return candidates[i].Limit;
                        }
                    }
                }

                source = candidates[0].Source;
                return candidates[0].Limit;
            }

            source = "FALLBACK_DEFAULT";
            return 60;
        }

        private static void ReadRegistryView(
            RegistryView view,
            string viewName,
            string subkey,
            List<LimitCandidate> candidates)
        {
            try
            {
                using (RegistryKey baseKey = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, view))
                using (RegistryKey key = baseKey.OpenSubKey(subkey, false))
                {
                    if (key == null) return;

                    int? viewLimit = null;
                    string viewSource = null;

                    string[] valueNames = { "ChargingRate", "ASUS_BATTERY_CHARGING_LIMIT" };
                    foreach (string valName in valueNames)
                    {
                        object raw = key.GetValue(valName);
                        if (raw != null)
                        {
                            int parsed;
                            if (int.TryParse(raw.ToString(), out parsed) && IsValidLimit(parsed))
                            {
                                viewLimit = parsed;
                                viewSource = viewName + ":" + valName;
                                break;
                            }
                        }
                    }

                    if (viewLimit.HasValue)
                    {
                        long ts = 0;
                        object rawTs = key.GetValue("ChargingRate_Timestamp");
                        if (rawTs != null)
                        {
                            long parsedTs;
                            if (long.TryParse(rawTs.ToString(), out parsedTs))
                            {
                                ts = parsedTs;
                            }
                        }
                        candidates.Add(new LimitCandidate
                        {
                            TimestampMs = ts,
                            Limit = viewLimit.Value,
                            Source = viewSource
                        });
                    }
                }
            }
            catch
            {
                // Ignore inaccessible registry view
            }
        }

        private static bool IsReparsePoint(string path)
        {
            uint attrs = GetFileAttributesW(path);
            if (attrs == INVALID_FILE_ATTRIBUTES) return false;
            return (attrs & FILE_ATTRIBUTE_REPARSE_POINT) != 0;
        }

        private static bool IsTrustedDirOwner(string dirPath)
        {
            try
            {
                DirectorySecurity sec = Directory.GetAccessControl(dirPath, AccessControlSections.Owner);
                IdentityReference owner = sec.GetOwner(typeof(SecurityIdentifier));
                if (owner == null) return false;
                string sid = owner.Value.ToUpperInvariant();
                return sid == "S-1-5-18" || sid == "S-1-5-32-544";
            }
            catch
            {
                return false;
            }
        }

        private static bool AppendLineSecure(string logPath, string line)
        {
            try
            {
                string parent = Path.GetDirectoryName(logPath);
                if (!string.IsNullOrEmpty(parent))
                {
                    if (!Directory.Exists(parent))
                    {
                        Directory.CreateDirectory(parent);
                    }
                    if (IsReparsePoint(parent) || !IsTrustedDirOwner(parent))
                    {
                        return false;
                    }
                }

                if (IsReparsePoint(logPath))
                {
                    return false;
                }

                // Открываем без FILE_APPEND_DATA для безопасной ротации на том же дескрипторе
                IntPtr handle = CreateFileW(
                    logPath,
                    FILE_READ_DATA | FILE_WRITE_DATA | FILE_READ_ATTRIBUTES | SYNCHRONIZE,
                    FILE_SHARE_READ | FILE_SHARE_WRITE,
                    IntPtr.Zero,
                    OPEN_ALWAYS,
                    FILE_ATTRIBUTE_NORMAL | FILE_FLAG_OPEN_REPARSE_POINT,
                    IntPtr.Zero);

                if (handle == INVALID_HANDLE_VALUE || handle == IntPtr.Zero)
                {
                    return false;
                }

                try
                {
                    BY_HANDLE_FILE_INFORMATION info;
                    if (!GetFileInformationByHandle(handle, out info))
                    {
                        return false;
                    }
                    if ((info.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) != 0 || info.nNumberOfLinks > 1)
                    {
                        return false;
                    }

                    long fileSize = ((long)info.nFileSizeHigh << 32) | info.nFileSizeLow;
                    long newPos;
                    byte[] payload = Encoding.UTF8.GetBytes(line + "\r\n");

                    if (fileSize >= MAX_LOG_BYTES)
                    {
                        int keepBytes = (int)Math.Min(fileSize, Math.Max(256L, MAX_LOG_BYTES / 2));
                        long seekOffset = Math.Max(0L, fileSize - keepBytes);
                        byte[] tailBuf = new byte[keepBytes];
                        uint bytesRead = 0;

                        if (SetFilePointerEx(handle, seekOffset, out newPos, FILE_BEGIN) &&
                            ReadFile(handle, tailBuf, (uint)keepBytes, out bytesRead, IntPtr.Zero) &&
                            bytesRead > 0)
                        {
                            int nlIdx = Array.IndexOf(tailBuf, (byte)'\n', 0, (int)bytesRead);
                            int startIdx = (nlIdx >= 0 && nlIdx + 1 < (int)bytesRead) ? nlIdx + 1 : 0;
                            int tailLen = (int)bytesRead - startIdx;

                            if (SetFilePointerEx(handle, 0L, out newPos, FILE_BEGIN) && SetEndOfFile(handle))
                            {
                                if (tailLen > 0)
                                {
                                    byte[] trimmed = new byte[tailLen];
                                    Buffer.BlockCopy(tailBuf, startIdx, trimmed, 0, tailLen);
                                    uint wTail;
                                    WriteFile(handle, trimmed, (uint)tailLen, out wTail, IntPtr.Zero);
                                }
                            }
                        }
                        else
                        {
                            if (SetFilePointerEx(handle, 0L, out newPos, FILE_BEGIN))
                            {
                                SetEndOfFile(handle);
                            }
                        }
                    }
                    else
                    {
                        SetFilePointerEx(handle, 0L, out newPos, FILE_END);
                    }

                    uint written;
                    return WriteFile(handle, payload, (uint)payload.Length, out written, IntPtr.Zero);
                }
                finally
                {
                    CloseHandle(handle);
                }
            }
            catch
            {
                return false;
            }
        }

        private static void WriteBootLog(string message)
        {
            string line = string.Format("{0:yyyy-MM-dd HH:mm:ss} | {1}", DateTime.Now, message);
            string programData = Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData);
            if (string.IsNullOrEmpty(programData)) programData = @"C:\ProgramData";
            string primaryLog = Path.Combine(programData, "PowerMaster_ASUS", "boot_limit.log");

            // Строго без fallback-лога в C:\Windows\Temp под SYSTEM
            AppendLineSecure(primaryLog, line);
        }
    }
}
