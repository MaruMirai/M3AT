using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using RimWorld;
using UnityEngine;
using Verse;

namespace M3AT
{
    // Hair drawn as Humanoid Alien Races body add-ons. Some races (Kiiro Race) give every pawn a blank hairstyle
    // (Kiiro_Null) and draw the hair as add-ons on the head instead: a front piece, a back piece drawn behind the body and
    // a tuft, each in variants HAR picks per pawn. The builder only knew hairstyles, so such a pawn was bald.
    //
    // Here those add-ons are put together into one hairstyle's sprites and given to the builder as any other: for each
    // view, the add-ons drawn behind the body first (with the race's own head cut out of them, as in 2D it is drawn over
    // them), then the pawn's own hairstyle, then the add-ons in front; then the whole moved and scaled so the race's head
    // in its sprite lands on the human head the builder fits hair to (HeadSprites), as the race's hair is drawn round its
    // own head, which may be another size and place in its frame (Kiiro's is about two thirds as wide as the human one).
    // A stand-in HairDef, never in the DefDatabase, names the combination (its texPath, which is the style's name in the
    // cache), and Read takes its sprites from here (Combined) rather than from a texture, so the cache, hats, the shell and
    // its outline treat it as any hairstyle.
    //
    // A hair add-on is one aligned with the head, coloured by the hair colour channel, with "hair" in its path, and not
    // small: one whose front sprite has under AddonLeast of the head's area in it is left out (Kiiro's ahoge, a thin
    // tuft, came out as its black outline painted on the crown). HAR is read by reflection, so it is not referenced.
    // Not yet: an add-on's own draw size and offsets (Kiiro's are 1 and none).
    internal sealed partial class HairBuilder
    {
        private const float AddonLeast = 0.15f;   // of the race's head's solid pixels, in the front view
        private const string AddonPrefix = "M3AT_HAR/";   // the stand-in hairstyles' texPath (and so cache folder)
        // The longest add-on name list kept readable in a stand-in's key, in characters. The key is a cache file's name, and
        // Windows takes at most 255 characters in one; a Milira with its expansions' add-ons had 31 hair add-ons, a 543
        // character name that could never be saved (player report, Nov 2026). Longer lists are the first name and a hash.
        private const int KeyLongest = 96;

        private static readonly Dictionary<string, Sprites> combined = new Dictionary<string, Sprites>();
        private static readonly Dictionary<Pawn, AddonHairOf> addonHairs = new Dictionary<Pawn, AddonHairOf>();
        private static readonly Dictionary<ThingDef, List<object>> raceHairAddons = new Dictionary<ThingDef, List<object>>();
        private static readonly Dictionary<string, HairDef> standIns = new Dictionary<string, HairDef>();
        private static readonly Dictionary<Texture, bool> smallAddon = new Dictionary<Texture, bool>();
        private static int[][] humanBoxes;   // the human head's box per view: south, east, north (c0, c1, r0, r1)
        private static bool addonFailed;

        private sealed class AddonHairOf
        {
            public Graphic[] graphics;   // the add-on graphics it was made from (CurrentGraphics)
            public HairDef own;
            public HairDef hair;
        }

        // HAR's members, found once.
        private static Type alienCompType;
        private static FieldInfo addonGraphicsField, alienRaceField, generalSettingsField, partGeneratorField, bodyAddonsField;
        private static FieldInfo addonPathField, alignWithHeadField, inFrontField;
        private static FieldInfo nodePropsField, propsGraphicField;   // AlienComp.nodeProps and each one's graphic (optional)
        private static readonly List<Graphic> scratchGraphics = new List<Graphic>();
        private static PropertyInfo colorChannelProp, universalProp;
        private static MethodInfo canDrawStaticMethod;   // BodyAddon.CanDrawAddonStatic(Pawn) (optional)
        private static bool harTried;

        // The hairstyle to draw for this pawn: its hair add-ons with its own hairstyle, or its own hairstyle if it has none.
        internal static HairDef HairOf(Pawn pawn)
        {
            HairDef pack = ExpansionApi.HairFor(pawn);
            if (pack != null)
            {
                return pack;   // a content pack's for its race (ExpansionApi 2)
            }
            HairDef own = pawn.story != null ? pawn.story.hairDef : null;
            if (addonFailed || pawn.story == null || !HarReady())
            {
                return own;
            }
            try
            {
                List<object> addons = RaceAddons(pawn.def);
                if (addons == null)
                {
                    return RaceFitted(pawn, own);   // its own hairstyle, drawn round the race's head
                }
                ThingComp comp = null;
                foreach (ThingComp c in pawn.AllComps)
                {
                    if (alienCompType.IsInstanceOfType(c))
                    {
                        comp = c;
                        break;
                    }
                }
                if (comp == null || !CurrentGraphics(comp, scratchGraphics))
                {
                    return own;
                }
                AddonHairOf was;
                if (addonHairs.TryGetValue(pawn, out was) && was.own == own && Same(was.graphics, scratchGraphics))
                {
                    return was.hair ?? own;
                }
                Graphic[] graphics = scratchGraphics.ToArray();
                HairDef made = Make(pawn, own, addons, graphics);
                if (addonHairs.Count > 512)
                {
                    addonHairs.Clear();
                }
                addonHairs[pawn] = new AddonHairOf { graphics = graphics, own = own, hair = made };
                return made ?? own;
            }
            catch (Exception e)
            {
                addonFailed = true;
                Log.Warning(Tag + "couldn't read Humanoid Alien Races' hair add-ons, so those races' hair is their hairstyle alone: " + e.Message);
                return own;
            }
        }

        // The graphic each of the pawn's add-ons draws now, into the list; false if HAR has made none.
        //
        // From each add-on's render node properties (AlienComp.nodeProps, their graphic), not AlienComp.addonGraphics:
        // HAR makes that list anew each time the render tree is resolved again (a change of apparel, a wound, a mood ...),
        // but after the first time adds to it only the add-ons whose graphic changed (GetGraphic with precheckCompare
        // returns null for one whose path and colours are the same), so a pawn whose tree had been resolved twice had
        // none of its hair in it, or only some, and was drawn bald, or with its front hair but not its back. The node
        // properties keep every add-on's graphic, in the race's add-on order. addonGraphics only if they can't be read.
        private static bool CurrentGraphics(ThingComp comp, List<Graphic> into)
        {
            into.Clear();
            IList props = nodePropsField != null && propsGraphicField != null ? nodePropsField.GetValue(comp) as IList : null;
            if (props != null)
            {
                foreach (object p in props)
                {
                    Graphic g = p != null && propsGraphicField.DeclaringType.IsInstanceOfType(p) ? propsGraphicField.GetValue(p) as Graphic : null;
                    if (g != null)
                    {
                        into.Add(g);
                    }
                }
                if (into.Count > 0)
                {
                    return true;
                }
            }
            IList list = addonGraphicsField.GetValue(comp) as IList;
            if (list == null)
            {
                return false;
            }
            foreach (object o in list)
            {
                Graphic g = o as Graphic;
                if (g != null)
                {
                    into.Add(g);
                }
            }
            return true;
        }

