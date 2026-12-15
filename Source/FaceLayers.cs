using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using HarmonyLib;
using IsoRim;
using RimWorld;
using UnityEngine;
using Verse;

namespace M3AT
{
    // Facial Animation's face on the chibi's head, as IsoRim puts it on its own heads (IsoRim's FaceDecal). Each of the
    // pawn's face layers (eyes, lids, brows, mouth, blush...) is drawn on the face patch the exporter writes with every
    // frame (face_*.obj: the front of the head as posed in that frame, its texture coordinates projected from the front in
    // the head bone's frame, so the face turns and bobs with the head). Facial Animation is read by reflection only. The
    // game does not run a pawn's render tree while the model stands in for it, so the face's animation is stepped here,
    // once a tick. Without Facial Animation the head stays bare.
    //
    // As in the IsoRim Nals Experimentals Patch, each layer is drawn with this mod's shader (MarusFaceLayer), which keeps
    // the colour maths of the game shader the layer was made for but lights it by IsoRim's sun as the head under it is
    // lit. Facial Animation's own materials are unlit, so a skin-coloured layer (the eyelid cover) would stand out brighter
    // than the head. The head's sprite outline (the head's Basic layer, and the skin layer when it is the whole sprite
    // skin) is left out, since it would wrap round the sides of the 3D head; the head's mood covers and highlights
    // (Experimentals' blush, hot and cold faces) and skin marks (freckles, moles) are kept.
    [StaticConstructorOnStartup]
    public static partial class FaceLayers
    {
        private const string Tag = "[M3AT] ";
        private const float MouthZoom = 1f;   // how much the mouth is enlarged round itself (IsoRim's default is 1.6; the chibi face is already large)
        internal static readonly Vector2 MouthCentre = new Vector2(0.5f, 1f - 319.5f / 512f);   // where it is in Facial Animation's textures (u, v from the bottom)
        internal const float MouthRaise = 0.012f;   // how far up the face the mouth is moved, in texture widths (it sits low on the chibi's short chin)
        // With the Nose_Pig key the snout's flat end covers the face from the nose tip nearly to the chin (texture rows 302 to
        // 332 at 512), so the mouth goes down onto its lower half, below the nostrils (anim_scripts/generation/pigSnout/make_nostrils.py).
        private const float MouthRaisePig = -0.0117f;

        // One frame's face patch: the face and its copy with the mouth enlarged, and the head's middle, which each layer
        // is grown out from (cells, the model's own space).
        public class Patch
        {
            public Mesh face;
            public Mesh mouth;
            public Mesh mouthLow;   // the mouth's copy moved down for the pig snout (MouthRaisePig)
            public bool lowUsed;    // mouthLow has been drawn, so a moving patch keeps its vertices posed (SkinnedFigure)
            public Vector3 centre;
            // The shading's edge (EdgeOf) for a head with hair (the patch less the scalp, which DrawBody cuts away) and
            // a bald one (the whole patch), the meshes' texture places they ride with, and which the meshes hold (SetEdge).
            public float[] edgeHair, edgeBald;
            public List<Vector2> faceUv, mouthUv, mouthLowUv;
            public bool edgeIsHair;
            public bool smooth;   // carries normals (SkinnedFigure): shaded smoothly as the body is (MarusFace.frag.glsl _Smooth)
            // Posed on the graphics card (SkinnedFigure.FaceOnGpu): the pawn's bones (three rows each, null when posed on the
            // CPU), counted up whenever they change, and its own blocks carrying them (BlockFor), each with the count it last
            // took them at, as the bones differ from pawn to pawn.
            public Vector4[] bones;
            public int bonesAt;
            public object gpuShape;   // the shape whose rest pose the meshes hold (SkinnedFigure.Shape)
            public MaterialPropertyBlock[] blocks;
            public int[] blocksAt;
        }

        private static readonly int bonesId = Shader.PropertyToID("_MarusBones");

        // The pawn's bones into a block made for one draw (the flat beard, ridges, eye wounds), if the patch is posed on the
        // graphics card.
        private static void AddBones(MaterialPropertyBlock block, Patch patch)
        {
            if (patch != null && patch.bones != null)
            {
                block.SetVectorArray(bonesId, patch.bones);
            }
        }

        private static bool tried, available;
        private static Type partType, masterType;
        private static FieldInfo controllerField, layerTypeField, overrideRotField;
        private static MethodInfo updateMethod;
        private static FieldInfo rotDrawModeField, settingsField, switchEyesField;
        private static MethodInfo rightEyeMethod, leftEyeMethod;
        private static Shader layerShader, glowShader;
        private const int LayerQueue = 2950;   // before IsoRim's light pass (3099)

        // Facial Animation's master node decides once, as it is made, whether the pawn's face animates: it keeps the pawn's
        // controller only if the controller says it can (CheckUpdateableInitial), and that says no until the controller has
        // met its pawn, which it does only on its first tick (InitializeIfNeed). A render tree made before the pawn has
        // ticked (drawn paused: a game just loaded, a pawn just spawned; this mod's own EnsureInitialized in FaceOf) has a
        // master with no controller, and that face never moves again, blinking, talking, crying, blushing, until the tree is
        // made again. So where the master has none: the controller is met to its pawn and asked again, by Facial Animation's
        // own code (its settings for which pawns animate decide), and given back to the master if it can animate. Looked at
        // again every ControllerRetry ticks while it can't, so a pawn Facial Animation leaves still costs nothing.
        private const int ControllerRetry = 250;
        private static Type controllerCompType;
        private static FieldInfo masterControllerField;
        private static MethodInfo controllerInit, controllerCheck;
        private static bool controllerTried;

        private static void KeepController(Face f, int tick)
        {
            if (!controllerTried)
            {
                controllerTried = true;
                controllerCompType = GenTypes.GetTypeInAnyAssembly("FacialAnimation.FacialAnimationControllerComp");
                masterControllerField = masterType != null ? AccessTools.Field(masterType, "controller") : null;
                controllerInit = controllerCompType != null ? AccessTools.Method(controllerCompType, "InitializeIfNeed") : null;
                controllerCheck = controllerCompType != null ? AccessTools.Method(controllerCompType, "CheckUpdateableInitial") : null;
                if (masterControllerField == null || controllerInit == null || controllerCheck == null)
                {
                    Log.Warning(Tag + "can't reach Facial Animation's controller (its code has changed?): a face drawn before its pawn first ticks stays still.");
                }
            }
            if (masterControllerField == null || controllerInit == null || controllerCheck == null || masterControllerField.GetValue(f.master) != null
                || tick - f.controllerTried < ControllerRetry)
            {
                return;
            }
            f.controllerTried = tick;
            ThingComp comp = ((ThingWithComps)f.pawn).AllComps.Find(c => controllerCompType.IsInstanceOfType(c));
            if (comp == null)
            {
                return;
            }
            controllerInit.Invoke(comp, null);
            if ((bool)controllerCheck.Invoke(comp, null))
            {
                masterControllerField.SetValue(f.master, comp);
            }
        }

        private class Face
        {
            public Pawn pawn;
            public PawnRenderNode root;
            public PawnRenderNode master;
            public readonly List<PawnRenderNode> parts = new List<PawnRenderNode>();
            public readonly List<string> kinds = new List<string>();   // the controller's type name
            public readonly List<string> layers = new List<string>();  // its layer (NLFacialAnimationLayerType: Cover, Bottom, ...)
            public int tick = -1;
            public int controllerTried = -ControllerRetry;   // the tick the master's controller was last looked to (KeepController)
            public int missing;   // the halves of the face whose eye is missing (CutLeft, CutRight), looked at once a tick
            public int missingTick = -1;
            public Color white = Color.white;   // the eye whites' tint this tick (WhiteTintOf)
            public int whiteTick = -1;
        }

        // Halves of Facial Animation's face texture (MarusFace.frag.glsl _EyeCut). Its eyeball mask colours the right
        // half with the "right eye" part's colour, so that is the half a missing right eye leaves, unless its setting
        // swaps the eyes.
        private const int CutLeft = 1, CutRight = 2, CutBoth = 3;

        private static readonly Dictionary<int, Face> faces = new Dictionary<int, Face>();
        private static readonly object south = Rot4.South;   // boxed once (overrideHeadRot is set every frame)

        // Faces of pawns no longer on a map (gone, dead) are let go now and then; one drawn again is read anew.
        private const int PruneEvery = 2500;   // ticks
        private static int prunedAt = -PruneEvery;
        private static readonly List<int> gone = new List<int>();

        public static bool Available
        {
            get
            {
                if (!tried)
                {
                    tried = true;
                    Init();
                }
                return available;
            }
        }

        private static void Init()
        {
            try
            {
                if (!ModsConfig.IsActive("Nals.FacialAnimation"))
                {
                    return;
                }
                partType = GenTypes.GetTypeInAnyAssembly("FacialAnimation.NLFacialAnimationPartNode");
                masterType = GenTypes.GetTypeInAnyAssembly("FacialAnimation.NLFacialAnimationMasterNode");
                if (partType == null || masterType == null)
                {
                    Log.Warning(Tag + "Facial Animation's render nodes were not found; the chibi's head stays bare.");
                    return;
                }
                controllerField = partType.GetField("controller");
                layerTypeField = partType.GetField("layerType");
                overrideRotField = partType.GetField("overrideHeadRot");
                updateMethod = masterType.GetMethod("UpdateAnimation", Type.EmptyTypes);
                // For missing eyes (MissingEyes); without them both eyes are always drawn.
                rotDrawModeField = partType.GetField("rotDrawMode");
                FindEyes();
                layerShader = DefDatabase<ShaderDef>.GetNamedSilentFail("MarusFaceLayer")?.Shader;
                glowShader = DefDatabase<ShaderDef>.GetNamedSilentFail("MarusFaceGlow")?.Shader;
                stackShader = DefDatabase<ShaderDef>.GetNamedSilentFail("MarusFaceStack")?.Shader;   // without it, a draw per layer
                available = controllerField != null && layerTypeField != null && overrideRotField != null && layerShader != null && glowShader != null;
                Log.Message(Tag + "Facial Animation's face on the chibi: " + (available ? "ready" : "not found"));
            }
            catch (Exception e)
            {
                Log.Warning(Tag + "Facial Animation's face on the chibi is unavailable: " + e.Message);
                available = false;
            }
        }

        // Facial Animation's eye labels and its eye swap setting (EyeLabels, MissingEyes).
        private static void FindEyes()
        {
            Type helper = GenTypes.GetTypeInAnyAssembly("FacialAnimation.GraphicHelper");
            rightEyeMethod = helper?.GetMethod("GetRightEyeLabel", new[] { typeof(string) });
            leftEyeMethod = helper?.GetMethod("GetLeftEyeLabel", new[] { typeof(string) });
            settingsField = GenTypes.GetTypeInAnyAssembly("FacialAnimation.FacialAnimationMod")?.GetField("Settings", BindingFlags.Public | BindingFlags.Static);
            switchEyesField = settingsField?.FieldType.GetField("SwitchLeftAndRightEyes");
        }

        // ---- Hurt eyes. Facial Animation colours each eye by its part's health (a blind eye's iris white, its shine
        // gone) only when it loads the face's textures: when the save loads or the face is changed, not when the pawn is
        // hurt or healed. So whenever a pawn's health changes (HediffSet.DirtyCache) and an eye's health is not what it
        // was, its eyeball controller is told to load them again. This mends the game's own sprite face too.

        private static Type eyeballType;
        private static FieldInfo controllerPawnField;
        private static MethodInfo setDirtyMethod, reloadMethod;
        private static readonly Dictionary<int, Vector2> eyeHealth = new Dictionary<int, Vector2>();   // by thingIDNumber: right, left (0 .. 1)

        public static void PatchEyes(Harmony harmony)
        {
            try
            {
                if (!ModsConfig.IsActive("Nals.FacialAnimation"))
                {
                    return;
                }
                eyeballType = GenTypes.GetTypeInAnyAssembly("FacialAnimation.EyeballControllerComp");
                Type controller = GenTypes.GetTypeInAnyAssembly("FacialAnimation.IFacialAnimationController");
                setDirtyMethod = controller?.GetMethod("SetDirty", Type.EmptyTypes);
                reloadMethod = controller?.GetMethod("ReloadIfNeed", Type.EmptyTypes);
                for (Type t = eyeballType; t != null && controllerPawnField == null; t = t.BaseType)
                {
                    controllerPawnField = t.GetField("pawn", BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.DeclaredOnly);
                }
                FindEyes();
                MethodInfo dirty = AccessTools.Method(typeof(HediffSet), nameof(HediffSet.DirtyCache));
                if (eyeballType == null || setDirtyMethod == null || reloadMethod == null || controllerPawnField == null || rightEyeMethod == null || dirty == null)
                {
                    Log.Warning(Tag + "Facial Animation's eyes were not found; hurt eyes show as they were when the game loaded.");
                    return;
                }
                harmony.Patch(dirty, postfix: new HarmonyMethod(typeof(FaceLayers), nameof(HealthPostfix)));
                MethodInfo genes = AccessTools.Method(typeof(Pawn_GeneTracker), "Notify_GenesChanged");
                if (genes != null)
                {
                    harmony.Patch(genes, postfix: new HarmonyMethod(typeof(FaceLayers), nameof(GenesPostfix)));
                }
            }
            catch (Exception e)
            {
                Log.Warning(Tag + "hurt eyes are not shown: " + e.Message);
            }
        }

        // Facial Animation blushes a pawn with the Naked thought or an ideoligion's "uncovered" disapproval (its and
        // Experimentals' Thought_Naked animation: the blush head shape and worried brows). A pawn with the Furskin gene is
        // drawn covered in fur, so that blush looks wrong: those thoughts are left out of the list Facial Animation picks
        // its animations by (FAHelper.GetThoughts), which is all it reads them for. The mood itself is untouched.
        public static void PatchBlush(Harmony harmony)
        {
            try
            {
                if (!ModsConfig.IsActive("Nals.FacialAnimation"))
                {
                    return;
                }
                Type helper = GenTypes.GetTypeInAnyAssembly("FacialAnimation.FAHelper");
                MethodInfo thoughts = helper == null ? null : AccessTools.Method(helper, "GetThoughts", new Type[] { typeof(Pawn) });
                if (thoughts == null || thoughts.ReturnType != typeof(List<Thought>))
                {
                    Log.Warning(Tag + "Facial Animation's thoughts were not found; furskinned pawns blush when naked.");
                    return;
                }
                harmony.Patch(thoughts, postfix: new HarmonyMethod(typeof(FaceLayers), nameof(ThoughtsPostfix)));
            }
            catch (Exception e)
            {
                Log.Warning(Tag + "furskinned pawns blush when naked: " + e.Message);
            }
        }

