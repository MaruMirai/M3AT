using System;
using System.Collections.Generic;
using UnityEngine;
using Verse;
using IsoRim;

namespace M3AT
{
    // The chibi's outline is its silhouette alone: its solid faces (MarusSmooth, MarusSmoothTex) set stencil bit 64, the
    // one bit neither the game nor IsoRim uses, and its outline (MarusOutline) is drawn only where that bit is clear. With
    // every chibi drawn at the same queues, all the bodies went down before any outline, so a chibi's outline was also
    // left off wherever it crossed another chibi behind it. So each figure drawn in a frame gets its own run of Steps
    // queues from FirstQueue (Slot, set by NextFigure): its plain faces, its textured ones, its outline, and last a pass
    // (MarusStencilClear) that clears the bit again over all its meshes, so the next figure starts from a clear bit. The
    // materials are copied once per slot (Slotted). Past Slots figures in a frame the slots come round again, and two
    // figures in one slot are back to leaving each other's lines off where they cross.
    public sealed partial class SkinnedFigure
    {
        private const int FirstQueue = 2002;   // after IsoRim's solids (2000, 2001), well before its ground shadows (2420)
        private const int Steps = 4;           // queues per figure: plain, textured, outline, clear
        private const int Slots = 64;          // figures a frame before the slots come round again
        private const int PlainStep = 0, TexturedStep = 1, OutlineStep = 2, ClearStep = 3;
        private const string ClearDef = "MarusStencilClear";

        private static int slot, slotsUsed, slotFrame = -1;
        private static int figuresLast;   // how many figures the last frame drew: only those on screen, as IsoRim leaves the rest out (PoseEvery)
        private static readonly Dictionary<Material, Material[]> slotted = new Dictionary<Material, Material[]>();
        private static Material clear;
        private static bool clearTried;

        // Called before each figure is drawn (DrawDressed): the next slot of this frame.
        public static void NextFigure()
        {
            int frame = Time.frameCount;
            if (frame != slotFrame)
            {
                slotFrame = frame;
                figuresLast = slotsUsed;
                slotsUsed = 0;
                SetFacet();
            }
            slot = slotsUsed++ % Slots;
            clothesDrawn = 0;   // its garments' screen-space outline codes start again (NextClothesKind)
        }