        private static bool Same(Graphic[] was, List<Graphic> now)
        {
            if (was == null || was.Length != now.Count)
            {
                return false;
            }
            for (int i = 0; i < was.Length; i++)
            {
                if (!ReferenceEquals(was[i], now[i]))
                {
                    return false;
                }
            }
            return true;
        }

        // The sprites of a stand-in hairstyle, for Read.
        private static bool Combined(string texPath, out Sprites sp)
        {
            sp = null;
            return texPath != null && texPath.StartsWith(AddonPrefix, StringComparison.Ordinal) && combined.TryGetValue(texPath, out sp);
        }

        private static bool HarReady()
        {
            if (harTried)
            {
                return alienCompType != null;
            }
            harTried = true;
            Type race = GenTypes.GetTypeInAnyAssembly("AlienRace.ThingDef_AlienRace");
            Type comp = GenTypes.GetTypeInAnyAssembly("AlienRace.AlienPartGenerator+AlienComp");
            Type settings = GenTypes.GetTypeInAnyAssembly("AlienRace.ThingDef_AlienRace+AlienSettings");
            Type general = GenTypes.GetTypeInAnyAssembly("AlienRace.GeneralSettings");
            Type generator = GenTypes.GetTypeInAnyAssembly("AlienRace.AlienPartGenerator");
            Type addon = GenTypes.GetTypeInAnyAssembly("AlienRace.AlienPartGenerator+BodyAddon");
            Type utilities = GenTypes.GetTypeInAnyAssembly("AlienRace.Utilities");
            if (race == null || comp == null || settings == null || general == null || generator == null || addon == null)
            {
                return false;   // HAR isn't loaded
            }
            BindingFlags all = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance;
            alienRaceField = race.GetField("alienRace", all);
            generalSettingsField = settings.GetField("generalSettings", all);
            partGeneratorField = general.GetField("alienPartGenerator", all);
            bodyAddonsField = generator.GetField("bodyAddons", all);
            addonGraphicsField = comp.GetField("addonGraphics", all);
            nodePropsField = comp.GetField("nodeProps", all);
            Type nodeProps = GenTypes.GetTypeInAnyAssembly("AlienRace.AlienPawnRenderNodeProperties_BodyAddon");
            propsGraphicField = nodeProps != null ? nodeProps.GetField("graphic", all) : null;
            addonPathField = addon.GetField("path", all | BindingFlags.FlattenHierarchy);
            for (Type t = addon; addonPathField == null && t != null; t = t.BaseType)
            {
                addonPathField = t.GetField("path", all);
            }
            alignWithHeadField = addon.GetField("alignWithHead", all);
            inFrontField = addon.GetField("inFrontOfBody", all);
            colorChannelProp = addon.GetProperty("ColorChannel", all);
            canDrawStaticMethod = addon.GetMethod("CanDrawAddonStatic", BindingFlags.Public | BindingFlags.Instance, null, new[] { typeof(Pawn) }, null);
            universalProp = utilities != null ? utilities.GetProperty("UniversalBodyAddons", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static) : null;
            if (alienRaceField == null || generalSettingsField == null || partGeneratorField == null || bodyAddonsField == null || addonGraphicsField == null
                || addonPathField == null || alignWithHeadField == null || inFrontField == null || colorChannelProp == null)
            {
                Log.Warning(Tag + "Humanoid Alien Races' add-ons aren't where they were (its code has changed?), so hair drawn as add-ons is left off.");
                return false;
            }
            alienCompType = comp;
            return true;
        }

        // The race's add-ons that could be hair (by its definition; whether each is big enough is seen from its sprite),
        // or null if none: every add-on, its own and HAR's universal ones, in the order HAR makes their graphics.
        private static List<object> RaceAddons(ThingDef race)
        {
            List<object> found;
            if (raceHairAddons.TryGetValue(race, out found))
            {
                return found;
            }
            found = null;
            object settings = alienRaceField.DeclaringType.IsInstanceOfType(race) ? alienRaceField.GetValue(race) : null;
            object general = settings != null ? generalSettingsField.GetValue(settings) : null;
            object generator = general != null ? partGeneratorField.GetValue(general) : null;
            IEnumerable own = generator != null ? bodyAddonsField.GetValue(generator) as IEnumerable : null;
            List<object> addons = new List<object>();
            if (own != null)
            {
                foreach (object a in own)
                {
                    addons.Add(a);
                }
            }
            IEnumerable universal = universalProp != null ? universalProp.GetValue(null) as IEnumerable : null;
            if (universal != null)
            {
                foreach (object a in universal)
                {
                    addons.Add(a);
                }
            }
            foreach (object a in addons)
            {
                if (IsHairAddon(a))
                {
                    found = addons;
                    break;
                }
            }
            raceHairAddons[race] = found;
            if (found != null)
            {
                Log.Message(Tag + race.defName + " draws its hair as Humanoid Alien Races add-ons; the chibi's hair is built from them.");
            }
            return found;
        }

        private static readonly Dictionary<string, bool> raceHasAddon = new Dictionary<string, bool>();

        // True if the race is one of PartUsers.CatLikeRaces and has an add-on with this word ("ear", "tail"): RaceHasAddon.
        internal static bool CatLikeAddon(ThingDef race, string word)
        {
            return race != null && PartUsers.CatLikeRaces.ContainsKey(race.defName) && RaceHasAddon(race, word);
        }