        private static void ThoughtsPostfix(Pawn pawn, List<Thought> __result)
        {
            if (pawn == null || __result == null || __result.Count == 0 || !WalkFigures.HasFurskin(pawn))
            {
                return;
            }
            __result.RemoveAll(NakedBlush);
        }

        // The thoughts Thought_Naked is played for: Naked and the ideoligion's ..Uncovered_Disapproved_<gender> ones.
        private static bool NakedBlush(Thought t)
        {
            string name = t?.def?.defName;
            return name != null && (name == "Naked" || name.Contains("Uncovered_Disapproved"));
        }

        // The pawn's eyeball controller, or null if it has none or Facial Animation has not set it up yet (it will load
        // the eyes as they are when it does).
        private static ThingComp EyesOf(Pawn pawn)
        {
            List<ThingComp> comps = pawn.AllComps;
            for (int i = 0; i < comps.Count; i++)
            {
                if (eyeballType.IsInstanceOfType(comps[i]))
                {
                    return controllerPawnField.GetValue(comps[i]) != null ? comps[i] : null;
                }
            }
            return null;
        }

        // Facial Animation also reads an eye colour gene (Eyes_Red, Eyes_Gray, its EyeballColorDefs) only when it loads
        // the textures, and a gene changing doesn't make it load them: a gene added to a living pawn would show only
        // after the save is loaded again. Off the main thread it is only marked, for when the render tree is rebuilt.
        private static void GenesPostfix(Pawn_GeneTracker __instance)
        {
            Pawn pawn = __instance.pawn;
            if (pawn == null)
            {
                return;
            }
            try
            {
                ThingComp eyes = EyesOf(pawn);
                if (eyes == null)
                {
                    return;
                }
                setDirtyMethod.Invoke(eyes, null);
                if (UnityData.IsInMainThread)
                {
                    reloadMethod.Invoke(eyes, null);
                }
            }
            catch (Exception e)
            {
                Log.ErrorOnce(Tag + "reloading Facial Animation's eyes failed: " + e, 61938204);
            }
        }

        private static void HealthPostfix(HediffSet __instance)
        {
            Pawn pawn = __instance.pawn;
            if (pawn == null || !UnityData.IsInMainThread || !pawn.SpawnedOrAnyParentSpawned)
            {
                return;
            }
            try
            {
                ThingComp eyes = EyesOf(pawn);
                if (eyes == null)
                {
                    return;
                }
                string[] labels = EyeLabels(pawn.def);
                Vector2 health = new Vector2(EyeHealth(pawn, labels[0]), EyeHealth(pawn, labels[1]));
                Vector2 was;
                if (eyeHealth.TryGetValue(pawn.thingIDNumber, out was) && was == health)
                {
                    return;
                }
                eyeHealth[pawn.thingIDNumber] = health;   // the first look reloads too: the eye may have changed since the load
                setDirtyMethod.Invoke(eyes, null);
                reloadMethod.Invoke(eyes, null);
            }
            catch (Exception e)
            {
                Log.ErrorOnce(Tag + "reloading Facial Animation's eyes failed: " + e, 61938204);
            }
        }

        // An eye's health as Facial Animation reads it (0 missing or blind .. 1), or 1 for a body without that eye.
        private static float EyeHealth(Pawn pawn, string label)
        {
            List<BodyPartRecord> parts = pawn.RaceProps.body.AllParts;
            for (int i = 0; i < parts.Count; i++)
            {
                if (parts[i].untranslatedCustomLabel == label)
                {
                    return Math.Min(1f, PawnCapacityUtility.CalculatePartEfficiency(pawn.health.hediffSet, parts[i]));
                }
            }
            return 1f;
        }

        // Reads a face_*.obj from the exporter. Like IsoRim's loader, z is flipped (the file faces -Z, the game's model
        // space +Z) and the triangles are kept in the file's order. Null if the file is missing.
        public static Patch Load(string path)
        {
            if (!File.Exists(path))
            {
                return null;
            }
            List<Vector3> pos = new List<Vector3>();
            List<Vector2> tex = new List<Vector2>();
            List<Vector3> verts = new List<Vector3>();
            List<Vector2> uvs = new List<Vector2>();
            Vector3 centre = Vector3.zero;
            foreach (string raw in File.ReadAllLines(path))
            {
                string[] t = raw.Trim().Split((char[])null, StringSplitOptions.RemoveEmptyEntries);
                if (t.Length >= 5 && t[0] == "#" && t[1] == "centre")
                {
                    centre = new Vector3(Num(t[2]), Num(t[3]), -Num(t[4]));
                }
                else if (t.Length >= 4 && t[0] == "v")
                {
                    pos.Add(new Vector3(Num(t[1]), Num(t[2]), -Num(t[3])));
                }
                else if (t.Length >= 3 && t[0] == "vt")
                {
                    tex.Add(new Vector2(Num(t[1]), Num(t[2])));
                }
                else if (t.Length >= 4 && t[0] == "f")
                {
                    for (int k = 1; k <= 3; k++)
                    {
                        string[] ix = t[k].Split('/');
                        verts.Add(pos[int.Parse(ix[0]) - 1]);
                        uvs.Add(tex[int.Parse(ix[1]) - 1]);
                    }
                }
            }
            if (verts.Count == 0)
            {
                return null;
            }
            List<int> tris = new List<int>(verts.Count);
            for (int i = 0; i < verts.Count; i++)
            {
                tris.Add(i);
            }
            List<Vector2> placed = Tuned(uvs);
            return new Patch { face = MeshOf(verts, placed, tris), mouth = MeshOf(verts, Zoomed(placed, MouthRaise), tris), mouthLow = MeshOf(verts, Zoomed(placed, MouthRaisePig), tris), centre = centre };
        }

        // A patch whose vertices are moved every frame (SkinnedFigure), made from its rest pose. The face and mouth meshes
        // share the vertex order, so both take the same posed vertices.
        // edgeTris (null: tris): the triangles whose outline is the patch's edge for its shading (EdgeOf): the patch less
        // the scalp's, which a pawn with hair has cut away (SkinnedFigure.FaceTrisOff).
        public static Patch NewPatch(Vector3[] verts, Vector2[] uvs, int[] tris, Vector3 centre, int[] edgeTris = null)
        {
            List<Vector3> v = new List<Vector3>(verts);
            List<Vector2> uv = new List<Vector2>(uvs);
            List<Vector2> placed = Tuned(uv);
            List<int> t = new List<int>(tris);
            float[] bald = EdgeOf(v, t);
            float[] hair = edgeTris != null ? EdgeOf(v, new List<int>(edgeTris)) : bald;
            List<Vector2> mouthUv = Zoomed(placed, MouthRaise), mouthLowUv = Zoomed(placed, MouthRaisePig);
            Patch p = new Patch { face = MeshOf(v, placed, t, bald), mouth = MeshOf(v, mouthUv, t, bald), mouthLow = MeshOf(v, mouthLowUv, t, bald), centre = centre,
                edgeHair = hair, edgeBald = bald, faceUv = placed, mouthUv = mouthUv, mouthLowUv = mouthLowUv };
            p.face.MarkDynamic();
            p.mouth.MarkDynamic();
            p.mouthLow.MarkDynamic();
            p.face.bounds = p.mouth.bounds = p.mouthLow.bounds = PatchBounds;
            return p;
        }

        // Set once, roomy enough for any pose (cells, the model's own space): it is only for culling.
        public static readonly Bounds PatchBounds = new Bounds(new Vector3(0f, 0.7f, 0f), new Vector3(2.5f, 2f, 2.5f));

        // The mouth's texture places: enlarged round the mouth and moved up the face by raise (texture widths). The player's
        // tuning of each face mod goes on top in the shader (FaceTuning.cs, TuneOf).
        private static List<Vector2> Zoomed(List<Vector2> uvs, float raise)
        {
            List<Vector2> zoomed = new List<Vector2>(uvs.Count);
            Vector2 shift = new Vector2(0f, raise);
            float zoom = MouthZoom;
            for (int i = 0; i < uvs.Count; i++)
            {
                zoomed.Add(MouthCentre + (uvs[i] - MouthCentre - shift) / zoom);
            }
            return zoomed;
        }

        // How far up the face Facial Animation's art is moved, in texture widths (found in game with FaceTuning; it sat a
        // little high on the chibi's head). The ridges, the flat beard and eye wounds share the patch, so move with it.
        internal const float FaceRaise = -0.006f;

        // The whole face's texture places moved up by FaceRaise (texture widths; up, as the art moves, so the places move
        // the other way). The player's tuning of each face mod is moved and scaled about the eye line (FacePivot) in the
        // shader, per layer (FaceTuning.cs), so the ridges, flat beard and wounds sharing the patch stay put.
        internal static readonly Vector2 FacePivot = new Vector2(0.5f, 1f - 70.6f / 128f);
        private static List<Vector2> Tuned(List<Vector2> uvs)
        {
            List<Vector2> moved = new List<Vector2>(uvs.Count);
            Vector2 shift = new Vector2(0f, FaceRaise);
            for (int i = 0; i < uvs.Count; i++)
            {
                moved.Add(uvs[i] - shift);
            }
            return moved;
        }

        private static float Num(string s)
        {
            return float.Parse(s, CultureInfo.InvariantCulture);
        }

        private static Mesh MeshOf(List<Vector3> verts, List<Vector2> uvs, List<int> tris, float[] edge = null)
        {
            List<Color32> colors = new List<Color32>(verts.Count);
            List<Vector4> tags = new List<Vector4>(verts.Count);
            float[] under = UnderOf(verts, uvs, tris);
            edge = edge ?? EdgeOf(verts, tris);
            List<Vector4> places = new List<Vector4>(verts.Count);
            for (int i = 0; i < verts.Count; i++)
            {
                // The texture place (xy) and how near the patch's edge the vertex is (z, EdgeOf), which the shaders read
                // as vLocal.x (the wounds' place in their square, on meshes of their own).
                places.Add(new Vector4(uvs[i].x, uvs[i].y, edge[i], 0f));
                colors.Add(new Color32(255, 255, 255, 255));
                // Clipped under the roof over where it is drawn, as IsoRim's moving models are (xyz; IsoRim reads no more),
                // and how far the patch turns under there (w).
                Vector3 tag = Api.MovingMeshTag;
                tags.Add(new Vector4(tag.x, tag.y, tag.z, under[i]));
            }
            Mesh m = new Mesh();
            m.SetVertices(verts);
            m.SetColors(colors);
            m.SetUVs(0, places);
            m.SetUVs(1, tags);
            m.SetTriangles(tris, 0);
            m.RecalculateBounds();
            return m;
        }

        // Puts the shading's edge for a head with hair or a bald one (Patch.edgeHair, edgeBald) in the patch's meshes, when
        // it changes (SkinnedFigure.DrawBody, as it cuts the scalp's triangles away or puts them back). A bald head's patch
        // runs whole up over the crown: given the hair's edge, its shading gave way to the head's own along the scalp's
        // line, a dark band with the head's lit top above it (Maru, Dec 9 2026).
        public static void SetEdge(Patch p, bool hair)
        {
            if (p == null || p.edgeHair == null || p.edgeIsHair == hair)
            {
                return;
            }
            p.edgeIsHair = hair;
            float[] edge = hair ? p.edgeHair : p.edgeBald;
            p.face.SetUVs(0, PlacesOf(p.faceUv, edge));
            p.mouth.SetUVs(0, PlacesOf(p.mouthUv, edge));
            p.mouthLow.SetUVs(0, PlacesOf(p.mouthLowUv, edge));
            p.face.bounds = p.mouth.bounds = p.mouthLow.bounds = PatchBounds;   // (the engine works its own out again)
        }

        private static List<Vector4> PlacesOf(List<Vector2> uvs, float[] edge)
        {
            List<Vector4> places = new List<Vector4>(uvs.Count);
            for (int i = 0; i < uvs.Count; i++)
            {
                places.Add(new Vector4(uvs[i].x, uvs[i].y, edge[i], 0f));
            }
            return places;
        }

        // Cells in from the patch's edge over which its own shading (the cel shade, CelFace, and the hair's shadow) gives
        // way to the head's: faded by a ball round the head's middle alone, it still had some strength where the patch
        // ends inside that ball (the temples, the jaw), and stopped there in a hard line against the head beside it
        // (Maru, Dec 9 2026).
        internal static float EdgeEase = 0.06f;

        // How near the patch's edge each vertex is: 1 on it (a vertex of an edge only one triangle has), easing to 0 at
        // EdgeEase cells in, by the shortest way along the patch's edges (rest pose).
        private static float[] EdgeOf(List<Vector3> verts, List<int> tris)
        {
            int n = verts.Count;
            Dictionary<long, int> uses = new Dictionary<long, int>();
            List<int>[] next = new List<int>[n];
            for (int i = 0; i < n; i++)
            {
                next[i] = new List<int>();
            }
            for (int t = 0; t + 2 < tris.Count; t += 3)
            {
                for (int k = 0; k < 3; k++)
                {
                    int a = tris[t + k], b = tris[t + (k + 1) % 3];
                    long key = a < b ? ((long)a << 32) | (uint)b : ((long)b << 32) | (uint)a;
                    int count;
                    uses.TryGetValue(key, out count);
                    uses[key] = count + 1;
                    if (count == 0)
                    {
                        next[a].Add(b);
                        next[b].Add(a);
                    }
                }
            }
            float[] far = new float[n];
            for (int i = 0; i < n; i++)
            {
                far[i] = float.MaxValue;
            }
            foreach (KeyValuePair<long, int> e in uses)
            {
                if (e.Value == 1)
                {
                    far[(int)(e.Key >> 32)] = 0f;
                    far[(int)(e.Key & 0xffffffff)] = 0f;
                }
            }
            // Relaxed until settled (a patch has a hundred or so vertices, made once).
            bool moved = true;
            for (int pass = 0; moved && pass < n; pass++)
            {
                moved = false;
                for (int i = 0; i < n; i++)
                {
                    foreach (int j in next[i])
                    {
                        if (far[j] == float.MaxValue)
                        {
                            continue;
                        }
                        float d = far[j] + Vector3.Distance(verts[i], verts[j]);
                        if (d < far[i] - 1e-7f)
                        {
                            far[i] = d;
                            moved = true;
                        }
                    }
                }
            }
            float[] edge = new float[n];
            for (int i = 0; i < n; i++)
            {
                edge[i] = far[i] == float.MaxValue ? 0f : 1f - Mathf.SmoothStep(0f, 1f, Mathf.Clamp01(far[i] / EdgeEase));
            }
            return edge;
        }