        // Faceting (MarusSmooth.frag.glsl's _MarusFacet): how far the sun's shade goes from the smooth normal to each
        // triangle's own (0 smooth; 1 faceted, as IsoRim lights its buildings), and whether that is first snapped to IsoRim's
        // 26 directions (the figure's look before MarusSmooth; development only). On every MarusSmooth draw but the skin's
        // (_FacetKeep), as globals set once a frame. The facetedClothes option sets it; M3AT_FACET at launch, or the facets
        // autotest, overrides it.
        private static float facetOverride = ParseFacet(LaunchEnv.Get("M3AT_FACET"));
        public static float Facet
        {
            get
            {
                if (facetOverride >= 0f)
                {
                    return facetOverride;
                }
                return SettingsMod.Settings == null ? Settings.DefaultFacetedClothes : Mathf.Clamp01(SettingsMod.Settings.facetedClothes);
            }
            set { facetOverride = value; }
        }
        // The skin's faceting (the facetedSkin option, off by default): MarusSmooth's _MarusFacetSkin on the skin's materials
        // (_IsSkin), and packed into the face shaders' _MarusFaceSet (FaceLayers.SetFaceGlobals), which facet the head's own
        // shading round the face to match and fade the face's cel shade out by the same share. M3AT_FACET_SKIN at launch overrides it.
        private static float facetSkinOverride = ParseFacet(LaunchEnv.Get("M3AT_FACET_SKIN"));
        public static float FacetSkin
        {
            get
            {
                if (facetSkinOverride >= 0f)
                {
                    return facetSkinOverride;
                }
                return SettingsMod.Settings == null ? 0f : Mathf.Clamp01(SettingsMod.Settings.facetedSkin);
            }
            set { facetSkinOverride = value; }
        }
        // Hair's and beards' faceting (the facetedHair option, off by default): MarusSmooth's _MarusFacetHair on their
        // materials (_IsHair, MarkHair), in place of the clothes' Facet. M3AT_FACET_HAIR at launch overrides it.
        private static float facetHairOverride = ParseFacet(LaunchEnv.Get("M3AT_FACET_HAIR"));
        public static float FacetHair
        {
            get
            {
                if (facetHairOverride >= 0f)
                {
                    return facetHairOverride;
                }
                return SettingsMod.Settings == null ? 0f : Mathf.Clamp01(SettingsMod.Settings.facetedHair);
            }
            set { facetHairOverride = value; }
        }
        // Snapping a garment's triangle normal to IsoRim's 26 directions first, as IsoRim lights its own models: big even
        // planes with hard steps. Armour by its shading option (FlatPlanes); clothes never but by M3AT_FACET_SNAP=1 at
        // launch, or the autotest, which snap both (null: the option decides).
        public static bool? FacetSnapOverride = LaunchEnv.Get("M3AT_FACET_SNAP") == "1" ? true : (bool?)null;
        public static bool FacetSnapClothes
        {
            get { return FacetSnapOverride ?? false; }
        }
        public static bool FacetSnapArmour
        {
            get { return ArmourStyle == ArmourShading.LikeClothes ? FacetSnapClothes : FacetSnapOverride ?? ArmourStyle == ArmourShading.FlatPlanes; }
        }
        private static ArmourShading ArmourStyle
        {
            get { return SettingsMod.Settings == null ? ArmourShading.LikeClothes : SettingsMod.Settings.armourShading; }
        }
        // Armour's faceting (Faceted and FlatPlanes 1, LikeClothes the clothes' Facet, else 0) and auto smooth's angle
        // (AutoSmooth: ArmourCrease degrees; LikeClothes the clothes' Crease), unless Facet or Crease are given at launch
        // or by the autotest, which then hold for armour and clothes alike.
        public const float ArmourCrease = 30f;
        public static float FacetArmour
        {
            get { return facetOverride >= 0f || ArmourStyle == ArmourShading.LikeClothes ? Facet : ArmourStyle == ArmourShading.Faceted || ArmourStyle == ArmourShading.FlatPlanes ? 1f : 0f; }
        }
        public static float CreaseArmour
        {
            get { return Crease > 0f ? Crease : ArmourStyle == ArmourShading.AutoSmooth ? ArmourCrease : 0f; }
        }
        // The sun's shade facing away from it (IsoRim's 0.5; lower is deeper shade and more volume): clothes and hair by
        // the shadeClothes option (skin and face: ShadeLowSkin), armour (IsArmour) by shadeArmour. M3AT_SHADE_LOW at launch, or the
        // autotest, sets both (-1: the options decide). And a trial, launch setting only: a light rim round the figure's
        // edges, mostly on dark colours (barely showed at 0.6, 2026-12-08).
        public static float ShadeLow = ParseFacet(LaunchEnv.Get("M3AT_SHADE_LOW")) is float low && low > 0f ? low : -1f;
        public static float ShadeLowClothes
        {
            get { return ShadeLow > 0f ? ShadeLow : SettingsMod.Settings == null ? Settings.DefaultShadeClothes : Mathf.Clamp(SettingsMod.Settings.shadeClothes, 0.3f, 0.5f); }
        }
        // The skin's and the face's (the body's own material, SkinMaterial, and the face shaders): IsoRim's 0.5, not the
        // clothes' option. Deeper, the ears and neck in shade went far darker than the face's anime shadow beside them, and
        // the join showed where the face patch ends (Maru chose 0.5 with the face's shadow halfway to it, Dec 9 2026,
        // previews/hairshadow_2026-12-09/skintone_*.png). M3AT_SKIN_SHADE_LOW at launch sets it for a test.
        public const float SkinShadeLow = 0.5f;
        public static float ShadeLowSkinGiven = ParseFacet(LaunchEnv.Get("M3AT_SKIN_SHADE_LOW"));
        public static float ShadeLowSkin
        {
            get { return ShadeLowSkinGiven > 0f ? ShadeLowSkinGiven : SkinShadeLow; }
        }
        public static float ShadeLowArmour
        {
            get { return ShadeLow > 0f || ArmourStyle == ArmourShading.LikeClothes ? ShadeLowClothes : SettingsMod.Settings == null ? Settings.DefaultShadeArmour : Mathf.Clamp(SettingsMod.Settings.shadeArmour, 0.2f, 0.5f); }
        }
        // Auto smooth on clothes (development only; armour's is its option, CreaseArmour): faces meeting at more than this
        // many degrees keep a hard edge, the rest smoothed (Blender's auto smooth, IsoRim's smooth crease); 0 off. M3AT_CREASE
        // at launch, or the autotest, which sets armour's too.
        public static float Crease = float.TryParse(LaunchEnv.Get("M3AT_CREASE") ?? "", System.Globalization.NumberStyles.Float,
            System.Globalization.CultureInfo.InvariantCulture, out float crease) ? Mathf.Clamp(crease, 0f, 180f) : 0f;
        private static readonly int creaseId = Shader.PropertyToID("_MarusCrease");
        private static readonly int creaseArmourId = Shader.PropertyToID("_MarusCreaseArmour");
        private static readonly int facetArmourId = Shader.PropertyToID("_MarusFacetOnArmour");
        public static float RimLight = Mathf.Max(0f, ParseFacet(LaunchEnv.Get("M3AT_RIM")));
        private static readonly int facetId = Shader.PropertyToID("_MarusFacet");
        private static readonly int facetSkinId = Shader.PropertyToID("_MarusFacetSkin");
        private static readonly int facetHairId = Shader.PropertyToID("_MarusFacetHair");
        private static readonly int facetSnapId = Shader.PropertyToID("_MarusFacetSnap");
        private static readonly int facetSnapArmourId = Shader.PropertyToID("_MarusFacetSnapArmour");
        private static readonly int shadeLowId = Shader.PropertyToID("_MarusShadeLow");
        private static readonly int shadeLowArmourId = Shader.PropertyToID("_MarusShadeLowArmour");
        private static readonly int shadeLowSkinId = Shader.PropertyToID("_MarusShadeLowSkin");
        private static readonly int rimId = Shader.PropertyToID("_MarusRim");