        // True if the race has a Humanoid Alien Races add-on with this word (lower case) in its file name, split at
        // capitals and anything not a letter ("RightEar": right, ear), plural or not: its ears or tail, which the chibi
        // draws as its own cat ears and tail (CatEars.cs, CatTail.cs).
        internal static bool RaceHasAddon(ThingDef race, string word)
        {
            if (addonFailed || race == null || !HarReady())
            {
                return false;
            }
            string key = race.defName + "/" + word;
            bool has;
            if (raceHasAddon.TryGetValue(key, out has))
            {
                return has;
            }
            has = false;
            try
            {
                object settings = alienRaceField.DeclaringType.IsInstanceOfType(race) ? alienRaceField.GetValue(race) : null;
                object general = settings != null ? generalSettingsField.GetValue(settings) : null;
                object generator = general != null ? partGeneratorField.GetValue(general) : null;
                IEnumerable own = generator != null ? bodyAddonsField.GetValue(generator) as IEnumerable : null;
                if (own != null)
                {
                    foreach (object a in own)
                    {
                        string path = addonPathField.GetValue(a) as string;
                        if (path != null && WordsOf(System.IO.Path.GetFileName(path)).Exists(w => w == word || w == word + "s"))
                        {
                            has = true;
                            break;
                        }
                    }
                }
            }
            catch (Exception e)
            {
                Log.Warning(Tag + "couldn't read Humanoid Alien Races' add-ons of " + race.defName + ": " + e.Message);
            }
            raceHasAddon[key] = has;
            if (has)
            {
                Log.Message(Tag + race.defName + " has a Humanoid Alien Races " + word + " add-on; the chibi gives it its own " + word + (word == "ear" ? "s" : "") + ".");
            }
            return has;
        }

        // For BuiltPartsOff.cs: a HAR add-on's own path as its race defines it (not the graphic's, which has the variant
        // and body type in it), or null.
        internal static string AddonPathOf(object addon)
        {
            if (addon == null || addonFailed || !HarReady())
            {
                return null;
            }
            try
            {
                return addonPathField.GetValue(addon) as string;
            }
            catch (Exception)
            {
                return null;
            }
        }

        private static readonly string[] PartWords = { "ear", "tail", "tailbit", "horn", "wing", "fin", "feather", "antenna", "antler" };

        // For BuiltPartsOff.cs: the file names of the race's own add-ons that are built as parts from their pictures: an
        // ear, tail, horn, wing or the like by its words, not a hair or head add-on. (Which of them a pawn really gets, and
        // whether one is a marking left out, is only seen on a pawn: the M3AT look view lists those.)
        internal static List<string> PartAddonFiles(ThingDef race)
        {
            List<string> files = new List<string>();
            if (addonFailed || race == null || !HarReady())
            {
                return files;
            }
            try
            {
                object settings = alienRaceField.DeclaringType.IsInstanceOfType(race) ? alienRaceField.GetValue(race) : null;
                object general = settings != null ? generalSettingsField.GetValue(settings) : null;
                object generator = general != null ? partGeneratorField.GetValue(general) : null;
                IEnumerable own = generator != null ? bodyAddonsField.GetValue(generator) as IEnumerable : null;
                if (own == null)
                {
                    return files;
                }
                foreach (object a in own)
                {
                    string path = addonPathField.GetValue(a) as string;
                    if (path == null || IsHairAddon(a) || IsHeadAddon(a))
                    {
                        continue;
                    }
                    string file = System.IO.Path.GetFileName(path);
                    List<string> words = WordsOf(file);
                    if (words.Exists(w => Array.IndexOf(PartWords, w) >= 0 || Array.IndexOf(PartWords, w.TrimEnd('s')) >= 0) && !files.Contains(file))
                    {
                        files.Add(file);
                    }
                }
            }
            catch (Exception e)
            {
                Log.Warning(Tag + "couldn't read Humanoid Alien Races' add-ons of " + race.defName + ": " + e.Message);
            }
            return files;
        }

        private static List<string> WordsOf(string name)
        {
            List<string> words = new List<string>();
            System.Text.StringBuilder w = new System.Text.StringBuilder();
            for (int i = 0; i < name.Length; i++)
            {
                char c = name[i];
                // A capital starts a word after a small letter, or after capitals when a small letter follows it (the last
                // capital of an acronym run begins the next word: Maru's MRTail is mr and tail, not mrtail, which no add-on
                // test knew for a tail).
                bool starts = char.IsUpper(c) && w.Length > 0
                    && (!char.IsUpper(name[i - 1]) || (i + 1 < name.Length && char.IsLower(name[i + 1])));
                if (!char.IsLetter(c) || starts)
                {
                    if (w.Length > 0)
                    {
                        words.Add(w.ToString().ToLowerInvariant());
                    }
                    w.Clear();
                }
                if (char.IsLetter(c))
                {
                    w.Append(c);
                }
            }
            if (w.Length > 0)
            {
                words.Add(w.ToString().ToLowerInvariant());
            }
            return words;
        }

        // For AddonParts.cs: whether a HAR add-on is one of the hair ones built into the hair here.
        internal static bool HairAddon(object addon)
        {
            return !addonFailed && HarReady() && IsHairAddon(addon);
        }

        // For AddonParts.cs: whether a graphic of the race's is one of its hair add-ons (its add-on found by path, as Make
        // finds it), which the hair is built from and so isn't a part of its own.
        internal static bool HairGraphic(ThingDef race, string path)
        {
            if (addonFailed || race == null || path == null || !HarReady())
            {
                return false;
            }
            List<object> addons = RaceAddons(race);
            if (addons == null)
            {
                return false;   // none of its add-ons is hair
            }
            object best = AddonOfPath(addons, path);
            return best != null && IsHairAddon(best);
        }

        // The add-on a graphic's path is from: the one with a path its own starts with (the longest such), among each
        // add-on's own path and those of its extended graphics (HAR's variants by gene, age, body type ...: Miho's head is
        // Miho/HeadArctic/Head with the arctic gene, whose add-on's path is Miho/Head/Head), or null.
        private static object AddonOfPath(List<object> addons, string path)
        {
            object best = null;
            int bestLength = -1;
            foreach (object a in addons)
            {
                foreach (string own in PathsOf(a))
                {
                    if (own.Length > bestLength && path.StartsWith(own, StringComparison.OrdinalIgnoreCase))
                    {
                        best = a;
                        bestLength = own.Length;
                    }
                }
            }
            return best;
        }

        private static readonly Dictionary<object, List<string>> addonPaths = new Dictionary<object, List<string>>();

        // Every path an add-on may draw from: its path, paths and pathsFallback, and its extended graphics', nested.
        private static List<string> PathsOf(object addon)
        {
            List<string> found;
            lock (addonPaths)
            {
                if (addonPaths.TryGetValue(addon, out found))
                {
                    return found;
                }
            }
            found = new List<string>();
            try
            {
                GatherPaths(addon, found, 0);
            }
            catch (Exception)
            {
                // Its own path, below, is enough to go on.
            }
            string main = addonPathField.GetValue(addon) as string;
            if (main != null && !found.Contains(main))
            {
                found.Add(main);
            }
            lock (addonPaths)
            {
                addonPaths[addon] = found;
            }
            return found;
        }