        // How far the patch turns under at each vertex: 1 - 1 / the stretch of the art down the surface there, 0 facing the
        // front, towards 1 on a surface seen edge-on from the front. The patch's texture places are a projection from the
        // front (v by height alone), so where it turns under, under the chin or the nose, a few rows of the art are drawn
        // across the whole of that surface. Stretch: the length of a step of v along a triangle over its rise (v is
        // height times a constant, so no scale is needed), each vertex the mean of its triangles' by their area. Rest pose.
        private static float[] UnderOf(List<Vector3> verts, List<Vector2> uvs, List<int> tris)
        {
            float[] sum = new float[verts.Count], weight = new float[verts.Count];
            for (int t = 0; t + 2 < tris.Count; t += 3)
            {
                int a = tris[t], b = tris[t + 1], c = tris[t + 2];
                Vector3 e1 = verts[b] - verts[a], e2 = verts[c] - verts[a];
                Vector2 d1 = uvs[b] - uvs[a], d2 = uvs[c] - uvs[a];
                float area = Vector3.Cross(e1, e2).magnitude;
                float det = d1.x * d2.y - d1.y * d2.x;
                float turned;
                if (Mathf.Abs(det) < 1e-9f)
                {
                    turned = 1f;   // edge on to the front
                }
                else
                {
                    // The surface's step for a step of v (u held): the second column of the inverse of [d1 d2], through [e1 e2].
                    Vector3 alongV = (e2 * d1.x - e1 * d2.x) / det;
                    float rise = Mathf.Abs(alongV.y);
                    turned = rise > 1e-9f ? Mathf.Clamp01(1f - rise / alongV.magnitude) : 1f;
                }
                foreach (int v in new[] { a, b, c })
                {
                    sum[v] += turned * area;
                    weight[v] += area;
                }
            }
            for (int i = 0; i < sum.Length; i++)
            {
                sum[i] = weight[i] > 0f ? sum[i] / weight[i] : 0f;
            }
            return sum;
        }

        // Which layers fade where the patch turns under (MarusFace.frag.glsl's UnderFrom): were the overlays of FaceAreas.cs
        // (skin overlays, emotions, the head's cover) and the pieces split from them, whose art reaches below the mouth (Wanted:
        // A facial anim. Extension's stubble and goatee), smeared by the projection over the underside of the chin. Since
        // Dec 2026 none do (Maru): the fade left their colour (the head's cover, the plaster's skin) ending in a soft edge under
        // the chin; the flat beard fades instead (DrawFlat's under). OverlaysFadeUnder turns the old rule back on.
        private const bool OverlaysFadeUnder = false;

        private static bool FadesUnder(string kind, string layer)
        {
#if AUTOTEST
            if (TestNoUnder)
            {
                return false;
            }
#endif
            return OverlaysFadeUnder && (HasAreas(kind, layer) || kind == EyeAreaKind || kind == MouthAreaKind);
        }

#if AUTOTEST
        internal static bool TestNoUnder;   // the stubble autotest's before: nothing fades under
#endif
        private const int CutUnder = 4;   // with the eye cut (CutLeft, CutRight): the layer fades under (FadesUnder)

        private static void Prune()
        {
            int now = Find.TickManager != null ? Find.TickManager.TicksGame : 0;
            if (now >= prunedAt && now - prunedAt < PruneEvery)
            {
                return;
            }
            prunedAt = now;
            foreach (KeyValuePair<int, Face> e in faces)
            {
                Pawn p = e.Value.pawn;
                if (p == null || p.Destroyed || p.Dead || !p.Spawned)
                {
                    gone.Add(e.Key);
                }
            }
            for (int i = 0; i < gone.Count; i++)
            {
                faces.Remove(gone[i]);
            }
            gone.Clear();
        }

        // Which of a controller's layers go on the 3D head. The head's Basic layer (and the skin's, when it is the whole
        // sprite skin: see Draw) carry the sprite head's dark outline.
        private static bool Wanted(string kind, object layer)
        {
            if (kind == "HeadControllerComp")
            {
                string l = layer != null ? layer.ToString() : "";
                return l == "Cover" || l == "Highlight";
            }
            return true;
        }

        // The pawn's Facial Animation layers, bottom first, read anew whenever its render tree is rebuilt.
        private static Face FaceOf(Pawn pawn)
        {
            try
            {
                PawnRenderTree tree = pawn.Drawer != null && pawn.Drawer.renderer != null ? pawn.Drawer.renderer.renderTree : null;
                if (tree == null)
                {
                    return null;
                }
                if (!tree.Resolved)
                {
                    tree.EnsureInitialized(PawnRenderFlags.None);
                }
                if (tree.rootNode == null)
                {
                    return null;
                }
                Prune();
                Face f;
                if (faces.TryGetValue(pawn.thingIDNumber, out f) && f.root == tree.rootNode)
                {
                    return f;
                }
                f = new Face { pawn = pawn, root = tree.rootNode };
                List<PawnRenderNode> found = new List<PawnRenderNode>();
                List<KeyValuePair<float, int>> order = new List<KeyValuePair<float, int>>();
                Stack<PawnRenderNode> open = new Stack<PawnRenderNode>();
                open.Push(tree.rootNode);
                while (open.Count > 0)
                {
                    PawnRenderNode n = open.Pop();
                    if (n == null)
                    {
                        continue;
                    }
                    if (masterType.IsInstanceOfType(n))
                    {
                        f.master = n;
                    }
                    else if (partType.IsInstanceOfType(n))
                    {
                        object controller = controllerField.GetValue(n);
                        string kind = controller != null ? controller.GetType().Name : null;
                        if (kind != null && Wanted(kind, layerTypeField.GetValue(n)))
                        {
                            order.Add(new KeyValuePair<float, int>(n.Props != null ? n.Props.baseLayer : 0f, found.Count));
                            found.Add(n);
                        }
                    }
                    if (n.children != null)
                    {
                        for (int i = 0; i < n.children.Length; i++)
                        {
                            open.Push(n.children[i]);
                        }
                    }
                }
                // Drawn bottom layer first.
                order.Sort((a, b) => a.Key != b.Key ? a.Key.CompareTo(b.Key) : a.Value.CompareTo(b.Value));
                foreach (KeyValuePair<float, int> o in order)
                {
                    PawnRenderNode n = found[o.Value];
                    f.parts.Add(n);
                    f.kinds.Add(controllerField.GetValue(n).GetType().Name);
                    object layer = layerTypeField.GetValue(n);
                    f.layers.Add(layer != null ? layer.ToString() : "");
                }
                faces[pawn.thingIDNumber] = f;
                return f;
            }
            catch (Exception e)
            {
                Log.ErrorOnce(Tag + "reading Facial Animation's face failed: " + e, 61938201);
                return null;
            }
        }

        // ---- Lit materials: one of ours per Facial Animation material and place in the stack.

        private static readonly bool NoLidCover = LaunchEnv.Get("M3AT_NO_LID_COVER") != null;   // (a test: the face without its lid cover)
        private const int ModeTransparent = 0, ModeCutoutSkin = 1, ModeComplex = 2, ModeSkinOverlay = 3, ModeGlow = 4, ModeLidCover = 5;

        private static Dictionary<Shader, int> modes;

        // The game shader's colour maths (MarusFace.frag.glsl _FaceMode), or -1 for a shader not handled here.
        private static int ModeOf(Shader s)
        {
            if (modes == null)
            {
                modes = new Dictionary<Shader, int>();
                AddMode("Map/Transparent", ModeTransparent);
                AddMode("Map/CutoutSkin", ModeCutoutSkin);
                AddMode("Map/CutoutSkinOverride", ModeCutoutSkin);
                AddMode("Map/CutoutComplex", ModeComplex);
                AddMode("Map/CutoutSkinOverlay", ModeSkinOverlay);
                AddMode("Map/MoteGlow", ModeGlow);
            }
            int m;
            return s != null && modes.TryGetValue(s, out m) ? m : -1;
        }

        private static void AddMode(string path, int mode)
        {
            Shader s = ShaderDatabase.LoadShader(path);
            if (s != null && !modes.ContainsKey(s))
            {
                modes.Add(s, mode);
            }
        }

        private static readonly Dictionary<Material, Material[]> lit = new Dictionary<Material, Material[]>();

        // A furred pawn's coat laid out on the face (SkinnedFigure.CoatFace), set by WalkFigures around its Draw, else null.
        // The lid cover (mode 5) is drawn as its colour times its mask, so with the coat multiplied into the mask's colour it
        // comes out as the coat under it rather than a flat strip of the skin's colour across the eyes.
        internal static Color32[] Coat;
        // The skin colour the model's head is drawn in (WalkFigures.SkinOf), set by WalkFigures around its Draw, else null.
        // Facial Animation colours the lid cover in the plain skin colour, but another race's head is drawn in that times its
        // body sprite's tint (SkinTint.cs), so the cover came out as a pale patch round each eye (Wolfein, Ratkin).
        internal static Color? Skin;
        internal static bool TestFaCover;   // racecovers autotest: the lid cover in Facial Animation's colour, as it was

        // The lid cover's colour: the head's, rounded as IsoRim rounds the tint of the head under it (DynamicModels.PartsFor),
        // so the two match exactly; Facial Animation's own (from) where the head's isn't known.
        private static Color CoverColour(Color from)
        {
            Color32 c = Skin.HasValue && !TestFaCover ? new Color(Skin.Value.r, Skin.Value.g, Skin.Value.b, from.a) : from;
            c.r = (byte)(c.r & 0xF8);
            c.g = (byte)(c.g & 0xF8);
            c.b = (byte)(c.b & 0xF8);
            return c;
        }
        // The head's cover (blush, cold, hot) and the emotions Facial Animation colours in the plain skin colour: drawn in the
        // head's (Skin) instead when SkinOverlays is on. Off until seen to look better (racecovers autotest compares).
        internal static bool SkinOverlays;
        private static Color drawSkinFrom;   // the pawn's plain skin colour, Facial Animation's, for this Draw

        private static Color OverlayColour(string kind, string layer, int mode, Color from)
        {
            if (!SkinOverlays || !Skin.HasValue || mode == ModeLidCover || mode == ModeGlow)
            {
                return from;
            }
            if (!(kind == "HeadControllerComp" && layer == "Cover") && kind != "EmotionControllerComp")
            {
                return from;
            }
            if (Mathf.Abs(from.r - drawSkinFrom.r) > 0.01f || Mathf.Abs(from.g - drawSkinFrom.g) > 0.01f || Mathf.Abs(from.b - drawSkinFrom.b) > 0.01f)
            {
                return from;   // in a colour of its own (hair, white): left alone
            }
            return new Color(Skin.Value.r, Skin.Value.g, Skin.Value.b, from.a);
        }
        private static readonly Dictionary<(Texture, Color32[], Vector4, Vector3), Texture> coatedEdges = new Dictionary<(Texture, Color32[], Vector4, Vector3), Texture>();

        // The lid cover's mask as drawn (its upper lashes bolder, FaceInk.cs), with a furred pawn's coat laid in. Where the
        // mask's lines are a distance field (FaceEdges.cs, a grey mask), the coat goes into its brightness (green) after
        // the lines are found, so the coat's own dark marks (the nose's tip) stay as soft as the coat on the head round them:
        // laid in before, the line finder took the nose's tip for ink and drew it a hard black dot (2026-12-14, Maru).
        // Otherwise the coat is multiplied into the mask before (CoatedMask).
        private static Texture CoverMask(Texture mask, Vector2 shift, float spread, Vector3 tune)
        {
            Texture edges = Thicker(mask, true);
            Color32[] texels;
            if (Coat == null || edges == null || !greyMaskTexels.TryGetValue(edges, out texels))
            {
                return Thicker(CoatedMask(mask, shift, spread, tune), true);
            }
            Vector4 at = new Vector4(Round4(shift.x), Round4(shift.y), Round4(spread), 0f);
            Vector3 tuned = new Vector3(Round4(tune.x), Round4(tune.y), Round4(tune.z));
            Texture made;
            if (coatedEdges.TryGetValue((edges, Coat, at, tuned), out made))
            {
                return made;
            }
            made = edges;
            try
            {
                int n = SkinnedFigure.CoatFaceSize;
                if (texels.Length == n * n && Coat.Length >= n * n)
                {
                    Color32[] mixed = (Color32[])texels.Clone();
                    float scale = 1f + tuned.x;
                    for (int y = 0; y < n; y++)
                    {
                        float faceY = ((y + 0.5f) / n + at.y - tuned.z) / scale;
                        for (int x = 0; x < n; x++)
                        {
                            int i = y * n + x;
                            float faceX = (AcrossBefore((x + 0.5f) / n, at.x, at.z) - tuned.y) / scale;
                            Color32 c = CoatAt(faceX, faceY, n);
                            float lum = (0.3f * c.r + 0.59f * c.g + 0.11f * c.b) / 255f;
                            mixed[i].g = (byte)Mathf.RoundToInt(mixed[i].g * lum);
                        }
                    }
                    made = EdgeTexture(mixed, n, texels[0].b, "Marus_coated_" + edges.name, false);
                }
            }
            catch (Exception e)
            {
                Log.WarningOnce(Tag + "could not lay the coat into the lid cover's lines: " + e.Message, 61938208);
            }
            coatedEdges[(edges, Coat, at, tuned)] = made;
            return made;
        }