        private static float ParseFacet(string v)
        {
            float f;
            return v != null && float.TryParse(v, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out f)
                ? Mathf.Clamp01(f) : -1f;   // -1: none given, the option decides
        }

        public static void SetFacet()
        {
            Shader.SetGlobalFloat(facetId, Facet);
            Shader.SetGlobalFloat(facetSkinId, FacetSkin);
            Shader.SetGlobalFloat(facetHairId, FacetHair);
            Shader.SetGlobalFloat(facetSnapId, FacetSnapClothes ? 1f : 0f);
            Shader.SetGlobalFloat(facetSnapArmourId, FacetSnapArmour ? 1f : 0f);
            Shader.SetGlobalFloat(shadeLowId, ShadeLowClothes);
            Shader.SetGlobalFloat(shadeLowArmourId, ShadeLowArmour);
            Shader.SetGlobalFloat(shadeLowSkinId, ShadeLowSkin);
            Shader.SetGlobalFloat(rimId, RimLight);
            Shader.SetGlobalFloat(creaseId, Crease);
            Shader.SetGlobalFloat(creaseArmourId, CreaseArmour);
            Shader.SetGlobalFloat(facetArmourId, FacetArmour);
        }

        // Whether a garment is armour, for the armourShading and shadeArmour options: worn for apparel the game files under body armour or armour
        // headgear (ApparelArmor, ArmorHeadgear and their sub-categories), or armour that hides the clothes under it.
        private static readonly Dictionary<string, bool> armourDefs = new Dictionary<string, bool>();
        private static bool IsArmour(Piece g)
        {
            if (g.hidesClothes)
            {
                return true;
            }
            if (g.defs == null)
            {
                return false;
            }
            ThingCategoryDef body = DefDatabase<ThingCategoryDef>.GetNamedSilentFail("ApparelArmor");
            ThingCategoryDef head = DefDatabase<ThingCategoryDef>.GetNamedSilentFail("ArmorHeadgear");
            foreach (string name in g.defs)
            {
                bool armour;
                if (!armourDefs.TryGetValue(name, out armour))
                {
                    ThingDef def = DefDatabase<ThingDef>.GetNamedSilentFail(name);
                    armour = def != null && ((body != null && def.IsWithinCategory(body)) || (head != null && def.IsWithinCategory(head)));
                    armourDefs[name] = armour;
                }
                if (armour)
                {
                    return true;
                }
            }
            return false;
        }