        private static void GatherPaths(object graphic, List<string> into, int depth)
        {
            if (graphic == null || depth > 8)
            {
                return;
            }
            Type t = graphic.GetType();
            foreach (string name in new[] { "path", "paths", "pathsFallback" })
            {
                FieldInfo f = FieldOf(t, name);
                object v = f != null ? f.GetValue(graphic) : null;
                string one = v as string;
                if (!string.IsNullOrEmpty(one) && !into.Contains(one))
                {
                    into.Add(one);
                }
                IEnumerable many = v as IList<string>;
                if (many != null)
                {
                    foreach (string p in many)
                    {
                        if (!string.IsNullOrEmpty(p) && !into.Contains(p))
                        {
                            into.Add(p);
                        }
                    }
                }
            }
            FieldInfo nested = FieldOf(t, "extendedGraphics");
            IEnumerable children = nested != null ? nested.GetValue(graphic) as IEnumerable : null;
            if (children != null)
            {
                foreach (object c in children)
                {
                    GatherPaths(c, into, depth + 1);
                }
            }
        }

        // For AddonParts.cs: a file name's words (WordsOf).
        internal static List<string> AddonWords(string name)
        {
            return WordsOf(name ?? "");
        }

        // Whether HAR would give this pawn the add-on at all: its conditions that can't change from moment to moment
        // (backstory, genes, gender, body part, head and body type...), which HAR tests before making its render node.
        // Those that can (posture, rot) are left out, as the chibi is drawn in every posture. HAR makes every add-on's
        // graphic whatever its conditions, so without this a Milira with Milira Imperium and its kin had the hair of each
        // of their ~15 named characters (each kept to that character's backstory, the race's own hair kept from them by a
        // Not) laid into one (player report, Nov 2026). True if it can't be asked.
        private static bool DrawsFor(object addon, Pawn pawn)
        {
            if (canDrawStaticMethod == null || addon == null)
            {
                return true;
            }
            try
            {
                return (bool)canDrawStaticMethod.Invoke(addon, new object[] { pawn });
            }
            catch (Exception e)
            {
                canDrawStaticMethod = null;
                Log.Warning(Tag + "couldn't ask Humanoid Alien Races whether an add-on is drawn for a pawn, so every hair add-on is laid: " + (e.InnerException ?? e).Message);
                return true;
            }
        }

        // HAR's "base" channel is white: art painted in its own colours (Maru Race's hair, head and ears, each variant its
        // own picture), drawn untinted (UntintedHair).
        private static bool IsHairAddon(object addon)
        {
            string path = addonPathField.GetValue(addon) as string;
            string channel = colorChannelProp.GetValue(addon) as string;
            return path != null && (bool)alignWithHeadField.GetValue(addon) && (channel == "hair" || channel == BaseChannel)
                && path.IndexOf("hair", StringComparison.OrdinalIgnoreCase) >= 0;
        }

        private const string BaseChannel = "base";

        // Whether a stand-in hairstyle is made only of add-ons in their own colours (the base channel), so it is drawn
        // white rather than in the pawn's hair colour, as HAR draws them.
        internal static bool UntintedHair(HairDef hair)
        {
            return hair != null && untintedHairs.Contains(hair);
        }

        private static readonly HashSet<HairDef> untintedHairs = new HashSet<HairDef>();

        private static string OwnKey(HairDef own)
        {
            return own != null && own.texPath != null ? "+" + GenText.SanitizeFilename(own.defName) : "";
        }

        // The add-on names' part of a stand-in's key: as it is if short, else the first name, how many and a hash of them
        // all (FNV-1a, the same every session: string.GetHashCode is not), so a change in the list still makes a new key.
        private static string BoundedKey(string names, int count)
        {
            if (names.Length <= KeyLongest)
            {
                return names;
            }
            ulong h = 14695981039346656037UL;
            foreach (char c in names)
            {
                h ^= c;
                h *= 1099511628211UL;
            }
            string first = names.Split('+')[0];
            if (first.Length > 48)
            {
                first = first.Substring(0, 48);
            }
            return first + "+" + (count - 1) + "more-" + h.ToString("x16");
        }