        private static readonly Dictionary<(Texture, Color32[], Vector4, Vector3), Texture> coated = new Dictionary<(Texture, Color32[], Vector4, Vector3), Texture>();

        // The lid cover's mask with the coat multiplied in. Its texel at mask place m is drawn on the face where the layer's
        // places come to m: the face's own place (the patch's, which Coat is laid out in) through the player's tuning, Facial
        // Animation's offset and the eyes' spread (the shaders' TuneOf, ShiftOf, SpreadAt). So each texel takes the coat at
        // that place, worked back from m; read at m itself, the coat in the cover stood off the coat under it, and its plain
        // fur cut the nose's dark tip off in the cover's edge (2026-12-14, Maru). shift, spread, tune: the layer's, as drawn.
        private static Texture CoatedMask(Texture mask, Vector2 shift = default(Vector2), float spread = 0f, Vector3 tune = default(Vector3))
        {
            if (Coat == null || mask == null)
            {
                return mask;
            }
            Vector4 at = new Vector4(Round4(shift.x), Round4(shift.y), Round4(spread), 0f);
            Vector3 tuned = new Vector3(Round4(tune.x), Round4(tune.y), Round4(tune.z));
            Texture made;
            if (coated.TryGetValue((mask, Coat, at, tuned), out made))
            {
                return made;
            }
            made = mask;
            try
            {
                int n = SkinnedFigure.CoatFaceSize;
                Color32[] px = Api.ReadSpritePixels(mask, n);   // rows bottom first, as Coat
                if (px != null && px.Length >= n * n && Coat.Length >= n * n)
                {
                    Color32[] mixed = new Color32[n * n];
                    float scale = 1f + tuned.x;
                    for (int y = 0; y < n; y++)
                    {
                        float faceY = ((y + 0.5f) / n + at.y - tuned.z) / scale;
                        for (int x = 0; x < n; x++)
                        {
                            int i = y * n + x;
                            Color32 m = px[i];
                            float faceX = (AcrossBefore((x + 0.5f) / n, at.x, at.z) - tuned.y) / scale;
                            Color32 c = CoatAt(faceX, faceY, n);
                            mixed[i] = new Color32((byte)(m.r * c.r / 255), (byte)(m.g * c.g / 255), (byte)(m.b * c.b / 255), m.a);
                        }
                    }
                    Texture2D t = new Texture2D(n, n, TextureFormat.RGBA32, false);
                    t.name = "Marus_coated_" + mask.name;
                    t.wrapMode = TextureWrapMode.Clamp;
                    t.filterMode = FilterMode.Bilinear;
                    t.SetPixels32(mixed);
                    t.Apply(false, true);
                    made = t;
                }
            }
            catch (Exception e)
            {
                Log.WarningOnce(Tag + "could not lay the coat into the lid cover: " + e.Message, 61938207);
            }
            coated[(mask, Coat, at, tuned)] = made;
            return made;
        }

        private static float Round4(float v)
        {
            return Mathf.Round(v * 1e4f) / 1e4f;
        }

        // The tuned place across (a) whose layer place is m: m = a - shift + spread * clamp((0.5 - a) / SpreadEase, -1, 1)
        // (the shaders' SpreadAt), by halving (the spread can fold the middle strip, where any answer will do).
        private const float SpreadEase = 0.03f;   // as the shaders'

        private static float AcrossBefore(float m, float shift, float spread)
        {
            if (Mathf.Abs(spread) < 1e-6f)
            {
                return m + shift;
            }
            float lo = -2f, hi = 3f;
            for (int k = 0; k < 40; k++)
            {
                float a = (lo + hi) * 0.5f;
                float f = a - shift + spread * Mathf.Clamp((0.5f - a) / SpreadEase, -1f, 1f) - m;
                if (f > 0f)
                {
                    hi = a;
                }
                else
                {
                    lo = a;
                }
            }
            return (lo + hi) * 0.5f;
        }

        // The coat (Coat, n square, rows bottom first) at a face place, read bilinearly, held at its edge.
        private static Color32 CoatAt(float u, float v, int n)
        {
            float fx = Mathf.Clamp(u * n - 0.5f, 0f, n - 1.001f), fy = Mathf.Clamp(v * n - 0.5f, 0f, n - 1.001f);
            int x0 = (int)fx, y0 = (int)fy;
            float tx = fx - x0, ty = fy - y0;
            Color32 a = Coat[y0 * n + x0], b = Coat[y0 * n + x0 + 1], c = Coat[(y0 + 1) * n + x0], d = Coat[(y0 + 1) * n + x0 + 1];
            return Color32.Lerp(Color32.Lerp(a, b, tx), Color32.Lerp(c, d, tx), ty);
        }
        private const int MaxLayers = 47;   // queues 2950 to 2996, under the ridges and the flat beard (RidgeQueue, FlatQueue)
        private static readonly int faceModeId = Shader.PropertyToID("_FaceMode");

        private static Material LitFor(Material source, int mode, int place, Vector2 shift = default(Vector2), float spread = 0f, Vector3 tune = default(Vector3))
        {
            Material[] byPlace;
            if (!lit.TryGetValue(source, out byPlace))
            {
                byPlace = new Material[MaxLayers];
                lit[source] = byPlace;
            }
            place = Mathf.Clamp(place, 0, MaxLayers - 1);
            Material m = byPlace[place];
            if (m == null)
            {
                m = new Material(mode == ModeGlow ? glowShader : layerShader);
                m.name = "MarusFace_" + source.name + "_" + place;
                m.SetFloat(faceModeId, mode);
                if (mode != ModeGlow)
                {
                    m.renderQueue = LayerQueue + place;   // drawn in the stack's order
                }
                byPlace[place] = m;
            }
            // Copied every time: Facial Animation may repaint a material's texture (render-texture layers).
            m.mainTexture = source.mainTexture;
            m.color = source.color;
            if (mode == ModeLidCover)
            {
                m.color = CoverColour(source.color);
            }
            if (mode == ModeComplex)
            {
                m.SetColor(ShaderPropertyIDs.ColorTwo, source.HasProperty(ShaderPropertyIDs.ColorTwo) ? source.GetColor(ShaderPropertyIDs.ColorTwo) : Color.white);
            }
            if (mode == ModeComplex || mode == ModeSkinOverlay || mode == ModeLidCover)
            {
                Texture mask = source.HasProperty(ShaderPropertyIDs.MaskTex) ? source.GetTexture(ShaderPropertyIDs.MaskTex) : null;
                mask = mask != null ? mask : (mode == ModeComplex ? BaseContent.BlackTex : BaseContent.WhiteTex);
                m.SetTexture(ShaderPropertyIDs.MaskTex, mode == ModeLidCover ? CoverMask(mask, shift, spread, tune) : mask);   // the coat laid as the layer is (CoatedMask)
            }
            return m;
        }

        // Draws the pawn's face on this frame's patch, placed as Api.DrawModel places the model: position true space (cells),
        // yaw degrees about the vertical, size the model's scale.
        // wounds: those on the eyes themselves (Wounds.cs), drawn in the stack under the lids. lowMouth: the mouth moved down
        // below the pig snout's nostrils (MouthRaisePig).
        // speaking: 0 .. 1, how much of a talking clip the figure has on; past SpeakFrom the mouth opens and closes on
        // syllables (MouthOpen), Facial Animation's "open" mouth shape swapped in for whatever mouth it shows.
        public static void Draw(Pawn pawn, Patch patch, Vector3 position, float yaw, float size, EyeWound[] wounds = null, bool lowMouth = false, float speaking = 0f)
        {
            if (ExpansionApi.DrawFace(pawn, position, yaw, size, speaking))
            {
                return;   // a content pack drew this race's face (ExpansionApi 2)
            }
            drawSkinFrom = pawn.story != null ? pawn.story.SkinColor : Color.white;
            TakeEyeFit(pawn);   // its eyes' layers fitted to a human's (FaceGaze.cs), whichever comes first
            TakeQuirk(pawn);    // and set a little off for an ugly pawn (FaceQuirks.cs)
            drawMouthScale = 1f;
            drawMouthShape = 1f;
            mouthShaped = false;
            if (patch == null || !Available || !Api.ViewReady)
            {
                return;
            }
            SetFaceGlobals();
            Face f = FaceOf(pawn);
            if (f == null || f.parts.Count == 0)
            {
                return;
            }
            try
            {
                int tick = Find.TickManager.TicksGame;
                if (f.tick != tick && f.master != null && updateMethod != null)
                {
                    f.tick = tick;
                    KeepController(f, tick);
                    updateMethod.Invoke(f.master, null);
                }
                Matrix4x4 placed = PlacedAt(position, yaw, size);
                drawEyeTune = Vector3.zero;
                BeginTuneNotes(pawn);
                if (f.whiteTick != tick)
                {
                    f.whiteTick = tick;
                    f.white = WhiteTintOf(pawn);
                }
                whiteTint = f.white;
                if (f.missingTick != tick)
                {
                    f.missingTick = tick;
                    f.missing = MissingEyes(pawn);
                }
                // A moving patch poses mouthLow only once it has been asked for, so the first frame keeps the plain mouth.
                Mesh mouth = lowMouth && patch.lowUsed && patch.mouthLow != null ? patch.mouthLow : patch.mouth;
                patch.lowUsed |= lowMouth;
                bool mouthOpen = speaking > SpeakFrom && TalkingMouths && MouthOpen(pawn.thingIDNumber);
#if AUTOTEST
                mouthOpen |= TestMouthOpen;
                if (speaking > SpeakFrom)
                {
                    if (mouthOpen) { TalkOpenDraws++; } else { TalkShutDraws++; }
                    int drawn;
                    TalkDrawsOf.TryGetValue(pawn.thingIDNumber, out drawn);
                    TalkDrawsOf[pawn.thingIDNumber] = drawn + 1;
                }
#endif
                int place = 0;
                Texture iris = null, white = null;   // this frame's eye textures, the shape of the eye the wounds are cut to
                bool woundsDrawn = wounds == null || wounds.Length == 0;
                // Stacked (DrawStacked): the layers gathered here and drawn eight to a draw at the end. Not with wounds on
                // the eye, which go in between the layers.
                bool stacking = StackLayers && stackShader != null && woundsDrawn;
                calls.Clear();
                eyeLayers.Clear();
                pendingMouth.Clear();
                for (int i = 0; i < f.parts.Count; i++)
                {
                    PawnRenderNode node = f.parts[i];
                    object rot = overrideRotField.GetValue(node);
                    overrideRotField.SetValue(node, south);
                    Graphic g = node.GraphicFor(pawn);
                    overrideRotField.SetValue(node, rot);   // as it was, for the game's own drawing (portraits)
                    string kind = f.kinds[i];
#if AUTOTEST
                    if (noting)
                    {
                        TestPaths.Add(kind.Replace("ControllerComp", "") + "/" + f.layers[i] + " (" + node.GetType().Name + "): "
                            + (g == null ? "none" : (g.path ?? "?").Replace("\0", " + ")));
                    }
#endif
                    Vector2 shift = ShiftOf(node, g, kind, f.layers[i]);
                    if (kind == "MouthControllerComp")
                    {
                        shift.y += RaceMouthShift(pawn, g);   // another race's mouth on a human's row
                        shift.y += StyleMouthShift(pawn);   // and a body style's on its own jaw
                        drawMouthScale = RaceMouthScale(pawn, g);   // and at about a human's size (FaceRestyle.cs)
                    }
                    else if (kind == "EyeballControllerComp")
                    {
                        drawSpread = RaceEyeSpread(pawn, g);   // another race's eyes fitted to a human's
                    }
                    shift.y += EyeRiseOf(kind);   // and moved up to a human's row
                    if (kind == "EyeballControllerComp" && f.layers[i].EndsWith("_Basic", StringComparison.Ordinal))
                    {
                        NoteEyeLayer(g, f.layers[i], shift);   // for a prosthetic eye's iris
                        NoteEyeMod(pawn, g);                   // and the mod its eyes' fit is pinned by (FacePins.cs)
                        drawEyeTune = WithEyeFit(TuneOf(g, kind, 0f), kind);     // and the eye wounds, tuned with the eyes
                    }
                    if (!woundsDrawn)
                    {
                        // The lid's own layers come after the white (its Bottom) and the iris, so a wound drawn here goes
                        // on the eye and under the lid, which closes over it as the pawn blinks.
                        string layer = f.layers[i];
                        if (kind == "LidControllerComp" && layer != "Bottom")
                        {
                            DrawEyeWounds(wounds, iris, white, f.missing, patch, placed, ref place);
                            woundsDrawn = true;
                        }
                        else if (kind == "LidControllerComp")
                        {
                            white = LayerTexture(g);
                        }
                        else if (kind == "EyeballControllerComp" && layer.EndsWith("Basic", StringComparison.Ordinal))
                        {
                            iris = LayerTexture(g);
                        }
                    }
                    if (mouthOpen && kind == "MouthControllerComp")
                    {
                        Graphic open = ShapeGraphic(node, pawn, "open");
#if AUTOTEST
                        string was = g != null && g.MatSouth != null && g.MatSouth.mainTexture != null ? g.MatSouth.mainTexture.name : "none";
                        string now = open != null && open.MatSouth != null && open.MatSouth.mainTexture != null ? open.MatSouth.mainTexture.name : "none";
                        TalkTextures.Add(f.layers[i] + ": " + was + " -> " + (open == null ? "no open graphic" : IsDummy(open) ? "dummy" : now + " (" + open.path + ")"));
                        if (f.layers[i] == "Basic" && (open == null || IsDummy(open) || now == was))
                        {
                            TalkNoOpen++;
                        }
#endif
                        if (open != null && !IsDummy(open))
                        {
                            g = open;
                        }
                    }
#if AUTOTEST
                    string forced = kind == "HeadControllerComp" && f.layers[i] == "Cover" ? TestHeadShape : kind == "EmotionControllerComp" ? TestEmotionShape : null;
                    if (forced != null)
                    {
                        Graphic shaped = ShapeGraphic(node, pawn, forced);
                        if (shaped != null && !IsDummy(shaped))
                        {
                            g = shaped;
                        }
                    }
#endif
                    int cut = 0;
                    if (f.missing != 0 && kind == "EyeballControllerComp")
                    {
                        cut = f.missing;   // the eye's white, iris and shine
                    }
                    else if (f.missing != 0 && kind == "LidControllerComp")
                    {
                        // The open lid on the eyes still there, and Facial Animation's closed lid (as it blinks) on the
                        // missing ones.
                        Graphic closed = ClosedLid(node, pawn);
                        if (closed != null && closed != g)
                        {
                            Layer(stacking, g, kind, f.layers[i], f.missing, shift, patch, mouth, placed, ref place);
                            g = closed;
                            cut = CutBoth & ~f.missing;
                        }
                    }
                    if (cut == 0 && SplitFaceAreas(stacking, g, kind, f.layers[i], shift, patch, mouth, placed, ref place))
                    {
                        continue;   // an overlay's eye and mouth areas, drawn with the eyes and the mouth (FaceAreas.cs)
                    }
                    Layer(stacking, g, kind, f.layers[i], cut, shift, patch, mouth, placed, ref place);
                    if (kind == "EyeballControllerComp" && f.layers[i].EndsWith("_Basic", StringComparison.Ordinal) && cut != CutBoth)
                    {
                        Color? glow = WalkFigures.EyeGlowOf(pawn);   // Maru's eyes on the hunt (EyeGlow.cs)
                        if (glow.HasValue)
                        {
                            DrawEyeGlow(g, kind, cut, shift, WithEyeFit(TuneOf(g, kind, MouthRaise), kind), patch, placed, glow.Value);
                        }
                    }
                }
                if (pendingMouth.Count > 0)
                {
                    DrawPendingMouth(stacking, Vector2.zero, null, patch, mouth, placed, ref place);   // no mouth layer to go with
                }
                if (stacking)
                {
                    DrawStacked(patch, mouth, placed, ref place);
                }
                if (!woundsDrawn)
                {
                    DrawEyeWounds(wounds, iris, white, f.missing, patch, placed, ref place);   // no lid layers at all
                }
#if AUTOTEST
                PerfFaceDone(pawn);
#endif
            }
            catch (Exception e)
            {
                Log.ErrorOnce(Tag + "drawing Facial Animation's face on the chibi failed: " + e, 61938202);
            }
        }

