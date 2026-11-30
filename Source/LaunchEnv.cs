using System;

namespace M3AT
{
    // A development setting (M3AT_...) from the environment or, as autotest.sh passes them on, from the command line as
    // -M3AT_NAME=value. The game launched through Steam (steam -applaunch, which autotest.sh uses while Steam runs) doesn't
    // get the shell's environment, so a setting read from the environment alone never arrived.
    internal static class LaunchEnv
    {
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
            return null;
        }
    }
}
