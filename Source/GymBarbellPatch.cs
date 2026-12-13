using System.Collections.Generic;
using System.IO;
using System.Xml;
using Verse;

namespace M3AT
{
    // Gives the Rimbody meshes pack's barbells (its IsoRim.ModelDefs) one more model: nothing, for while one is being
    // lifted and drawn in the lifter's hands (the state WalkFigures.GymBarState names; ModelDef.byState, IsoRim Api 6). A
    // patch, as IsoRim loads its models before our code runs; its model is named by its whole path, as a ModelDef's paths
    // are read in its own mod's folder, the pack's. Patches/RimbodyBarbell.xml. (2026-12-13)
    public class GymBarbellPatch : PatchOperation
    {
        protected override bool ApplyWorker(XmlDocument xml)
        {
            ModContentPack own = null;
            foreach (ModContentPack mod in LoadedModManager.RunningModsListForReading)
            {
                if (mod.assemblies != null && mod.assemblies.loadedAssemblies.Contains(typeof(GymBarbellPatch).Assembly))
                {
                    own = mod;
                }
            }
            if (own == null)
            {
                Log.Warning("[M3AT] The barbells' empty model not added: M3AT's own folder not found while patching.");
                return true;
            }
            string empty = Path.GetFullPath(Path.Combine(own.RootDir, "Models", "nothing.obj"));
            List<XmlNode> found = new List<XmlNode>();
            foreach (XmlNode def in xml.SelectNodes("Defs/IsoRim.ModelDef[thingDef=\"Rimbody_Barbell\" or thingDef=\"Rimbody_PrimitiveBarbell\"]"))
            {
                found.Add(def);
            }
            foreach (XmlNode def in found)
            {
                XmlNode states = def.SelectSingleNode("byState") ?? def.AppendChild(xml.CreateElement("byState"));
                XmlNode li = states.AppendChild(xml.CreateElement("li"));
                li.AppendChild(xml.CreateElement("state")).InnerText = WalkFigures.GymBarInUse;
                li.AppendChild(xml.CreateElement("model")).InnerText = empty;
            }
            return true;
        }
    }
}