        // ---- Stacked: up to StackSize layers in one draw (MarusFaceStack.frag.glsl), as drawn one at a time a face took about
        // ten draws, and in the game a face changes (a blink, a new mouth) on under one frame in fifty: each mix of layers
        // gets its material once (stacked, by a hash of what it was made from) and keeps it. The glow layers are drawn as
        // before, added on after the light pass. Turned off (StackLayers), or for a face with wounds on its eyes, or one with
        // a layer whose shader isn't known here (drawn with Facial Animation's own material), each layer is a draw again.

        public static bool StackLayers = true;
#if AUTOTEST
        internal static int StackSize = 8;   // (settable by the test: -m3atStackSize)
        internal static bool StackLogged;

        // A texture's size as the game holds it (width x height, mips, filter), for the face log: whether the art
        // reaches the shader at its file's size.
        private static string TexSize(Texture t)
        {
            return t.width + "x" + t.height + " mips " + t.mipmapCount + " " + t.filterMode + (t is Texture2D t2 ? " " + t2.format : "");
        }
#else
        private const int StackSize = 8;   // the engine's 16 textures a material: a texture and a mask each
#endif
        private const int StackedMost = 4000;   // materials kept at most; past it all are let go and made again as wanted
        private static Shader stackShader;

        private struct LayerCall
        {
            public Graphic g;
            public string kind, layer;
            public int cut;
            public Vector2 shift;   // Facial Animation's offset now (ShiftOf), texture places
            public Vector3 tune;    // the player's tuning of its mod (TuneOf): scale less 1, then the offset
            public Texture tex;     // drawn with this in place of its own texture (FaceAreas.cs), or null
        }

        private struct Stacked
        {
            public Texture tex, mask;
            public Color colour, colourTwo;
            public int mode, cut;
            public bool mouth;
            public bool under;   // faded where the patch turns under (FadesUnder)
            public int call;   // its LayerCall, for one drawn on its own (Solo)
            public Vector2 shift;
            public float spread;   // its halves moved apart (RaceEyeSpread)
            public Vector3 tune;   // the player's tuning of its mod (TuneOf)
        }

        private static readonly List<LayerCall> calls = new List<LayerCall>();
        private static readonly List<Stacked> stack = new List<Stacked>();
        private static readonly Dictionary<long, Material> stacked = new Dictionary<long, Material>();
        private static readonly int mouthMapId = Shader.PropertyToID("_MouthMap");
        private static int[] stackT, stackM, stackC;
        private static readonly int[] stackQ = { Shader.PropertyToID("_Q0"), Shader.PropertyToID("_Q1") };

        // One layer: drawn now, or kept for DrawStacked.
        private static void Layer(bool stacking, Graphic g, string kind, string layer, int cut, Vector2 shift, Patch patch, Mesh mouth, Matrix4x4 placed, ref int place, Texture tex = null)
        {
            if (kind == "MouthControllerComp" && !mouthShaped)
            {
                drawMouthShape = MouthShapeScale(g);   // a wide shape drawn narrower, by its first layer (FaceRestyle.cs)
                mouthShaped = true;                    // so the others go with it
            }
            Vector3 tune = WithEyeFit(TuneOf(g, kind, mouth == patch.mouthLow ? MouthRaisePig : MouthRaise), kind);   // a race's eyes at a human's size (FaceGaze.cs)
            if (kind == "MouthControllerComp" && pendingMouth.Count > 0)
            {
                DrawPendingMouth(stacking, shift, g, patch, mouth, placed, ref place);   // an overlay's mouth area, under it and moved with it (FaceAreas.cs)
            }
            if (stacking)
            {
                calls.Add(new LayerCall { g = g, kind = kind, layer = layer, cut = cut, shift = shift, tune = tune, tex = tex });
            }
            else
            {
                DrawLayer(g, kind, layer, cut, shift, tune, patch, mouth, placed, ref place, tex);
            }
        }

        // The layers gathered by Layer, in their order: the glow layers each on their own, the rest StackSize to a draw.
        private static void DrawStacked(Patch patch, Mesh mouth, Matrix4x4 placed, ref int place)
        {
            stack.Clear();
            for (int i = 0; i < calls.Count; i++)
            {
                LayerCall call = calls[i];
                Material gm = call.g != null ? call.g.MatSouth : null;
                if (gm == null || gm.mainTexture == null || IsDummy(call.g) || call.cut == CutBoth)
                {
                    continue;
                }
                int mode = ModeOf(gm.shader);
                if (mode < 0 && patch.bones != null)
                {
                    mode = ModeTransparent;   // as DrawLayer
                }
                if (mode < 0)
                {
                    // Facial Animation's own material, which only it can draw: every layer a draw of its own, in order.
                    for (int k = 0; k < calls.Count; k++)
                    {
                        DrawLayer(calls[k].g, calls[k].kind, calls[k].layer, calls[k].cut, calls[k].shift, calls[k].tune, patch, mouth, placed, ref place, calls[k].tex);
                    }
                    return;
                }
                if (call.kind == "LidControllerComp" && call.layer == "Cover" && mode == ModeSkinOverlay)
                {
                    mode = ModeLidCover;
                }
                if (mode == ModeLidCover && NoLidCover)
                {
                    continue;   // (a test)
                }
                if (call.kind == "SkinControllerComp" && mode != ModeTransparent)
                {
                    continue;   // as DrawLayer: the whole sprite skin
                }
                if (mode == ModeGlow)
                {
                    DrawLayer(call.g, call.kind, call.layer, call.cut, call.shift, call.tune, patch, mouth, placed, ref place, call.tex);
                    continue;
                }
                // Its colours and mask as LitFor gives its own material.
                Color colour = OverlayColour(call.kind, call.layer, mode, gm.color);
                if (mode == ModeLidCover)
                {
                    colour = CoverColour(gm.color);
                }
                Color two = mode == ModeComplex && gm.HasProperty(ShaderPropertyIDs.ColorTwo) ? gm.GetColor(ShaderPropertyIDs.ColorTwo) : Color.white;
                Texture mask = null;
                if (mode == ModeComplex || mode == ModeSkinOverlay || mode == ModeLidCover)
                {
                    mask = gm.HasProperty(ShaderPropertyIDs.MaskTex) ? gm.GetTexture(ShaderPropertyIDs.MaskTex) : null;
                    mask = mask != null ? mask : (mode == ModeComplex ? BaseContent.BlackTex : BaseContent.WhiteTex);
                    if (mode == ModeLidCover)
                    {
                        mask = CoverMask(mask, call.shift, SpreadOf(call.kind), call.tune);   // its upper lashes bolder (FaceInk.cs)
                    }
                }
                if (call.kind == "LidControllerComp" && call.layer == "Bottom")
                {
                    colour *= whiteTint;
                }
                Texture art = call.tex != null ? call.tex : call.kind == "MouthControllerComp" ? MouthTexture(call.g, gm.mainTexture, call.layer) : gm.mainTexture;
                if (call.tex == null && HasLines(call.kind, call.layer))
                {
                    art = Thicker(art);   // bolder lashes and brows (FaceInk.cs)
                }
                else if (call.tex == null && IsIris(call.kind, call.layer))
                {
                    art = IrisShaded(art);   // the lid's shadow on the iris (FaceInk.cs)
                }
                stack.Add(new Stacked { tex = art, mask = mask, colour = colour, colourTwo = two, mode = mode, cut = call.cut, mouth = OnMouthPatch(call.kind), under = FadesUnder(call.kind, call.layer), call = i, shift = call.shift, spread = SpreadOf(call.kind), tune = call.tune });
            }
            Vector4 mouthMap = MouthMap(mouth == patch.mouthLow ? MouthRaisePig : MouthRaise);
#if AUTOTEST
            if (!StackLogged)
            {
                StackLogged = true;
                System.Text.StringBuilder sb = new System.Text.StringBuilder(Tag + "stacked face, " + calls.Count + " calls, " + stack.Count + " stacked, mouth map " + mouthMap + ":");
                foreach (LayerCall call in calls)
                {
                    Material cm = call.g != null ? call.g.MatSouth : null;
                    sb.Append("\n  call " + call.kind + "/" + call.layer + " cut " + call.cut + " mat " + (cm != null ? cm.name + " shader " + (cm.shader != null ? cm.shader.name : "null") + " mode " + ModeOf(cm.shader) + " tex " + (cm.mainTexture != null ? cm.mainTexture.name + " " + cm.mainTexture.GetType().Name + " " + TexSize(cm.mainTexture) : "null") : "null") + " dummy " + IsDummy(call.g));
                }
                for (int i = 0; i < stack.Count; i++)
                {
                    Stacked l = stack[i];
                    sb.Append("\n  layer " + i + " mode " + l.mode + " cut " + l.cut + " mouth " + l.mouth + " tex " + (l.tex != null ? l.tex.name + " " + TexSize(l.tex) : "null") + " mask " + (l.mask != null ? l.mask.name + " " + TexSize(l.mask) : "null") + " colour " + l.colour + " two " + l.colourTwo);
                }
                Log.Message(sb.ToString());
            }
#endif
            Matrix4x4 local = Matrix4x4.Translate(patch.centre) * Matrix4x4.Scale(new Vector3(1.003f, 1.003f, 1.003f)) * Matrix4x4.Translate(-patch.centre);   // as DrawLayer
            // In order: runs of up to StackSize layers a draw, and between them any layer that must be drawn on its own.
            int from = 0;
            for (int i = 0; i <= stack.Count; i++)
            {
                bool solo = i < stack.Count && Solo(stack[i]);
                if (i < stack.Count && !solo && i - from < StackSize)
                {
                    continue;
                }
                if (i > from)
                {
                    Material mat = StackedMaterial(from, i - from, place, mouthMap);
                    MaterialPropertyBlock block = BlockFor(patch, patch.smooth, 0);
                    SetStackShifts(block, from, i - from);
                    Api.SubmitFigureMesh(patch.face, mat, placed * local, block, FigureMeshFlags.NoCull, 0, Flash);
                    place++;
                }
                if (solo)
                {
                    LayerCall call = calls[stack[i].call];
                    DrawLayer(call.g, call.kind, call.layer, call.cut, call.shift, call.tune, patch, mouth, placed, ref place, call.tex);
                    from = i + 1;
                }
                else
                {
                    from = i;
                }
            }
        }

        // A layer drawn on its own, not stacked: one whose texture is a render texture (the lid cover, which Facial
        // Animation paints from the sprite head), as only an atlas tile's place is sure to reach the stacked slots' _ST.
        // And a CutoutComplex one (a second colour), which the stacked material has no room for.
        private static bool Solo(Stacked l)
        {
            return l.tex is RenderTexture || l.mask is RenderTexture || l.mode == ModeComplex;
        }

        // The mouth's texture places from the face's, as Zoomed makes the mouth's: scale in xy, offset in zw.
        private static Vector4 MouthMap(float raise)
        {
            Vector2 shift = new Vector2(0f, raise);
            float zoom = MouthZoom;
            Vector2 offset = MouthCentre - (MouthCentre + shift) / zoom;
            return new Vector4(1f / zoom, 1f / zoom, offset.x, offset.y);
        }

        private static long Mix(long h, long v)
        {
            return (h ^ v) * 0x100000001B3L + (h >> 29);
        }

        private static long ColourKey(Color c)
        {
            return ((Color32)c).r | ((long)((Color32)c).g << 8) | ((long)((Color32)c).b << 16) | ((long)((Color32)c).a << 24);
        }