        // The plain solid material, or the skin's copy of it (SkinMaterial): drawn, slotted and lit alike.
        private static bool IsSolid(Material m)
        {
            return m != null && (m == smooth || m == skinSolid);
        }

        // This slot's copy of one of the chibi's own materials, at its step's queue; anything else as it is.
        private static Material Slotted(Material m)
        {
            if (m == null)
            {
                return null;
            }
            int step;
            if (IsSolid(m))
            {
                step = PlainStep;
            }
            else if (hairShader != null && m.shader == hairShader)
            {
                step = TexturedStep;
            }
            else if (m == outline || m == lines)
            {
                step = OutlineStep;
            }
            else if (m == clear)
            {
                step = ClearStep;
            }
            else if (m == stencilSet)
            {
                step = PlainStep;
            }
            else
            {
                return m;
            }
            Material[] copies;
            if (!slotted.TryGetValue(m, out copies))
            {
                copies = new Material[Slots];
                slotted[m] = copies;
            }
            Material c = copies[slot];
            if (c == null)
            {
                c = new Material(m);
                c.name = m.name + "_" + slot;
                c.renderQueue = FirstQueue + slot * Steps + step;
                if (IsSolid(m))
                {
                    // Its own light pass: IsoRim keeps one per material. Ours, as it is skinned on the graphics card.
                    Api.ConfigureFigureMaterial(c, FigureMaterialKind.Solid, SkinMarkShader());
                }
                else if (m != clear && m != stencilSet)
                {
                    Registered(c, m);
                }
                copies[slot] = c;
            }
            return c;
        }

        // A copy of one of our materials set up by Api.ConfigureFigureMaterial as unlit (so IsoRim knows it, for the peek fade on
        // stacked floors) and then given the figure shader contract's settings of the material it copies, which that resets.
        private static void Registered(Material copy, Material from)
        {
            Api.ConfigureFigureMaterial(copy, FigureMaterialKind.Unlit);
            copy.SetFloat("_LightMode", from.GetFloat("_LightMode"));
            copy.SetFloat("_GlowMode", from.GetFloat("_GlowMode"));
            copy.SetFloat("_OutlinePush", from.GetFloat("_OutlinePush"));
            copy.SetFloat("_MarkPass", from.GetFloat("_MarkPass"));
            copy.SetFloat("_Lining", from.GetFloat("_Lining"));
        }

        // The pass that clears bit 64 again: no colour, no depth, over the whole of each mesh. Null without its def (the
        // outline then misses where chibis cross, as before).
        private static Material ClearMaterial()
        {
            if (!clearTried)
            {
                clearTried = true;
                ShaderDef def = DefDatabase<ShaderDef>.GetNamedSilentFail(ClearDef);
                if (def == null || def.Shader == null)
                {
                    Log.Warning(Tag + "the " + ClearDef + " shader is missing, so a chibi's outline is left off where it crosses another.");
                }
                else
                {
                    clear = new Material(def.Shader);
                    clear.name = "Marus_Stencil_Clear";
                }
            }
            return clear;
        }