        // The stand-in hairstyle for these add-on graphics, its sprites put together; null if none of them is hair.
        //
        // Each add-on is laid in each view by the layer HAR draws it at there (LayerOf), against the head's: below it, it
        // is behind the head (cut by the head, and left out of the front view); above it, over the head. HAR's
        // inFrontOfBody alone doesn't say which: Miho's front hair is inFrontOfBody false with a layerOffset of -0.326,
        // which HAR draws at -0.3 - -0.326 = +0.026, over its head; taken as behind, it lost its front view and had the
        // head cut out of the others, leaving a ring of hair round the back (a mullet) or nothing (bald).
        // The head is the race's head add-on where it has one (HeadAddonPixels: Miho draws a blank head and its real head
        // as an add-on), else the pawn's head sprite.
        private static HairDef Make(Pawn pawn, HairDef own, List<object> addons, IList graphics)
        {
            // Each graphic's add-on, by path (AddonOfPath), as HAR leaves out of its list any add-on with no graphic, so the
            // two lists don't line up by index.
            // HAR's list can hold a graphic twice (Kiiro's did), which would lay its art over itself, so each path once.
            List<Graphic> hair = new List<Graphic>();
            List<object> hairAddons = new List<object>();
            List<Graphic> heads = new List<Graphic>();
            List<object> headAddons = new List<object>();
            HashSet<string> seen = new HashSet<string>();
            foreach (object o in graphics)
            {
                Graphic g = o as Graphic;
                if (g == null || g.path == null || !seen.Add(g.path))
                {
                    continue;
                }
                object best = AddonOfPath(addons, g.path);
                if (best != null && !DrawsFor(best, pawn))
                {
                    continue;   // not this pawn's (a named character's hair, a gene's)
                }
                if (best != null && IsHairAddon(best))
                {
                    hair.Add(g);
                    hairAddons.Add(best);
                }
                else if (best != null && IsHeadAddon(best))
                {
                    heads.Add(g);   // (Miho's list has a ghoul's blank head add-on, from its Facial Animation patch, ahead of its head)
                    headAddons.Add(best);
                }
            }
            if (hair.Count == 0)
            {
                return null;
            }
            // The first head add-on with a head in it: HAR makes every add-on's graphic whatever its conditions.
            Graphic headGraphic = null;
            object headAddon = null;
            Color32[][] headPx = null;
            for (int i = 0; i < heads.Count && headPx == null; i++)
            {
                headPx = HeadAddonPixels(pawn, heads[i]);
                if (headPx != null)
                {
                    headGraphic = heads[i];
                    headAddon = headAddons[i];
                }
            }
            // No head add-on with a head in it (Maru with its Facial Animation patch, which makes its head add-on clear, its
            // head type's art being clear already): Facial Animation's head, laid in the hair's frame.
            bool faHead = false;
            if (headPx == null && hair.Count > 0)
            {
                headPx = WalkFigures.FaHeadInFrameOf(pawn, hair[0], Size);
                faHead = headPx != null && Array.Exists(headPx[0], c => c.a >= Solid);
                headPx = faHead ? headPx : null;
            }
            if (headPx == null)
            {
                headPx = HeadPixels(pawn);
            }
            if (headPx == null || !HumanBoxes())
            {
                return null;   // no head to fit it by
            }
            int headArea = 0;
            foreach (Color32 c in headPx[0])
            {
                headArea += c.a >= Solid ? 1 : 0;
            }
            bool female = pawn.gender == Gender.Female;
            float[] headLayer = new float[3];
            for (int v = 0; v < 3; v++)
            {
                headLayer[v] = headAddon != null ? LayerOf(headAddon, v, female) : 0f;
                if (float.IsNaN(headLayer[v]))
                {
                    headLayer[v] = 0f;
                }
            }
            // Each hair add-on's views (null if too small to count as hair) and whether it is behind the head in each.
            List<Color32[][]> views = new List<Color32[][]>();
            List<float[]> layerOf = new List<float[]>();
            List<string> keyNames = new List<string>();
            string key = "";
            for (int i = 0; i < hair.Count; i++)
            {
                Color32[][] px = AddonViews(hair[i], headArea);
                if (px == null)
                {
                    continue;
                }
                float[] layer = new float[3];
                for (int v = 0; v < 3; v++)
                {
                    layer[v] = LayerOf(hairAddons[i], v, female);
                    if (float.IsNaN(layer[v]))
                    {
                        layer[v] = (bool)inFrontField.GetValue(hairAddons[i]) ? headLayer[v] + 1f : headLayer[v] - 1f;   // HAR's offsets unread: by inFrontOfBody
                    }
                }
                views.Add(px);
                layerOf.Add(layer);
                keyNames.Add(System.IO.Path.GetFileName(hair[i].path));
                key += (key.Length > 0 ? "+" : "") + System.IO.Path.GetFileName(hair[i].path);
            }
            if (key.Length == 0)
            {
                return null;
            }
            Sprites ownSprites = own != null && own.texPath != null ? Read(own.texPath) : null;
            bool ownHair = false;
            Color32[][] layers = new Color32[3][];
            for (int v = 0; v < 3; v++)
            {
                layers[v] = new Color32[Size * Size];
                // In HAR's order in this view: behind the head (cut by it; none in the front view, below), the pawn's own
                // hairstyle (drawn on the head as these are), then over the head.
                int view = v;
                List<int> order = new List<int>();
                for (int k = 0; k < views.Count; k++)
                {
                    order.Add(k);
                }
                order.Sort((a, b) => layerOf[a][view] != layerOf[b][view] ? layerOf[a][view].CompareTo(layerOf[b][view]) : a.CompareTo(b));
                bool ownDone = false;
                foreach (int k in order)
                {
                    bool behind = layerOf[k][v] < headLayer[v];
                    if (!behind && !ownDone)
                    {
                        ownHair |= LayOwn(layers[v], ownSprites, v);
                        ownDone = true;
                    }
                    LayView(layers[v], views[k][v], behind ? headPx[v] : null, v);
                }
                if (!ownDone)
                {
                    ownHair |= LayOwn(layers[v], ownSprites, v);
                }
            }
            key = AddonPrefix + GenText.SanitizeFilename(pawn.def.defName) + "/" + BoundedKey(GenText.SanitizeFilename(key), keyNames.Count) + (ownHair ? OwnKey(own) : "");
            HairDef def;
            if (standIns.TryGetValue(key, out def))
            {
                return def;
            }
            Color32[][] fitted = new Color32[3][];
            for (int v = 0; v < 3; v++)
            {
                fitted[v] = FitToHuman(layers[v], headPx[v], humanBoxes[v]);
            }
            combined[key] = From(fitted[0], fitted[1], fitted[2]);
            System.Text.StringBuilder laid = new System.Text.StringBuilder();
            for (int k = 0; k < views.Count; k++)
            {
                laid.Append(k > 0 ? "; " : "").Append(keyNames[k]).Append(" at ").Append(string.Join(", ", Array.ConvertAll(layerOf[k], l => l.ToString("+0.000;-0.000"))));
            }
            Log.Message(Tag + key + ": laid by HAR's layers (south, east, north) against the head's " + string.Join(", ", Array.ConvertAll(headLayer, l => l.ToString("+0.000;-0.000")))
                + " (" + (headAddon != null ? "its head add-on " + headGraphic.path : faHead ? "Facial Animation's head" : "the head type's sprite") + (headAddon == null && heads.Count > 0 ? ", its head add-ons too faint" : "") + "): " + laid + ".");
            def = new HairDef { defName = "M3AT_" + key.Replace('/', '_'), label = own != null ? own.label : "hair", texPath = key };
            standIns[key] = def;
            if (!ownHair && hairAddons.TrueForAll(a => (colorChannelProp.GetValue(a) as string) == BaseChannel))
            {
                untintedHairs.Add(def);
            }
            return def;
        }

        // The pawn's own hairstyle's view laid over the layer; true if it has any hair.
        private static bool LayOwn(Color32[] layer, Sprites own, int v)
        {
            if (own == null)
            {
                return false;
            }
            Color32[] over = own.px[v];
            bool any = false;
            foreach (Color32 c in over)
            {
                any |= c.a >= Solid;
            }
            Over(layer, over);
            return any;
        }

        // ---- HAR's layers and the race's head add-on.
        private static FieldInfo offsetsField, femaleOffsetsField, defaultOffsetsField, layerInvertField;
        private static bool layersTried, layersFailed;
        private static readonly string[] ViewNames = { "south", "east", "north" };