        // The material for stack[from .. from + count), drawn place-th in the face (its queue): made once for each such mix.
        private static Material StackedMaterial(int from, int count, int place, Vector4 mouthMap)
        {
            int chunk = Mathf.Clamp(place, 0, MaxLayers - 1);
            long key = Mix(Mix(unchecked((long)0xcbf29ce484222325UL), chunk), mouthMap.GetHashCode());
            for (int i = from; i < from + count; i++)
            {
                Stacked l = stack[i];
                key = Mix(key, System.Runtime.CompilerServices.RuntimeHelpers.GetHashCode(l.tex));
                key = Mix(key, l.mask != null ? System.Runtime.CompilerServices.RuntimeHelpers.GetHashCode(l.mask) : 0);
                key = Mix(key, ColourKey(l.colour));
                key = Mix(key, ColourKey(l.colourTwo));
                key = Mix(key, l.mode * 32 + l.cut * 4 + (l.mouth ? 1 : 0) + (l.under ? 2 : 0));
            }
            key = Mix(key, count);
            Material m;
            if (stacked.TryGetValue(key, out m) && m != null)
            {
                return m;
            }
            if (stacked.Count >= StackedMost)
            {
                foreach (Material old in stacked.Values)
                {
                    if (old != null)
                    {
                        UnityEngine.Object.Destroy(old);
                    }
                }
                stacked.Clear();
            }
            if (stackT == null)
            {
                stackT = new int[8];
                stackM = new int[8];
                stackC = new int[8];
                for (int i = 0; i < 8; i++)
                {
                    stackT[i] = Shader.PropertyToID("_T" + i);
                    stackM[i] = Shader.PropertyToID("_M" + i);
                    stackC[i] = Shader.PropertyToID("_C" + i);
                }
            }
            m = new Material(stackShader);
            m.name = "MarusFace_stack_" + chunk;
            m.renderQueue = LayerQueue + chunk;   // in the stack's order, as the layers were
            m.SetVector(mouthMapId, mouthMap);
            // Each layer's mode, eye cut, whether it is on the mouth's places and whether it fades under, one number each (0: not
        // in use).
            Vector4[] q = { Vector4.zero, Vector4.zero };
            for (int i = 0; i < count; i++)
            {
                Stacked l = stack[from + i];
                m.SetTexture(stackT[i], l.tex);
                m.SetTexture(stackM[i], l.mask != null ? l.mask : BaseContent.WhiteTex);
                m.SetColor(stackC[i], l.colour);
                q[i / 4][i % 4] = 1 + l.mode + 8 * l.cut + (l.mouth ? 32 : 0) + (l.under ? 64 : 0);
            }
            m.SetVector(stackQ[0], q[0]);
            m.SetVector(stackQ[1], q[1]);
            stacked[key] = m;
            return m;
        }

        // One layer on the patch, with the halves in cut (CutLeft, CutRight) left out.
#if AUTOTEST
        // The perf test (AutoTest.Perf): how often a pawn's face, as drawn, differs from its last frame's (its layers'
        // materials, textures, colours, cuts and modes), to see how often a face baked into a texture would be baked again.
        private static int perfSig;
        internal static long PerfFaces, PerfFaceChanges, PerfLayers;
        private static int perfLayers;
        private static readonly Dictionary<int, int> perfLast = new Dictionary<int, int>();

        // Facial Animation's own state for the pawn, as the autotest reports it: its job, mood, pain, the thoughts it goes by
        // and the animations it has picked, by reflection (FacialAnimationControllerComp).
        internal static string FaState(Pawn pawn)
        {
            try
            {
                ThingComp comp = ((ThingWithComps)pawn).AllComps.FirstOrDefault(c => c.GetType().Name == "FacialAnimationControllerComp");
                if (comp == null)
                {
                    return "no Facial Animation controller";
                }
                object param = AccessTools.Field(comp.GetType(), "animationParam").GetValue(comp);
                Type pt = param.GetType();
                string job = (string)AccessTools.Field(pt, "currentJobName").GetValue(param);
                float mood = (float)AccessTools.Field(pt, "currentMood").GetValue(param);
                float pain = (float)AccessTools.Field(pt, "currentPain").GetValue(param);
                List<Thought> thoughts = (List<Thought>)AccessTools.Field(pt, "currentThoughts").GetValue(param);
                List<string> names = new List<string>();
                foreach (object anim in (System.Collections.IEnumerable)AccessTools.Field(comp.GetType(), "currentJobAnimationList").GetValue(comp))
                {
                    Def def = (Def)AccessTools.Field(anim.GetType(), "animationDef").GetValue(anim);
                    names.Add(def.defName);
                }
                int temporary = ((System.Collections.ICollection)AccessTools.Field(comp.GetType(), "forcedTemporaryAnimationList").GetValue(comp)).Count;
                List<string> shapes = new List<string>();
                foreach (ThingComp c in ((ThingWithComps)pawn).AllComps)
                {
                    FieldInfo shape = c.GetType().Name.EndsWith("ControllerComp") ? AccessTools.Field(c.GetType(), "Shape") : null;
                    if (shape != null)
                    {
                        object v = shape.GetValue(c);
                        shapes.Add(c.GetType().Name.Replace("ControllerComp", "") + "=" + (v is Def d ? d.defName : "null"));
                    }
                }
                return "job " + job + ", mood " + mood.ToString("F2") + ", pain " + pain.ToString("F2") + ", thoughts " + (thoughts == null ? "none" : string.Join("/", thoughts.Select(t => t.def.defName).Distinct()))
                    + ", animations " + string.Join("/", names) + (temporary > 0 ? ", " + temporary + " forced" : "") + ", shapes " + string.Join(" ", shapes)
                    + ", " + MasterReport(pawn);
            }
            catch (Exception e)
            {
                return "Facial Animation's state unreadable: " + e.Message;
            }
        }

        // Whether the face found Facial Animation's master node (whose UpdateAnimation moves the face on each tick), and
        // whether that node kept its controller (Facial Animation drops it for a pawn it won't animate).
        private static string MasterReport(Pawn pawn)
        {
            Face f;
            if (!faces.TryGetValue(pawn.thingIDNumber, out f))
            {
                return "face not read yet";
            }
            if (f.master == null)
            {
                return "no master node found (of " + f.parts.Count + " parts)";
            }
            object controller = AccessTools.Field(f.master.GetType(), "controller")?.GetValue(f.master);
            return "master node " + f.master.GetType().Name + ", controller " + (controller != null ? "kept" : "dropped") + ", last updated tick " + f.tick;
        }

        // Plays these Facial Animation animations on the pawn from startTick, as its face editor previews them.
        internal static bool FaPlay(Pawn pawn, int startTick, params string[] defNames)
        {
            Type t = GenTypes.GetTypeInAnyAssembly("FacialAnimation.FacialAnimationControllerComp");
            MethodInfo play = t != null ? AccessTools.Method(t, "PlayTemporaryAnimation", new[] { typeof(Pawn), typeof(int), typeof(string[]) }) : null;
            return play != null && (bool)play.Invoke(null, new object[] { pawn, startTick, defNames });
        }

        // Every Facial Animation animation loaded (its own and Experimentals'), by defName.
        internal static List<string> FaAnimations()
        {
            Type t = GenTypes.GetTypeInAnyAssembly("FacialAnimation.FaceAnimationDef");
            if (t == null)
            {
                return new List<string>();
            }
            Type db = typeof(DefDatabase<>).MakeGenericType(t);
            System.Collections.IEnumerable all = (System.Collections.IEnumerable)db.GetProperty("AllDefsListForReading").GetValue(null);
            List<string> names = new List<string>();
            foreach (object d in all)
            {
                names.Add(((Def)d).defName);
            }
            return names;
        }

        private static void PerfFaceDone(Pawn pawn)
        {
            int last;
            PerfFaces++;
            PerfLayers += perfLayers;
            if (!perfLast.TryGetValue(pawn.thingIDNumber, out last) || last != perfSig)
            {
                PerfFaceChanges++;
            }
            perfLast[pawn.thingIDNumber] = perfSig;
            perfSig = 17;
            perfLayers = 0;
        }
#endif

        // Red eyes from smokeleaf: the eye whites (the lid's Bottom layer, under the iris) tinted toward StonedWhite while
        // the pawn is high (its SmokeleafHigh hediff), all of it from StonedFull severity down (a joint gives 0.5, falling by
        // 1 a day) and fading out below it, so over the last few hours of the high. White when not.
        private static Color WhiteTintOf(Pawn pawn)
        {
            if (stonedDef == null)
            {
                stonedDef = DefDatabase<HediffDef>.GetNamedSilentFail("SmokeleafHigh");
                if (stonedDef == null)
                {
                    return Color.white;
                }
            }
            Hediff high = pawn.health != null ? pawn.health.hediffSet.GetFirstHediffOfDef(stonedDef) : null;
            if (high == null)
            {
                return Color.white;
            }
            // In eighths, as each tint makes its own stacked face material (StackedMaterial keys them by colour).
            float share = Mathf.Ceil(Mathf.Clamp01(high.Severity / StonedFull) * StonedSteps) / StonedSteps;
            return Color.Lerp(Color.white, StonedWhite, share);
        }

        private static HediffDef stonedDef;
        private static Color whiteTint = Color.white;   // the eye whites' tint for the face being drawn (Draw)
        private static readonly Color StonedWhite = new Color(1f, 0.74f, 0.74f);   // a slight red, times the whites' own colour
        private const float StonedSteps = 8f;
        private const float StonedFull = 0.15f;   // SmokeleafHigh severity from which the tint is whole (about 3.6 game hours left)

        private static void DrawLayer(Graphic g, string kind, string layer, int cut, Vector2 shift, Vector3 tune, Patch patch, Mesh mouth, Matrix4x4 placed, ref int place, Texture over = null)
        {
            Material gm = g != null ? g.MatSouth : null;
            if (gm == null || gm.mainTexture == null || IsDummy(g) || cut == CutBoth)
            {
                return;   // an empty layer
            }
            int mode = ModeOf(gm.shader);
#if AUTOTEST
            perfSig = perfSig * 31 + System.Runtime.CompilerServices.RuntimeHelpers.GetHashCode(gm);
            perfSig = perfSig * 31 + System.Runtime.CompilerServices.RuntimeHelpers.GetHashCode(gm.mainTexture);
            perfSig = perfSig * 31 + gm.color.GetHashCode() + 7 * cut + 101 * mode + (kind == "MouthControllerComp" && mouth != patch.mouth ? 13 : 0);
            perfLayers++;
#endif
            if (mode < 0 && patch.bones != null)
            {
                mode = ModeTransparent;   // posed on the graphics card: a shader that doesn't pose it would draw it at rest
            }
            if (kind == "LidControllerComp" && layer == "Cover" && mode == ModeSkinOverlay)
            {
                mode = ModeLidCover;   // only the cover's shape: its art is the sprite head's painted shading
            }
            if (mode == ModeLidCover && NoLidCover)
            {
                return;   // (a test)
            }
            if (kind == "SkinControllerComp" && mode != ModeTransparent)
            {
                return;   // the whole sprite skin, outline and all: the model's head is the skin
            }
            // Every layer just off the head: they write no depth and their queues set their order, so none needs
            // to stand further out than the one under it. Growing each one more pushed the top layers out through
            // hair laid close on the head (HairBuilder keeps it ClearBU off), showing as a pale band under the
            // hair. No depth write also means IsoRim's light pass over the head still darkens them at night.
            float grow = 1.003f;
            Matrix4x4 local = Matrix4x4.Translate(patch.centre)
                * Matrix4x4.Scale(new Vector3(grow, grow, grow))
                * Matrix4x4.Translate(-patch.centre);
            Material mat = mode >= 0 ? LitFor(gm, mode, place, shift, SpreadOf(kind), tune) : gm;   // a shader not known here: Facial Animation's own, unlit
            if (mode >= 0)
            {
                mat.color = OverlayColour(kind, layer, mode, mat.color);
            }
            if (mode >= 0 && kind == "MouthControllerComp")
            {
                mat.mainTexture = MouthTexture(g, gm.mainTexture, layer);   // a soft mouth inked (FaceRestyle.cs)
            }
            if (mode >= 0 && over == null && HasLines(kind, layer))
            {
                mat.mainTexture = Thicker(mat.mainTexture);   // bolder lashes and brows (FaceInk.cs)
            }
            else if (mode >= 0 && over == null && IsIris(kind, layer))
            {
                mat.mainTexture = IrisShaded(mat.mainTexture);   // the lid's shadow on the iris (FaceInk.cs)
            }
            if (mode >= 0 && over != null)
            {
                mat.mainTexture = over;   // an overlay with its eye and mouth areas cut out, or one of them alone (FaceAreas.cs)
            }
            if (mode >= 0 && kind == "LidControllerComp" && layer == "Bottom")
            {
                mat.color *= whiteTint;   // (LitFor copies the colour afresh each draw)
            }
            MaterialPropertyBlock block = mode >= 0 ? BlockFor(patch, patch.smooth, cut | (FadesUnder(kind, layer) ? CutUnder : 0)) : null;
            SetShift(block, shift, SpreadOf(kind), tune);
            Api.SubmitFigureMesh(OnMouthPatch(kind) ? mouth : patch.face, mat, placed * local, block,
                FigureMeshFlags.NoCull, 0, mode >= 0 ? Flash : 0f);
            place++;
        }

        // ---- An eye glow: the iris drawn again in the glow shader, added on after the light pass, in a colour of its own
        // (WalkFigures.EyeGlowOf: Maru Race's eyes while it readies for a hunt). Its own material per iris texture, as
        // LitFor's are kept by place for the layer's own drawing.
        private static readonly Dictionary<Material, Material> eyeGlows = new Dictionary<Material, Material>();