        // IsoRim's ambient occlusion darkens the whole picture at its queues 2450 and 2451, by normals it finds from the depth
        // image, so on this low-poly figure it picks out each flat triangle, and the face layers (2950 on) go over skin it has
        // darkened without being darkened themselves, so the eyelid cover shows as a mask. Its screen-space shadows (2452 and
        // 2453) do the same. So the figure takes neither: each solid mesh is drawn again just after, at the depth it already
        // has, without the stencil bit (OutlineOrder's clear has been and gone). The figure's depth is still in the image, so it
        // still darkens the walls beside it and casts its shadow.
        private const string AfterDef = "MarusSmoothAfterAO", AfterTexDef = "MarusSmoothTexAfterAO";
        // The same blended over the occlusion at 1 - ClothesOcclusionStrength, for clothes and hair with ClothesOcclusion
        // on: they keep that share of the darkening (a full share leaves the redraw out, SkinnedFigure.DrawMeshes).
        private const string SoftDef = "MarusSmoothSoftAfterAO", SoftTexDef = "MarusSmoothTexSoftAfterAO";
        private static Shader afterShader, afterTexShader, softShader, softTexShader;
        private static bool afterTried;
        private static readonly Dictionary<Material, Material> afters = new Dictionary<Material, Material>();
        private static readonly Dictionary<Material, Material> softAfters = new Dictionary<Material, Material>();
        private static float softShare = -1f;   // the _RedrawShare last set on the soft copies

        // The solid material's copy for after the occlusion (soft: the blended one); null without the defs.
        private static Material AfterOcclusion(Material solid, bool soft)
        {
            if (solid == null)
            {
                return null;
            }
            if (soft)
            {
                float share = 1f - ClothesOcclusionStrength;
                if (share != softShare)
                {
                    softShare = share;
                    foreach (Material s in softAfters.Values)
                    {
                        if (s != null)
                        {
                            s.SetFloat("_RedrawShare", share);
                        }
                    }
                }
            }
            Dictionary<Material, Material> cache = soft ? softAfters : afters;
            Material m;
            if (cache.TryGetValue(solid, out m))
            {
                return m;
            }
            if (!afterTried)
            {
                afterTried = true;
                afterShader = DefDatabase<ShaderDef>.GetNamedSilentFail(AfterDef)?.Shader;
                afterTexShader = DefDatabase<ShaderDef>.GetNamedSilentFail(AfterTexDef)?.Shader;
                softShader = DefDatabase<ShaderDef>.GetNamedSilentFail(SoftDef)?.Shader;
                softTexShader = DefDatabase<ShaderDef>.GetNamedSilentFail(SoftTexDef)?.Shader;
                if (afterShader == null || afterTexShader == null)
                {
                    Log.Warning(Tag + "the " + AfterDef + " shaders are missing, so IsoRim's ambient occlusion shows on the chibi.");
                }
                else if (softShader == null || softTexShader == null)
                {
                    Log.Warning(Tag + "the " + SoftDef + " shaders are missing, so clothes take IsoRim's ambient occlusion at full strength.");
                }
            }
            bool textured = hairShader != null && solid.shader == hairShader;
            Shader shader = soft ? (textured ? softTexShader : IsSolid(solid) ? softShader : null)
                : textured ? afterTexShader : IsSolid(solid) ? afterShader : null;
            if (shader != null)
            {
                m = new Material(shader);
                m.name = solid.name + (soft ? "_SoftAfterAO" : "_AfterAO");
                if (textured)
                {
                    m.mainTexture = solid.mainTexture;
                }
                m.SetFloat("_ShadeBands", ShadeBands);
                Api.ConfigureFigureMaterial(m, FigureMaterialKind.Unlit);
                m.SetFloat("_LightMode", LightModelCurve);
                m.SetFloat("_GlowMode", solid.GetFloat("_GlowMode"));
                m.SetFloat("_Lining", solid.GetFloat("_Lining"));   // an ear's pale inside (EarLining.cs)
                m.SetFloat("_FacetKeep", solid.GetFloat("_FacetKeep"));   // the body's redraw as smooth as the body
                m.SetFloat("_FacetArmour", solid.GetFloat("_FacetArmour"));
                m.SetFloat("_IsSkin", solid.GetFloat("_IsSkin"));   // the skin's own shade (SkinMaterial)
                m.SetFloat("_TintMask", solid.GetFloat("_TintMask"));
                if (soft)
                {
                    m.SetFloat("_RedrawShare", 1f - ClothesOcclusionStrength);
                }
            }
            cache[solid] = m;
            return m;
        }