        // The layer HAR draws a head-aligned add-on at in a view (0 south, 1 east, 2 north), relative to the head
        // (AlienPawnRenderNodeWorker_BodyAddon.OffsetFor): its default and own (a female's own if it has them) layer
        // offsets there, l, then 0.3 + l in front of the body or -0.3 - l behind, turned round from the north with
        // layerInvert. NaN if HAR's offsets can't be read.
        private static float LayerOf(object addon, int view, bool female)
        {
            if (!layersTried)
            {
                layersTried = true;
                BindingFlags all = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance;
                Type t = addon.GetType();
                offsetsField = t.GetField("offsets", all);
                femaleOffsetsField = t.GetField("femaleOffsets", all);
                defaultOffsetsField = t.GetField("defaultOffsets", all);
                layerInvertField = t.GetField("layerInvert", all);
                layersFailed = offsetsField == null || layerInvertField == null;
                if (layersFailed)
                {
                    Log.Warning(Tag + "Humanoid Alien Races' add-on offsets aren't where they were, so add-on hair is laid by inFrontOfBody alone.");
                }
            }
            if (layersFailed)
            {
                return float.NaN;
            }
            object mine = female && femaleOffsetsField != null ? femaleOffsetsField.GetValue(addon) : null;
            float l = LayerIn(defaultOffsetsField != null ? defaultOffsetsField.GetValue(addon) : null, view)
                + LayerIn(mine ?? offsetsField.GetValue(addon), view);
            if (float.IsNaN(l))
            {
                return float.NaN;
            }
            float y = (bool)inFrontField.GetValue(addon) ? 0.3f + l : -0.3f - l;
            return view == 2 && (bool)layerInvertField.GetValue(addon) ? -y : y;
        }

        // A DirectionalOffset's layerOffset for a view (0 if it or that view's offset is null).
        private static float LayerIn(object directional, int view)
        {
            if (directional == null)
            {
                return 0f;
            }
            FieldInfo facing = FieldOf(directional.GetType(), ViewNames[view]);
            object rotation = facing != null ? facing.GetValue(directional) : null;
            if (facing == null)
            {
                return float.NaN;
            }
            if (rotation == null)
            {
                return 0f;
            }
            FieldInfo layer = FieldOf(rotation.GetType(), "layerOffset");
            return layer != null ? (float)layer.GetValue(rotation) : float.NaN;
        }