        private static void DrawEyeGlow(Graphic g, string kind, int cut, Vector2 shift, Vector3 tune, Patch patch, Matrix4x4 placed, Color colour)
        {
            Material gm = g != null ? g.MatSouth : null;
            if (gm == null || gm.mainTexture == null || IsDummy(g) || glowShader == null)
            {
                return;
            }
            Material m;
            if (!eyeGlows.TryGetValue(gm, out m))
            {
                if (eyeGlows.Count > 256)
                {
                    eyeGlows.Clear();
                }
                m = new Material(glowShader);
                m.name = "MarusFace_EyeGlow_" + gm.name;
                m.SetFloat(faceModeId, ModeGlow);
                eyeGlows[gm] = m;
            }
            m.mainTexture = gm.mainTexture;
            m.color = colour;
            float grow = 1.004f;
            Matrix4x4 local = Matrix4x4.Translate(patch.centre) * Matrix4x4.Scale(new Vector3(grow, grow, grow)) * Matrix4x4.Translate(-patch.centre);
            MaterialPropertyBlock block = BlockFor(patch, patch.smooth, cut);
            SetShift(block, shift, SpreadOf(kind), tune);
            Api.SubmitFigureMesh(patch.face, m, placed * local, block, FigureMeshFlags.NoCull, 0, 0f);
        }

        // ---- A wound on the eye itself. Unlike the other wounds it is laid on the face patch by texture place, not on the
        // skin, and cut to the eye's own shape: Facial Animation's white and iris as they are this frame. Under the lid
        // layers, as some lid covers' openings run out to their edge, so the covers alone wouldn't stop it at the eye.

        public struct EyeWound
        {
            public Vector4 frame;   // its middle (texture places on the face), then its way across over its span (cos, sin)
            public Vector4 cell;    // its square on the wound sheet: place and size
            public Color colour;    // times the sheet; as a Decal's, alpha under 1 makes it a scar, this the skin colour
            public Vector4 ramp;    // its recolouring cell (make_prosthetic_decals.py's RAMPS), used in place of cell on a measured
                                    // iris: the iris's own art redrawn in its colours; zero for none
            public bool fitIris;    // a prosthetic eye's iris: laid on Facial Animation's iris on that half (frame.x), at its size,
                                    // cut to it and moved with its gaze (IrisOn); else as frame has it, cut to the white
        }

        private const int ModeEyeWound = 7;
        private static readonly int woundAtId = Shader.PropertyToID("_WoundAt");
        private static readonly int woundCellId = Shader.PropertyToID("_WoundCell");
        private static readonly int recolourId = Shader.PropertyToID("_Recolour");
        private static readonly int maskTwoId = Shader.PropertyToID("_MaskTwo");
        private static readonly Dictionary<WoundKey, Material> woundMaterials = new Dictionary<WoundKey, Material>();

        // A layer's texture, or null for an empty one.
        private static Texture LayerTexture(Graphic g)
        {
            return g != null && !IsDummy(g) && g.MatSouth != null ? g.MatSouth.mainTexture : null;
        }

        // The wounds, one layer each. Each white and iris has its own material, as a material is read when it is drawn, not
        // when it is asked for, and pawns' eyes differ. With neither texture there is no eye to put them on.
        private static void DrawEyeWounds(EyeWound[] wounds, Texture iris, Texture white, int cut, Patch patch, Matrix4x4 placed, ref int place)
        {
            if ((iris == null && white == null) || Wounds.Sheet == null)
            {
                return;
            }
            float grow = 1.003f;   // as DrawLayer
            Matrix4x4 local = Matrix4x4.Translate(patch.centre)
                * Matrix4x4.Scale(new Vector3(grow, grow, grow))
                * Matrix4x4.Translate(-patch.centre);
            Matrix4x4 drawn = placed * local;
            for (int i = 0; i < wounds.Length; i++)
            {
                // Its own material, its square and colour set on it, with the face layers' own block (BlockFor), as their
                // draws are known to reach the shader.
                EyeWound w = wounds[i];
                Texture shape = white ?? iris;
                Vector2 shift = Vector2.zero;
                Iris fitted;
                EyeLayer layer;
                bool recolour = false;
                if (w.fitIris)
                {
                    shape = iris ?? white;   // unmeasured: cut to the iris all the same, as the art fills its square
                }
                if (w.fitIris && IrisOn(w.frame.x, out fitted, out layer))
                {
                    // The art's iris (IrisArtShare of its square across) at Facial Animation's iris's size and place.
                    w.frame = new Vector4(fitted.middle.x, fitted.middle.y, IrisArtShare / fitted.radius, 0f);
                    shape = layer.tex;
                    shift = layer.shift;
                    if (w.ramp.z > 0f)
                    {
                        w.cell = w.ramp;
                        recolour = true;
                    }
                }
                if (!recolour && w.cell.z <= 0f)
                {
                    continue;   // a recolouring only (age's haze), and the iris not measured
                }
                WoundKey key = new WoundKey { iris = shape, white = null, place = place, frame = w.frame, cell = w.cell, colour = w.colour, recolour = recolour };
                Material m;
                if (!woundMaterials.TryGetValue(key, out m))
                {
                    m = new Material(layerShader);
                    m.name = "MarusFace_eye_wound_" + place;
                    m.mainTexture = Wounds.Sheet;
                    m.color = w.colour;
                    m.SetFloat(faceModeId, ModeEyeWound);
                    m.SetVector(woundAtId, w.frame);
                    m.SetVector(woundCellId, w.cell);
                    m.SetFloat(recolourId, recolour ? 1f : 0f);
                    // The eye's shape: its white, which covers the whole opening, iris and all, else the iris. In the first mask
                    // slot, which the other face layers use too: a texture set on the second (_MaskTwo) read as clear in the game.
                    m.SetTexture(ShaderPropertyIDs.MaskTex, shape ?? BaseContent.ClearTex);
                    m.SetTexture(maskTwoId, BaseContent.ClearTex);
                    m.renderQueue = LayerQueue + place;
                    woundMaterials[key] = m;
                }
                MaterialPropertyBlock block = BlockFor(patch, patch.smooth, cut);
                SetShift(block, shift, SpreadOf("EyeballControllerComp"), drawEyeTune);   // on the eye, so moved out and tuned with it
                Api.SubmitFigureMesh(patch.face, m, drawn, block, FigureMeshFlags.NoCull);
                place++;
            }
        }

        // An eye wound's material, by everything set on it.
        private struct WoundKey : IEquatable<WoundKey>
        {
            public Texture iris, white;
            public int place;
            public Vector4 frame, cell;
            public Color colour;
            public bool recolour;

            public bool Equals(WoundKey o)
            {
                return iris == o.iris && white == o.white && place == o.place && frame == o.frame && cell == o.cell && colour == o.colour && recolour == o.recolour;
            }

            public override bool Equals(object o)
            {
                return o is WoundKey && Equals((WoundKey)o);
            }

            public override int GetHashCode()
            {
                int h = place;
                h = h * 31 + (iris != null ? iris.GetHashCode() : 0);
                h = h * 31 + (white != null ? white.GetHashCode() : 0);
                return h * 31 + frame.GetHashCode() * 7 + cell.GetHashCode() * 3 + colour.GetHashCode();
            }
        }

        // How red the game's damage flash draws the face being drawn now, 0 .. 1 in sixteenths (HitFlash.Of): set by the
        // figure's draw (WalkFigures.DrawDressed) for its face layers, ridges and flat beard, and put back to 0 after.
        public static float Flash;
        private const int FlashSteps = 16;   // the flash in sixteenths, as IsoRim rounds it: one block each
        private static readonly int flashId = Shader.PropertyToID("_IsoFlash");
        private static readonly int faceSetId = Shader.PropertyToID("_MarusFaceSet");

        // Whether the face shaders read the art sharper (the sharpFaceArt mod option, "Sharper face art"; MarusFace.frag.glsl's
        // FaceArt: a sharper mip, and the edges re-sharpened when magnified), as a global value: the face materials' blocks
        // are cached, and a global takes a change of the option at once. 0 reads the art as before.
        internal static bool SharpFaceArt { get { return SettingsMod.Settings == null || SettingsMod.Settings.sharpFaceArt; } }

        // The face shaders' options, packed in one global (_MarusFaceSet; the shaders' FaceSetBits, keep in step), as the
        // stacked shader's uniforms are full: bit 0 the sharper art, bits 1-8 the face's shadow depth in hundredths
        // (SkinnedFigure.FaceShadowDepth), bits 9-15 the skin's faceting in hundredths (SkinnedFigure.FacetSkin), bits 16-23
        // the shadow's warmth (a saturation) in hundredths (SkinnedFigure.FaceShadowWarmth). Exact in a float (under 2^24: the float is full).
        internal static void SetFaceGlobals()
        {
            int depth = Mathf.Clamp(Mathf.RoundToInt(SkinnedFigure.FaceShadowDepth * 100f), 0, 255);
            int facet = Mathf.Clamp(Mathf.RoundToInt(SkinnedFigure.FacetSkin * 100f), 0, 127);
            int warmth = Mathf.Clamp(Mathf.RoundToInt(SkinnedFigure.FaceShadowWarmth * 100f), 0, 255);
            Shader.SetGlobalFloat(faceSetId, (SharpFaceArt ? 1 : 0) + (depth << 1) + (facet << 9) + (warmth << 16));
        }

        // ShadowShade at the shadow's warmth (FaceShadowWarmth, a saturation; the shaders' WarmTint, keep in step): its red
        // kept, green that share under it, blue in ShadowShade's proportion to green (a little less), so 0 is a plain grey.
        internal static Color WarmShadowShade()
        {
            float s = SkinnedFigure.FaceShadowWarmth;
            float r = ShadowShade.x;
            float blueShare = (1f - ShadowShade.z / r) / (1f - ShadowShade.y / r);
            return new Color(r, Mathf.Max(0f, r * (1f - s)), Mathf.Max(0f, r * (1f - s * blueShare)), 1f);
        }

        // The per-draw settings: smooth shading (the skinned chibi), the halves left out and the hit flash (Flash, which
        // MarusFace.frag.glsl leaves off the wounds that share these blocks). Null for none of them.
        private static readonly MaterialPropertyBlock[] blocks = new MaterialPropertyBlock[16 * (FlashSteps + 1)];
        // The same for a patch posed on the graphics card: a block of the patch's own, with the pawn's bones too (set again
        // when they have changed); a patch posed on the CPU takes the shared ones.
        internal static MaterialPropertyBlock BlockFor(Patch patch, bool smooth, int cut)
        {
            if (patch == null || patch.bones == null)
            {
                return BlockFor(smooth, cut);
            }
            int step = Mathf.RoundToInt(Flash * FlashSteps);
            int i = (smooth ? 8 : 0) + cut + 16 * step;   // cut: the halves left out, and CutUnder
            if (patch.blocks == null)
            {
                patch.blocks = new MaterialPropertyBlock[blocks.Length];
                patch.blocksAt = new int[blocks.Length];
            }
            MaterialPropertyBlock b = patch.blocks[i];
            if (b == null)
            {
                b = new MaterialPropertyBlock();
                if (smooth)
                {
                    b.SetFloat("_Smooth", 1f);
                    b.SetFloat("_ShadeBands", SkinnedFigure.ShadeBands);
                }
                b.SetFloat("_EyeCut", cut);
                b.SetFloat(flashId, step / (float)FlashSteps);
                patch.blocks[i] = b;
                patch.blocksAt[i] = patch.bonesAt - 1;
            }
            if (patch.blocksAt[i] != patch.bonesAt)
            {
                b.SetVectorArray(bonesId, patch.bones);
                patch.blocksAt[i] = patch.bonesAt;
            }
            return b;
        }

        internal static MaterialPropertyBlock BlockFor(bool smooth, int cut)
        {
            int step = Mathf.RoundToInt(Flash * FlashSteps);
            int i = (smooth ? 8 : 0) + cut + 16 * step;   // cut: the halves left out, and CutUnder
            if (blocks[i] == null)
            {
                MaterialPropertyBlock b = new MaterialPropertyBlock();
                if (smooth)
                {
                    b.SetFloat("_Smooth", 1f);
                    b.SetFloat("_ShadeBands", SkinnedFigure.ShadeBands);
                }
                b.SetFloat("_EyeCut", cut);
                b.SetFloat(flashId, step / (float)FlashSteps);
                blocks[i] = b;
            }
            return blocks[i];
        }

        // The matrix a figure is drawn by, in true space (Api.SubmitFigureMesh squashes it): its position (cells), its yaw
        // (degrees about the vertical) and size.
        internal static Matrix4x4 PlacedAt(Vector3 position, float yaw, float size)
        {
            return Matrix4x4.TRS(position, Quaternion.AngleAxis(yaw, Vector3.up), new Vector3(size, size, size));
        }

        // ---- A beard laid flat on the patch (SkinnedFigure.DrawFlatBeard). Its texture is in the face's own layout
        // (HairBuilder.FlatFace), so no Facial Animation is needed: the patch is the chibi's own. It is drawn over the face
        // layers (under them, the mouth showed through the moustache; the stacked layers are one draw, so it can't go just
        // over the mouth alone) and the ridges, under the wounds (Wounds.Queue, 2999), cut out as a plain layer is (mode 1),
        // and tinted by the hair colour.
        private const int FlatQueue = 2998;
        // The gene's facial ridges go over the face layers, as the lid cover is skin-coloured and reaches past the eyes, and
        // would hide them and change with each blink; under the flat beard.
        private const int RidgeQueue = 2997;
        private static Shader flatShader;
        private static bool flatTried;

        // The facial ridges' material for one design's texture, as a flat beard's but under it.
        public static Material RidgeMaterial(Texture2D texture)
        {
            Material m = FlatMaterial(texture);
            if (m != null)
            {
                m.name = "MarusFace_ridges";
                m.renderQueue = RidgeQueue;
            }
            return m;
        }