        // Whether IsoRim is drawing its occlusion or screen-space shadows this frame: if not, nothing needs drawing again.
        private static bool OcclusionShows
        {
            get { return Api.ScreenShadingOn; }
        }

        // Sets this figure's slot's materials on a piece's parts, adding its two clearing parts (over the solid mesh and
        // over the outline's, which is a little bigger, so no edge pixel of the solid is missed) the first time. They are not
        // outline parts, which are left out with the outlines off: the solids set the bit either way, and it mustn't be left
        // set, for the game's own stencil tests to find.
        private static void SetSlot(PieceMeshes m, Material solid, Material line)
        {
            m.parts[0].material = Slotted(solid);
            m.parts[0].lit = IsSolid(solid);   // IsoRim's light pass of it (a textured one's is a part of its own)
            m.parts[1].material = Slotted(line);
            // Clothes and hair with ClothesOcclusion on take the blended redraw (with the strength full, none: DrawMeshes).
            Material after = AfterOcclusion(solid, ClothesOcclusion && !m.isSkin);
            if (after != null)
            {
                if (m.afterAt < 0)
                {
                    m.afterAt = m.parts.Count;
                    m.parts.Add(new MeshPart { mesh = m.solid, material = after, outline = false });
                }
            }
            if (m.afterAt >= 0)
            {
                m.parts[m.afterAt].material = after;   // null (a soft shader missing): left out by DrawMeshes
            }
            Material c = Slotted(ClearMaterial());
            if (c == null)
            {
                return;
            }
            if (m.clearAt < 0)
            {
                m.clearAt = m.parts.Count;
                m.parts.Add(new MeshPart { mesh = m.solid, material = c, outline = false });
                m.parts.Add(new MeshPart { mesh = m.outline, material = c, outline = false });
            }
            m.parts[m.clearAt].material = c;
            m.parts[m.clearAt + 1].material = c;
        }

        // IsoRim's models carried on the figure (its held and holstered weapons) share the chibi's one outline. Drawn as IsoRim
        // draws them, their outline is IsoRim's moving one: a shell pushed Api.OutlinePush (0.2 cells) away from the camera,
        // so wherever the body was less than that behind a weapon (a pistol held low before the thigh), the body hid its line.
        // So the model's solid faces are drawn by IsoRim's own materials, but each also sets stencil bit 64 in this figure's
        // slot (MarusStencilSet), its shell is drawn with the chibi's outline (OutlinePush, only where the bit is clear) and its
        // light pass, and the slot's clear goes over both: the figure and what it carries come out as one silhouette.
        private const string StencilSetDef = "MarusStencilSet";
        private static Material stencilSet;
        private static bool stencilSetTried;

        // A model's parts with those added, and where the ones whose material goes by the slot are.
        private sealed class Joined
        {
            public List<MeshPart> parts = new List<MeshPart>();
            public List<int> lineAt = new List<int>(), markAt = new List<int>(), setAt = new List<int>(), clearAt = new List<int>();
        }

        // By IsoRim's ready meshes of the model (Api.ModelParts, cached by IsoRim per model and colour), keyed by the first:
        // meshes IsoRim has thrown away are never handed out again, so their entry only waits for the next clear-out.
        private static readonly Dictionary<Mesh, Joined> joined = new Dictionary<Mesh, Joined>();
        private static readonly List<FigureMeshPart> theirs = new List<FigureMeshPart>();
        private const int JoinedMost = 500;

