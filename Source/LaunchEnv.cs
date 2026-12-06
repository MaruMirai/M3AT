using System;
using System.Collections.Generic;
using System.IO;
using Verse;

namespace M3AT
{
    // A development setting (M3AT_...) from the environment or, as autotest.sh passes them on, from the command line as
    // -M3AT_NAME=value. The game launched through Steam (steam -applaunch, which autotest.sh uses while Steam runs) doesn't
    // get the shell's environment, so a setting read from the environment alone never arrived.
    //
    // Started with -m3atTestArgs, the autotest's own arguments (-m3atTest=..., -m3atTestQuit, -M3AT_NAME=value...) are read
    // from <config>/M3AT/autotest_args.txt instead, one a line, which autotest.sh writes: Steam asks the player to allow
    // any launch arguments it hasn't seen before and, unanswered, started the game without them (or with the last ones it
    // was allowed), so every new scenario list or setting stalled the run. With the file, the game's arguments are always
    // the same.
    internal static class LaunchEnv
    {
        private static Dictionary<string, string> fileArgs;

        private static Dictionary<string, string> FileArgs
        {
            get
            {
                if (fileArgs == null)
                {
                    fileArgs = new Dictionary<string, string>();
                    if (GenCommandLine.CommandLineArgPassed("m3atTestArgs"))
                    {
                        try
                        {
                            string path = Path.Combine(GenFilePaths.ConfigFolderPath, "M3AT", "autotest_args.txt");
                            if (File.Exists(path))
                            {
                                foreach (string raw in File.ReadAllLines(path))
                                {
                                    string line = raw.Trim().TrimStart('-');
                                    if (line.Length == 0)
                                    {
                                        continue;
                                    }
                                    int eq = line.IndexOf('=');
                                    fileArgs[(eq >= 0 ? line.Substring(0, eq) : line).ToLowerInvariant()] = eq >= 0 ? line.Substring(eq + 1) : "";
                                }
                            }
                        }
                        catch (Exception e)
                        {
                            Log.Warning("[M3AT] reading autotest_args.txt failed: " + e.Message);
                        }
                    }
                }
                return fileArgs;
            }
        }

        internal static string Get(string name)
        {
            string v = Environment.GetEnvironmentVariable(name);
            if (!string.IsNullOrEmpty(v))
            {
                return v;
            }
            string flag = "-" + name + "=";
            foreach (string arg in Environment.GetCommandLineArgs())
            {
                if (arg.StartsWith(flag, StringComparison.Ordinal))
                {
                    return arg.Substring(flag.Length);
                }
            }
            return FileArgs.TryGetValue(name.ToLowerInvariant(), out v) && v.Length > 0 ? v : null;
        }

        // A test argument (-name=value) from the command line, else the file.
        internal static bool TestArg(string name, out string value)
        {
            if (GenCommandLine.TryGetCommandLineArg(name, out value))
            {
                return true;
            }
            return FileArgs.TryGetValue(name.ToLowerInvariant(), out value);
        }

        // A test flag (-name) on the command line, else in the file.
        internal static bool TestFlag(string name)
        {
            return GenCommandLine.CommandLineArgPassed(name) || FileArgs.ContainsKey(name.ToLowerInvariant());
        }
    }
}