        // The hair's shadow on the face (SkinnedFigure.DrawHairShadow, HairShadow.cs): over the face layers, as the shadow
        // falls on the eyes too, and under the ridges and the flat beard.
        private const int ShadowQueue = 2996;
        private const int ModeHairShadow = 8;
        // The shadow's shade: what is under it times this (warmer and rosier than a plain darkening, as drawn faces shade),
        // multiplied in by the MarusFaceShadow def, so the brows and lashes under it stay dark (drawn see-through in a skin
        // colour, as at first, it painted them over in the rosy skin tone). MarusFace*.frag.glsl's CelTone is the same.
        internal static Vector3 ShadowShade = new Vector3(0.82f, 0.72f, 0.73f);
        // The light: the way to the camera turned up by this much (added to its up part, in the head's own frame), so the
        // band shows under the hair's edge from wherever it is seen.
        internal static float ShadowLift = 0.6f;
        // Steps the shader takes toward the light, and how far it looks (cells): the furthest the hair can stand off the
        // skin and still throw a shadow.
        internal static float ShadowSteps = 12f, ShadowReach = 0.16f;
        // Cells: depth slack when testing whether a step is inside the hair (a step between the hair's front and back,
        // grown this much each way; the hair's shell is thin and the steps are coarse).
        internal static float ShadowSlack = 0.01f;
        private static readonly int shadowMapId = Shader.PropertyToID("_WoundAt"), shadowRayId = Shader.PropertyToID("_WoundCell");

        // The hair shadow's material for its depth picture (HairShadow.cs), drawn by mode 8 with the MarusFaceShadow def,
        // which multiplies; null if it is missing (said once).
        private static Shader shadowShader;
        private static bool shadowTried;
        public static Material ShadowMaterial(Texture2D texture)
        {
            if (!shadowTried)
            {
                shadowTried = true;
                shadowShader = DefDatabase<ShaderDef>.GetNamedSilentFail("MarusFaceShadow")?.Shader;
                if (shadowShader == null)
                {
                    Log.Warning(Tag + "the MarusFaceShadow shader is missing, so the hair's shadow on the face is not drawn.");
                }
            }
            Material m = shadowShader != null ? new Material(shadowShader) : null;
            if (m != null)
            {
                m.mainTexture = texture;
                m.color = Color.white;
                m.name = "MarusFace_hair_shadow";
                m.renderQueue = ShadowQueue;
                m.SetFloat(faceModeId, ModeHairShadow);
            }
            return m;
        }

        // Draws the hair's shadow on this frame's patch, multiplying what is under it by ShadowShade (at the shadow's warmth). map: the depth picture's texture
        // places per cell across and up, and its depths' low end and step (HairShadow.cs).
        public static void DrawShadow(Patch patch, Material mat, Color skin, Vector3 position, float yaw, float size, Vector4 map)
        {
            if (patch == null || mat == null || !Api.ViewReady)
            {
                return;
            }
            Color tint = WarmShadowShade();
            float grow = 1.003f;
            Matrix4x4 local = Matrix4x4.Translate(patch.centre)
                * Matrix4x4.Scale(new Vector3(grow, grow, grow))
                * Matrix4x4.Translate(-patch.centre);
            MaterialPropertyBlock block = new MaterialPropertyBlock();
            block.SetColor("_Color", tint);
            block.SetVector(shadowMapId, map);
            if (!shadowRayRead)
            {
                // Development: launch settings to tune it without a build (read once).
                shadowRayRead = true;
                shadowRay = new Vector4(EnvFloat("M3AT_SHADOW_LIFT", ShadowLift), EnvFloat("M3AT_SHADOW_STEPS", ShadowSteps),
                    EnvFloat("M3AT_SHADOW_REACH", ShadowReach), EnvFloat("M3AT_SHADOW_SLACK", ShadowSlack));
            }
            block.SetVector(shadowRayId, shadowRay);
            AddBones(block, patch);
            SetNoShift(block);
            if (patch.smooth)
            {
                block.SetFloat("_Smooth", 1f);
                block.SetFloat("_ShadeBands", SkinnedFigure.ShadeBands);
            }
            Api.SubmitFigureMesh(patch.face, mat, PlacedAt(position, yaw, size) * local, block, FigureMeshFlags.NoCull, 0, Flash);
        }

        private static bool shadowRayRead;
        private static Vector4 shadowRay;

        // Development: a launch setting's number, else the default.
        private static float EnvFloat(string name, float fallback)
        {
            string v = LaunchEnv.Get(name);
            float f;
            return v != null && float.TryParse(v, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out f) ? f : fallback;
        }

        // The face patch's texture places as its mesh has them (moved by FaceRaise), for a texture laid out on the patch.
        internal static List<Vector2> PatchPlaces(Vector2[] uvs)
        {
            return Tuned(new List<Vector2>(uvs));
        }

        // A flat beard's material for its texture; null if the MarusFaceLayer shader is missing (said once).
        public static Material FlatMaterial(Texture2D texture)
        {
            if (!flatTried)
            {
                flatTried = true;
                flatShader = DefDatabase<ShaderDef>.GetNamedSilentFail("MarusFaceLayer")?.Shader;
                if (flatShader == null)
                {
                    Log.Warning(Tag + "the MarusFaceLayer shader is missing, so beards and facial ridges are not drawn flat on the chibi.");
                }
            }
            if (flatShader == null)
            {
                return null;
            }
            Material m = new Material(flatShader);
            m.name = "MarusFace_flat_beard";
            m.mainTexture = texture;
            m.color = Color.white;
            m.renderQueue = FlatQueue;
            m.SetFloat(faceModeId, ModeCutoutSkin);
            return m;
        }

        // Draws a flat beard on this frame's patch, placed as Draw places the face. Its colour is the tint, multiplied into the
        // texture by the shader. under: faded where the patch turns under (the shader's UnderFrom), for the beard, whose art
        // drawn to the jaw line is otherwise smeared over the chin's underside; not the ridges.
        // two: _ColorTwo for this draw (the cel-shaded skin's blush strength in r, FaceShading.cs); null leaves it.
        public static void DrawFlat(Patch patch, Material mat, Color tint, Vector3 position, float yaw, float size, bool under = false, Color? two = null)
        {
            if (patch == null || mat == null || !Api.ViewReady)
            {
                return;
            }
            SetFaceGlobals();
            // Grown as the layers are (DrawLayer), so it stands just off the patch.
            float grow = 1.003f;
            Matrix4x4 local = Matrix4x4.Translate(patch.centre)
                * Matrix4x4.Scale(new Vector3(grow, grow, grow))
                * Matrix4x4.Translate(-patch.centre);
            // A block of its own, as the tint differs from pawn to pawn.
            MaterialPropertyBlock block = new MaterialPropertyBlock();
            block.SetColor("_Color", tint);
            if (two.HasValue)
            {
                block.SetColor("_ColorTwo", two.Value);
            }
            AddBones(block, patch);
            SetNoShift(block);
            if (under)
            {
                block.SetFloat("_EyeCut", CutUnder);
            }
            if (patch.smooth)
            {
                block.SetFloat("_Smooth", 1f);
                block.SetFloat("_ShadeBands", SkinnedFigure.ShadeBands);
            }
            Api.SubmitFigureMesh(patch.face, mat, PlacedAt(position, yaw, size) * local, block, FigureMeshFlags.NoCull, 0, Flash);
        }

        // The halves of the face whose eye part is missing (not a prosthetic: that replaces the part). The eyes are
        // found as Facial Animation finds them, by their labels for the pawn's race (FaceAdjustmentDef).
        // True if Facial Animation's setting swaps the eyes; false without it.
        public static bool EyesSwapped()
        {
            object settings = settingsField != null ? settingsField.GetValue(null) : null;
            return settings != null && switchEyesField != null && (bool)switchEyesField.GetValue(settings);
        }

        private static int MissingEyes(Pawn pawn)
        {
            if (rightEyeMethod == null || leftEyeMethod == null || pawn.health == null)
            {
                return 0;
            }
            string[] labels = EyeLabels(pawn.def);
            bool swap = EyesSwapped();
            int cut = 0;
            List<Hediff_MissingPart> gone = pawn.health.hediffSet.GetMissingPartsCommonAncestors();
            for (int i = 0; i < gone.Count; i++)
            {
                BodyPartRecord part = gone[i].Part;
                string label = part != null ? part.untranslatedCustomLabel : null;
                if (label == labels[0])
                {
                    cut |= swap ? CutLeft : CutRight;
                }
                else if (label == labels[1])
                {
                    cut |= swap ? CutRight : CutLeft;
                }
            }
            return cut;
        }

        private static readonly Dictionary<ThingDef, string[]> eyeLabels = new Dictionary<ThingDef, string[]>();

        // The race's right and left eye part labels in Facial Animation (FaceAdjustmentDef), cached.
        private static string[] EyeLabels(ThingDef race)
        {
            string[] labels;
            if (!eyeLabels.TryGetValue(race, out labels))
            {
                labels = new[] { "right eye", "left eye" };
                try
                {
                    labels[0] = (string)rightEyeMethod.Invoke(null, new object[] { race.defName }) ?? labels[0];
                    labels[1] = (string)leftEyeMethod.Invoke(null, new object[] { race.defName }) ?? labels[1];
                }
                catch (Exception)
                {
                    // a race Facial Animation has no adjustment for: its defaults
                }
                eyeLabels[race] = labels;
            }
            return labels;
        }

        // Talking: the mouth opens and closes on syllables of SyllableSeconds, about one in SyllableRest of them left shut,
        // with a breath of PhraseRest seconds closing each phrase of PhraseSeconds. On a clock of real time that stops while
        // the game is paused (talkClock), as by game ticks it flickers at the faster speeds. Each pawn has its own
        // rhythm, from its id.
        private const float SpeakFrom = 0.3f;   // the talking clip's weight from which the mouth moves
        private const float SyllableSeconds = 0.16f;
        private const float SyllableOpen = 0.6f;   // the share of a syllable the mouth is open for
        private const int SyllableRest = 5;   // one syllable in this many (on average) is left shut
        private const float PhraseSeconds = 2.4f;
        private const float PhraseRest = 0.4f;
        private static float talkClock;
#if AUTOTEST
        internal static readonly List<string> TestPaths = new List<string>();   // racefaces: each layer's texture path, as drawn
        internal static string TestHeadShape, TestEmotionShape;   // humanfaces: the head's cover (blush) and the emotion forced (FaceAreas.cs)
        internal static bool TestNoAreas;   // and drawn with no eye or mouth areas split off, to compare
        internal static bool TestMouthOpen;   // the autotest's beard: the open mouth shape forced, to see it under a beard
        internal static int TalkOpenDraws, TalkShutDraws, TalkNoOpen;   // (NoOpen: open draws where the open shape is missing or the same picture)
        internal static readonly Dictionary<int, int> TalkDrawsOf = new Dictionary<int, int>();   // talking face draws per pawn id (the autotest's chat)
        internal static readonly HashSet<string> TalkTextures = new HashSet<string>();   // frames drawn talking with the mouth open / shut (the autotest's talk)
#endif
        private static int talkClockFrame = -1;

        // The talkingMouths mod option: off, the mouth is left to Facial Animation.
        internal static bool TalkingMouths
        {
            get { return SettingsMod.Settings == null || SettingsMod.Settings.talkingMouths; }
        }

        private static bool MouthOpen(int id)
        {
            if (talkClockFrame != Time.frameCount)
            {
                talkClockFrame = Time.frameCount;
#if AUTOTEST
                talkClock += Mathf.Min(Time.deltaTime, 0.1f);   // (the test steps the game paused)
#else
                if (!Find.TickManager.Paused)
                {
                    talkClock += Mathf.Min(Time.deltaTime, 0.1f);
                }
#endif
            }
            uint seed = (uint)id * 2654435761u;
            float t = talkClock + (seed % 1000u) * 0.001f * PhraseSeconds;
            float phrase = t / PhraseSeconds;
            if ((phrase - Mathf.Floor(phrase)) * PhraseSeconds > PhraseSeconds - PhraseRest)
            {
                return false;
            }
            float syllables = t / SyllableSeconds;
            int syllable = Mathf.FloorToInt(syllables);
            if (Gen.HashCombineInt(id, syllable) % SyllableRest == 0)
            {
                return false;
            }
            return syllables - syllable < SyllableOpen;
        }

        // This lid layer as Facial Animation draws it closed (its "close" LidShapeDef, as when the pawn blinks), or null.
        private static Graphic ClosedLid(PawnRenderNode node, Pawn pawn)
        {
            return ShapeGraphic(node, pawn, "close");
        }

        private static readonly Dictionary<Type, FieldInfo> graphicLists = new Dictionary<Type, FieldInfo>();

        // This layer as Facial Animation draws it in the shape named (a LidShapeDef, MouthShapeDef, ... of the controller's
        // own kind), or null. Read from the controller's graphicList, by layer, with NLGraphic_Collection.GetSubGraphic.
        private static Graphic ShapeGraphic(PawnRenderNode node, Pawn pawn, string shape)
        {
            try
            {
                object controller = controllerField.GetValue(node);
                if (controller == null || rotDrawModeField == null)
                {
                    return null;
                }
                FieldInfo list;
                if (!graphicLists.TryGetValue(controller.GetType(), out list))
                {
                    list = null;
                    for (Type t = controller.GetType(); t != null && list == null; t = t.BaseType)
                    {
                        list = t.GetField("graphicList", BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.DeclaredOnly);
                    }
                    graphicLists[controller.GetType()] = list;
                }
                System.Collections.IDictionary graphics = list != null ? list.GetValue(controller) as System.Collections.IDictionary : null;
                object collection = graphics != null ? graphics[layerTypeField.GetValue(node)] : null;
                if (collection == null)
                {
                    return null;
                }
                MethodInfo sub = collection.GetType().GetMethod("GetSubGraphic");
                ParameterInfo[] ps = sub != null ? sub.GetParameters() : null;
                if (ps == null || ps.Length != 3)
                {
                    return null;
                }
                Def def = GenDefDatabase.GetDefSilentFail(ps[1].ParameterType, shape, false);
                if (def == null)
                {
                    return null;
                }
                return sub.Invoke(collection, new object[] { pawn, def, rotDrawModeField.GetValue(node) }) as Graphic;
            }
            catch (Exception e)
            {
                Log.ErrorOnce(Tag + "reading Facial Animation's " + shape + " face shape failed: " + e, 61938203 + shape.GetHashCode() % 1000);
                return null;
            }
        }

        // Facial Animation's empty layer (GraphicPool.dummyGraphic, Things/Common/dummy): see-through in the game's shaders.
        private static bool IsDummy(Graphic g)
        {
            return g.path != null && g.path.EndsWith("/dummy", StringComparison.OrdinalIgnoreCase);
        }
    }
}