        private static FieldInfo FieldOf(Type t, string name)
        {
            FieldInfo f;
            string key = t.FullName + "." + name;
            lock (layerFieldsByName)
            {
                if (!layerFieldsByName.TryGetValue(key, out f))
                {
                    f = t.GetField(name, BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                    layerFieldsByName[key] = f;
                }
            }
            return f;
        }

        private static readonly Dictionary<string, FieldInfo> layerFieldsByName = new Dictionary<string, FieldInfo>();

        // A race's head drawn as an add-on (Miho's: its head type's sprite is blank): aligned with the head, in the skin's
        // colour or its own (base: Maru's), "head" a word of its file name or "head" straight after a capital (Maru's
        // Female_MRhead, whose words are female and mrhead). Not any word ending in head: Maru's vacsuit helmet add-on,
        // MR_SpaceheadA, was taken for its head.
        private static bool IsHeadAddon(object addon)
        {
            string path = addonPathField.GetValue(addon) as string;
            string channel = colorChannelProp.GetValue(addon) as string;
            if (path == null || !(bool)alignWithHeadField.GetValue(addon) || (channel != "skin" && channel != BaseChannel))
            {
                return false;
            }
            string file = System.IO.Path.GetFileName(path);
            if (WordsOf(file).Contains("head"))
            {
                return true;
            }
            for (int i = file.IndexOf("head", StringComparison.Ordinal); i > 0; i = file.IndexOf("head", i + 1, StringComparison.Ordinal))
            {
                if (char.IsUpper(file[i - 1]))
                {
                    return true;
                }
            }
            return false;
        }

        // For AddonParts.cs: whether a HAR add-on is the race's head drawn as an add-on (IsHeadAddon).
        internal static bool HeadAddon(object addon)
        {
            return !addonFailed && HarReady() && IsHeadAddon(addon);
        }

        // The head add-on's south, east and north views, or null if it doesn't read or is nearly blank (a ghoul's blank
        // head add-on): under half the pawn's head type sprite's solid pixels in front.
        private static Color32[][] HeadAddonPixels(Pawn pawn, Graphic g)
        {
            Color32[][] px = AddonViews(g, 0);
            Color32[][] own = HeadPixels(pawn);
            if (px == null)
            {
                return null;
            }
            int area = 0, ownArea = 0;
            foreach (Color32 c in px[0])
            {
                area += c.a >= Solid ? 1 : 0;
            }
            if (own != null)
            {
                foreach (Color32 c in own[0])
                {
                    ownArea += c.a >= Solid ? 1 : 0;
                }
            }
            return area * 2 < ownArea || area == 0 ? null : px;
        }

        // The pawn's head sprite's south, east and north views (the east from the west mirrored if it has none), or null.
        private static Color32[][] HeadPixels(Pawn pawn)
        {
            string head = pawn.story != null && pawn.story.headType != null ? pawn.story.headType.graphicPath : null;
            if (head == null)
            {
                return null;
            }
            Texture2D[] heads = new Texture2D[3];
            string[] views = { "_south", "_east", "_north" };
            for (int v = 0; v < 3; v++)
            {
                heads[v] = ContentFinder<Texture2D>.Get(head + views[v], false);
            }
            if (heads[1] == null)
            {
                heads[1] = ContentFinder<Texture2D>.Get(head + "_west", false);   // mirrored below
            }
            Color32[][] headPx = new Color32[3][];
            for (int v = 0; v < 3; v++)
            {
                headPx[v] = heads[v] != null ? Pixels(heads[v], v == 1 && heads[1].name.EndsWith("_west", StringComparison.Ordinal)) : null;
                if (headPx[v] == null)
                {
                    return null;
                }
            }
            return headPx;
        }

        // ---- Another race's hairstyle, fitted as its add-on hair is.

        // In 2D a hairstyle is drawn over the pawn's own head sprite as it is, so on a race whose head is another size or
        // place in its frame the hair sits round that head: Ratkin's is 0.28 of its frame wide against the human head's
        // 0.36, and lower; Milira's wider and shorter. The builder fits every style to the human head (HeadSprites), so on
        // those races the hair came out too narrow and too low, the fringe down over the eyes Facial Animation draws for
        // the human layout. So for a race other than the human (one of Humanoid Alien Races' races, whose hair isn't its
        // add-ons) whose head box is more than RaceHeadSlack of the frame off the human one on any side, its hairstyle is
        // given to the builder fitted from that head to the human one (FitToHuman, as the add-on hair is), as a stand-in
        // named for the race, the head and the style (each built and cached once).
        private const float RaceHeadSlack = 0.012f;   // of the frame (1.5 px at 128)
        private static readonly Dictionary<string, HairDef> raceFitted = new Dictionary<string, HairDef>();
        private static readonly Dictionary<string, bool> headsAlike = new Dictionary<string, bool>();

        private static HairDef RaceFitted(Pawn pawn, HairDef own)
        {
            if (own == null || own.texPath == null || pawn.def == ThingDefOf.Human || !alienRaceField.DeclaringType.IsInstanceOfType(pawn.def)
                || pawn.story.headType == null || !HumanBoxes())
            {
                return own;
            }
            string headPath = pawn.story.headType.graphicPath;
            string key = AddonPrefix + GenText.SanitizeFilename(pawn.def.defName) + "/" + GenText.SanitizeFilename(System.IO.Path.GetFileName(headPath)) + "/" + GenText.SanitizeFilename(own.defName);
            HairDef def;
            if (raceFitted.TryGetValue(key, out def))
            {
                return def ?? own;
            }
            def = null;
            bool alike;
            Color32[][] headPx = null;
            if (!headsAlike.TryGetValue(headPath, out alike))
            {
                headPx = HeadPixels(pawn);
                alike = headPx == null || HeadLikeHuman(headPx);
                headsAlike[headPath] = alike;
                if (headPx != null)
                {
                    int[] b = BoxOf(headPx[0]);
                    Log.Message(Tag + "the head " + headPath + " of " + pawn.def.defName + (b == null ? " is empty" : " spans columns " + b[0] + "-" + b[1] + ", rows " + b[2] + "-" + b[3]
                        + " (the human's " + humanBoxes[0][0] + "-" + humanBoxes[0][1] + ", " + humanBoxes[0][2] + "-" + humanBoxes[0][3] + ")")
                        + (alike ? ": hair is built as for a human's." : ": hair worn on it is fitted from it to the human head."));
                }
            }
            if (!alike)
            {
                headPx = headPx ?? HeadPixels(pawn);
                Sprites sprites = headPx != null ? Read(own.texPath) : null;
                if (sprites != null)
                {
                    Color32[][] fitted = new Color32[3][];
                    for (int v = 0; v < 3; v++)
                    {
                        fitted[v] = FitToHuman(sprites.px[v], headPx[v], humanBoxes[v]);
                    }
                    combined[key] = From(fitted[0], fitted[1], fitted[2]);
                    def = new HairDef { defName = "M3AT_" + key.Replace('/', '_'), label = own.label, texPath = key };
                }
            }
            if (raceFitted.Count > 2048)
            {
                raceFitted.Clear();
            }
            raceFitted[key] = def;
            return def ?? own;
        }

        // A hat's sprites for the wearer's head (HatBuilder.cs, WalkFigures.BuiltHatOf): as they are on a head like the
        // human one, else fitted from that head's box to the human one, as a race's hairstyle is (RaceFitted). headKey
        // names the head the result is for ("" for the human one), for the built hat's cache.
        internal static Sprites HatForHead(Sprites sp, Pawn pawn, out string headKey)
        {
            headKey = "";
            if (sp == null || pawn == null || pawn.def == ThingDefOf.Human || pawn.story == null || pawn.story.headType == null || !HumanBoxes())
            {
                return sp;
            }
            string headPath = pawn.story.headType.graphicPath;
            // A race that draws a blank head and its real head as an add-on (Miho): that add-on's head (2026-12-10: its
            // hats were built against the human head, unfitted, and came out holed and patchy).
            string addonPath = null;
            Color32[][] addonHead = BlankHead(pawn) ? HeadAddonOf(pawn, out addonPath) : null;
            if (addonHead == null)
            {
                addonPath = null;
            }
            string key = addonPath ?? headPath;
            bool alike;
            Color32[][] headPx = addonHead;
            if (!headsAlike.TryGetValue(key, out alike))
            {
                headPx = headPx ?? HeadPixels(pawn);
                alike = headPx == null || HeadLikeHuman(headPx);
                headsAlike[key] = alike;
            }
            if (alike)
            {
                return sp;
            }
            headPx = headPx ?? HeadPixels(pawn);
            if (headPx == null)
            {
                return sp;
            }
            headKey = key;
            Color32[][] fitted = FitHatToHuman(new[] { sp.px[0], sp.px[1], sp.px[2], sp.west ? sp.px[3] : null }, headPx, humanBoxes);
            return From(fitted[0], fitted[1], fitted[2], false, fitted[3]);
        }

        // Whether the pawn's head type's sprite is clear (Miho's HeadBlank): its head is drawn some other way.
        private static bool BlankHead(Pawn pawn)
        {
            Color32[][] px = HeadPixels(pawn);
            return px == null || BoxOf(px[0]) == null;
        }

        // The pawn's head add-on's views (the first of its race's head add-ons drawing for it with a head in it, as Make
        // takes for hair), and its texture path; null if none.
        private static Color32[][] HeadAddonOf(Pawn pawn, out string path)
        {
            path = null;
            if (addonFailed || !HarReady())
            {
                return null;
            }
            try
            {
                List<object> addons = RaceAddons(pawn.def);
                ThingComp comp = null;
                foreach (ThingComp c in pawn.AllComps)
                {
                    if (alienCompType.IsInstanceOfType(c))
                    {
                        comp = c;
                        break;
                    }
                }
                List<Graphic> graphics = new List<Graphic>();
                if (addons == null || comp == null || !CurrentGraphics(comp, graphics))
                {
                    return null;
                }
                foreach (Graphic g in graphics)
                {
                    if (g == null || g.path == null)
                    {
                        continue;
                    }
                    object addon = AddonOfPath(addons, g.path);
                    if (addon == null || !DrawsFor(addon, pawn) || !IsHeadAddon(addon))
                    {
                        continue;
                    }
                    Color32[][] px = HeadAddonPixels(pawn, g);
                    if (px != null)
                    {
                        path = g.path;
                        return px;
                    }
                }
            }
            catch (Exception)
            {
                return null;
            }
            return null;
        }

        // Whether a head's box is the human head's in every view, within RaceHeadSlack.
        private static bool HeadLikeHuman(Color32[][] headPx)
        {
            int slack = Mathf.CeilToInt(RaceHeadSlack * Size);
            for (int v = 0; v < 3; v++)
            {
                int[] b = BoxOf(headPx[v]);
                if (b == null)
                {
                    return true;   // nothing to fit by
                }
                for (int k = 0; k < 4; k++)
                {
                    if (Math.Abs(b[k] - humanBoxes[v][k]) > slack)
                    {
                        return false;
                    }
                }
            }
            return true;
        }

        // An add-on graphic's south, east and north views, or null if one doesn't read or it is too small to count as hair
        // (its front view under AddonLeast of headArea; 0 counts any).
        private static Color32[][] AddonViews(Graphic g, int headArea)
        {
            Texture2D south = g.MatSouth != null ? g.MatSouth.mainTexture as Texture2D : null;
            Texture2D east = g.MatEast != null ? g.MatEast.mainTexture as Texture2D : null;
            Texture2D north = g.MatNorth != null ? g.MatNorth.mainTexture as Texture2D : null;
            if (south == null || east == null || north == null)
            {
                return null;
            }
            bool small;
            Color32[] s = Pixels(south, false);
            if (s == null)
            {
                return null;
            }
            if (headArea > 0)
            {
                if (!smallAddon.TryGetValue(south, out small))
                {
                    int area = 0;
                    foreach (Color32 c in s)
                    {
                        area += c.a >= Solid ? 1 : 0;
                    }
                    small = area < AddonLeast * headArea;
                    smallAddon[south] = small;
                }
                if (small)
                {
                    return null;
                }
            }
            Color32[][] px = { s, Pixels(east, false), Pixels(north, false) };
            for (int v = 0; v < 3; v++)
            {
                if (px[v] == null)
                {
                    return null;
                }
            }
            return px;
        }

        // One view of an add-on laid over the layer, cut by the head (under) where it is drawn behind it. One behind the
        // head is left out of the front view altogether: there it shows below the chin and beside the neck, hanging
        // behind them, but the builder can't tell that from one picture and built a thick collar of hair round the front
        // of the neck. Its back and side views still give the hair at the back.
        private static void LayView(Color32[] layer, Color32[] px, Color32[] under, int v)
        {
            if (under != null && v == 0)
            {
                return;   // behind the head: not in the front view
            }
            if (under != null)
            {
                for (int i = 0; i < px.Length; i++)
                {
                    Color32 c = px[i];
                    c.a = (byte)(c.a * (255 - under[i].a) / 255);
                    px[i] = c;
                }
            }
            Over(layer, px);
        }

        // top over bottom, in place in bottom (straight alpha).
        private static void Over(Color32[] bottom, Color32[] top)
        {
            for (int i = 0; i < bottom.Length; i++)
            {
                Color32 t = top[i], b = bottom[i];
                if (t.a == 0)
                {
                    continue;
                }
                float ta = t.a / 255f, ba = b.a / 255f * (1f - ta), a = ta + ba;
                if (a <= 0f)
                {
                    continue;
                }
                bottom[i] = new Color32((byte)((t.r * ta + b.r * ba) / a), (byte)((t.g * ta + b.g * ba) / a), (byte)((t.b * ta + b.b * ba) / a), (byte)(a * 255f + 0.5f));
            }
        }

        // The human head's box in each view (south, east, north), from the first of HeadSprites that reads.
        private static bool HumanBoxes()
        {
            if (humanBoxes != null)
            {
                return humanBoxes.Length == 3;
            }
            humanBoxes = new int[0][];
            foreach (string path in HeadSprites)
            {
                Sprites head = Read(path);
                if (head == null)
                {
                    continue;
                }
                int[][] boxes = new int[3][];
                for (int v = 0; v < 3; v++)
                {
                    int[] b = BoxOf(head.px[v]);
                    if (b == null)
                    {
                        break;
                    }
                    boxes[v] = b;
                }
                if (boxes[2] != null)
                {
                    humanBoxes = boxes;
                    return true;
                }
            }
            return false;
        }

        internal static int[] BoxOf(Color32[] px)
        {
            bool[] m = new bool[Size * Size];
            for (int i = 0; i < m.Length; i++)
            {
                m[i] = px[i].a >= Solid;
            }
            int c0, c1, r0, r1;
            return Box(m, out c0, out c1, out r0, out r1) ? new[] { c0, c1, r0, r1 } : null;
        }

        // The layer moved and scaled (across and down apart) so the race's head box in it lands on the human one,
        // bilinear, straight alpha weighted by alpha so clear pixels don't darken the edges.
        internal static Color32[] FitToHuman(Color32[] layer, Color32[] head, int[] human)
        {
            return FitToHuman(layer, BoxOf(head), human);
        }

        // A hat's views fitted from a race's head to the human one, every view by the front view's rows (2026-12-10:
        // Miho's head from behind is drawn shorter, its chin hidden, rows 71-153 against 76-166 from the front, so fitted
        // view by view its hats' back view was stretched a fifth taller than the others, and the views disagreeing
        // carved holes in every Miho hat). A head is as tall from every side; only its width differs by view.
        internal static Color32[][] FitHatToHuman(Color32[][] views, Color32[][] head, int[][] human)
        {
            int[] front = BoxOf(head[0]);
            Color32[][] o = new Color32[views.Length][];
            for (int v = 0; v < views.Length; v++)
            {
                int hv = v == 3 ? 1 : v;   // a west view is laid out as the east one, as are the heads'
                int[] race = BoxOf(head[hv]);
                if (views[v] == null || race == null || front == null)
                {
                    o[v] = views[v] == null ? null : FitToHuman(views[v], race, human[hv]);
                    continue;
                }
                o[v] = FitToHuman(views[v], new[] { race[0], race[1], front[2], front[3] }, new[] { human[hv][0], human[hv][1], human[0][2], human[0][3] });
            }
            return o;
        }

        internal static Color32[] FitToHuman(Color32[] layer, int[] race, int[] human)
        {
            Color32[] o = new Color32[Size * Size];
            if (race == null)
            {
                return o;
            }
            float ax = (race[1] + 1 - race[0]) / (float)(human[1] + 1 - human[0]);
            float ay = (race[3] + 1 - race[2]) / (float)(human[3] + 1 - human[2]);
            for (int r = 0; r < Size; r++)
            {
                float y = race[2] + (r + 0.5f - human[2]) * ay - 0.5f;
                for (int c = 0; c < Size; c++)
                {
                    float x = race[0] + (c + 0.5f - human[0]) * ax - 0.5f;
                    o[r * Size + c] = Sample(layer, x, y);
                }
            }
            return o;
        }

        internal static Color32 Sample(Color32[] px, float x, float y)
        {
            int x0 = Mathf.FloorToInt(x), y0 = Mathf.FloorToInt(y);
            float fx = x - x0, fy = y - y0;
            float r = 0, g = 0, b = 0, a = 0;
            for (int j = 0; j < 2; j++)
            {
                for (int i = 0; i < 2; i++)
                {
                    int xx = x0 + i, yy = y0 + j;
                    if (xx < 0 || yy < 0 || xx >= Size || yy >= Size)
                    {
                        continue;
                    }
                    float w = (i == 0 ? 1 - fx : fx) * (j == 0 ? 1 - fy : fy);
                    Color32 c = px[yy * Size + xx];
                    float wa = w * c.a;
                    r += c.r * wa;
                    g += c.g * wa;
                    b += c.b * wa;
                    a += wa;
                }
            }
            return a <= 0f ? new Color32(0, 0, 0, 0) : new Color32((byte)(r / a), (byte)(g / a), (byte)(b / a), (byte)Mathf.Clamp(a, 0f, 255f));
        }
    }
}