        // Draws model m (tint and swatch as Api.DrawModel takes them) placed by trueSpace (true space, cells) as part of the
        // figure being drawn (NextFigure's slot). False, drawing nothing, where that can't be done (the outlines off or over
        // the body too, a shader missing): the caller then draws it as IsoRim does.
        public static bool DrawJoined(ModelHandle m, Color tint, string swatch, Matrix4x4 trueSpace)
        {
            if (m != null && ScreenOutlinesNow)
            {
                Api.ModelParts(m, tint, swatch, theirs);
                DrawJoinedScreen(theirs, trueSpace);
                return true;
            }
            if (m == null || !Outlines || !Silhouette || OutlineMaterial() != outline || outline == null || outlineMark == null
                || ClearMaterial() == null || StencilSetMaterial() == null)
            {
                return false;
            }
            Api.ModelParts(m, tint, swatch, theirs);
            if (theirs.Count == 0 || theirs[0].Mesh == null)
            {
                return true;
            }
            Joined j;
            if (!joined.TryGetValue(theirs[0].Mesh, out j) || j.parts.Count == 0)
            {
                if (joined.Count >= JoinedMost)
                {
                    joined.Clear();
                }
                j = JoinedOf(theirs);
                joined[theirs[0].Mesh] = j;
            }
            Material line = Slotted(outline), set = Slotted(stencilSet), c = Slotted(clear);
            for (int i = 0; i < j.lineAt.Count; i++)
            {
                j.parts[j.lineAt[i]].material = line;
            }
            for (int i = 0; i < j.markAt.Count; i++)
            {
                j.parts[j.markAt[i]].material = outlineMark;
            }
            for (int i = 0; i < j.setAt.Count; i++)
            {
                j.parts[j.setAt[i]].material = set;
            }
            for (int i = 0; i < j.clearAt.Count; i++)
            {
                j.parts[j.clearAt[i]].material = c;
            }
            for (int i = 0; i < j.parts.Count; i++)
            {
                MeshPart part = j.parts[i];
                if (part.material == null)
                {
                    continue;
                }
                // Culled by each mesh's own box, which for IsoRim's models is right; weapons don't flash.
                FigureMeshFlags flags = (part.outline ? FigureMeshFlags.Outline : FigureMeshFlags.None) | (part.lit ? FigureMeshFlags.LightPass : FigureMeshFlags.None);
                Api.SubmitFigureMesh(part.mesh, part.material, trueSpace, null, flags);
            }
            return true;
        }

        private static Joined JoinedOf(List<FigureMeshPart> parts)
        {
            Joined j = new Joined();
            List<Mesh> cleared = new List<Mesh>();
            for (int i = 0; i < parts.Count; i++)
            {
                FigureMeshPart p = parts[i];
                if (p.Mesh == null)
                {
                    continue;
                }
                if (p.Outline)
                {
                    j.lineAt.Add(j.parts.Count);
                    j.parts.Add(new MeshPart { mesh = p.Mesh, outline = true });
                    j.markAt.Add(j.parts.Count);
                    j.parts.Add(new MeshPart { mesh = p.Mesh, outline = true });
                }
                else
                {
                    // IsoRim's own solid, textured or glowing faces, as they are, with IsoRim's light pass (a beam part's
                    // material has none, so none is drawn). Every solid part sets the bit, a beam part too, as the Api
                    // doesn't tell them apart: its glow then has no line where it crosses the figure.
                    j.parts.Add(new MeshPart { mesh = p.Mesh, material = p.Material, outline = false, lit = true });
                    j.setAt.Add(j.parts.Count);
                    j.parts.Add(new MeshPart { mesh = p.Mesh, outline = false });
                }
                if (!cleared.Contains(p.Mesh))
                {
                    cleared.Add(p.Mesh);
                }
            }
            // Not outline parts, so they are drawn with the outlines off too (as SetSlot's): the bit mustn't be left set.
            for (int i = 0; i < cleared.Count; i++)
            {
                j.clearAt.Add(j.parts.Count);
                j.parts.Add(new MeshPart { mesh = cleared[i], outline = false });
            }
            return j;
        }

        private static Material StencilSetMaterial()
        {
            if (!stencilSetTried)
            {
                stencilSetTried = true;
                ShaderDef def = DefDatabase<ShaderDef>.GetNamedSilentFail(StencilSetDef);
                if (def == null || def.Shader == null)
                {
                    Log.Warning(Tag + "the " + StencilSetDef + " shader is missing, so held weapons keep IsoRim's outline.");
                }
                else
                {
                    stencilSet = new Material(def.Shader);
                    stencilSet.name = "Marus_Stencil_Set";
                }
            }
            return stencilSet;
        }
    }
}
