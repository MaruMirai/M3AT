using UnityEngine;
using Verse;

namespace M3AT
{
    // The face's shading, as anime art shades a face: the chibi's face is a few broad, nearly flat planes (a crease down the
    // middle where two meet), and shaded by their own normals the sun drew one half of the face darker than the other with
    // a straight line between them, under the eyes and across the cheeks. Its normals are turned toward those of a ball
    // round the head's middle instead (as 3D anime games edit their faces' normals), so the light falls off round the face
    // in a smooth curve and the planes don't show. Only the face patch's vertices (the front of the head, the patch the
    // face layers are drawn on, which takes the body's normals), fully in its middle and eased back to their own over its
    // outer part (RoundFrom .. 1 of its reach from the middle), so the head's sides and the neck shade as before.
    public sealed partial class SkinnedFigure
    {
        // How far the face's normals are turned toward the ball's, 0 none, 1 all the way.
        internal static float FaceRound = 1f;
        // Share of the patch's reach from the head's middle (across and up, as an ellipse) where easing back begins.
        private const float RoundFrom = 0.55f;

        // Turns the shape's body normals under the face patch (s.faceRest made). A copy: the piece's own normals may be
        // shared between shapes.
        private void RoundFace(Shape s)
        {
            if (faceFrom == null || s.faceRest == null || LaunchEnv.Get("M3AT_NO_ROUND_FACE") != null)
            {
                return;
            }
            float round = FaceRound;
            PieceShape body = s.pieces[0];
            if (body == null || body.normal == null || round <= 0f)
            {
                return;
            }
            Vector3 c = s.faceCentre;
            // The patch's reach from the middle, across and up and down.
            float rx = 1e-4f, up = 1e-4f, down = 1e-4f;
            for (int i = 0; i < s.faceRest.Length; i++)
            {
                Vector3 d = s.faceRest[i] - c;
                rx = Mathf.Max(rx, Mathf.Abs(d.x));
                up = Mathf.Max(up, d.y);
                down = Mathf.Max(down, -d.y);
            }
            Vector3[] own = body.normal;
            Vector3[] turned = (Vector3[])own.Clone();
            for (int i = 0; i < faceFrom.Length; i++)
            {
                int b = faceFrom[i];
                Vector3 d = body.rest[b] - c;
                float ex = d.x / rx, ey = d.y / (d.y >= 0f ? up : down);
                float reach = Mathf.Sqrt(ex * ex + ey * ey);
                float w = round * (1f - Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(RoundFrom, 1f, reach)));
                if (w <= 0f || d.sqrMagnitude < 1e-8f)
                {
                    continue;
                }
                turned[b] = Vector3.Lerp(own[b], d.normalized, w).normalized;
            }
            body.normal = turned;
        }

        // ---- The face's cel shade (MarusFace*.frag.glsl's CelFace): the patch's texture places are a projection from the
        // front, so a ball round the head's middle is known in them alone; the shaders read where it is from globals.
        // Whether it is drawn (the celFace option, "Anime face shading").
        public static bool CelFaceOn { get { return !NoCel && (SettingsMod.Settings == null || SettingsMod.Settings.celFace); } }
        private static readonly bool NoCel = LaunchEnv.Get("M3AT_NO_CEL") != null;   // (a test: the face without its cel shade)
        // How dark its shadow is, as a share of the skin's own shadow beside it (the faceShadowDepth option; the shaders'
        // CelShadowTone), the hair's shadow on the face with it. M3AT_FACE_SHADOW at launch overrides it.
        private static readonly float shadowDepthGiven = float.TryParse(LaunchEnv.Get("M3AT_FACE_SHADOW") ?? "", System.Globalization.NumberStyles.Float,
            System.Globalization.CultureInfo.InvariantCulture, out float given) ? Mathf.Clamp(given, 0f, 2.5f) : -1f;
        public static float FaceShadowDepth
        {
            get
            {
                if (shadowDepthGiven >= 0f)
                {
                    return shadowDepthGiven;
                }
                return SettingsMod.Settings == null ? Settings.DefaultFaceShadowDepth : Mathf.Clamp(SettingsMod.Settings.faceShadowDepth, 0f, 1.5f);
            }
        }
        // How rosy its shadow is (the faceShadowWarmth option; the shaders' WarmTint): the shadow colour's saturation, how
        // much less green it lets through than red (blue a little less than green, in CelTone's proportion), 0 a plain grey
        // darkening; CelTone as drawn is 0.12. The hair's shadow on the face with it. M3AT_FACE_WARMTH at launch overrides it.
        private static readonly float shadowWarmthGiven = float.TryParse(LaunchEnv.Get("M3AT_FACE_WARMTH") ?? "", System.Globalization.NumberStyles.Float,
            System.Globalization.CultureInfo.InvariantCulture, out float warmGiven) ? Mathf.Clamp(warmGiven, 0f, 1f) : -1f;
        public static float FaceShadowWarmth
        {
            get
            {
                if (shadowWarmthGiven >= 0f)
                {
                    return shadowWarmthGiven;
                }
                return SettingsMod.Settings == null ? Settings.DefaultFaceShadowWarmth : Mathf.Clamp(SettingsMod.Settings.faceShadowWarmth, 0f, 0.25f);
            }
        }
        // The nose mark hangs from the tip of the modelled nose (NoseTipV); without one found, this share of the way down
        // from the eye line to the mouth. The cel shade's other numbers are constants in the shaders (CelFace), whose
        // uniforms are at the engine's 512 bytes.
        internal static float NoseDown = 0.45f;
        // Cells either side of the face's middle a vertex may be to count as on the nose's ridge.
        private const float NoseRidge = 0.02f;
        private float noseTipV = float.NaN;

        // The texture place (v) of the nose's tip: the front-most point of the base shape's face patch down its middle,
        // between the eye line and the mouth (the patch's places are a projection from the front).
        private float NoseTipV()
        {
            float eyeV = FaceLayers.FacePivot.y, mouthV = FaceLayers.MouthCentre.y;
            if (!float.IsNaN(noseTipV))
            {
                return noseTipV;
            }
            noseTipV = eyeV + NoseDown * (mouthV - eyeV);
            if (faceRest == null || faceUvs == null)
            {
                return noseTipV;
            }
            System.Collections.Generic.List<Vector2> placed = FaceLayers.PatchPlaces(faceUvs);
            float front = float.MinValue;
            for (int i = 0; i < faceRest.Length; i++)
            {
                float v = placed[i].y;
                if (Mathf.Abs(faceRest[i].x - faceCentre.x) > NoseRidge || v > eyeV || v < mouthV || faceRest[i].z <= front)
                {
                    continue;
                }
                front = faceRest[i].z;
                noseTipV = v;
            }
            Log.Message(Tag + "the nose mark hangs from v " + noseTipV.ToString("F3") + " (eyes " + eyeV.ToString("F3") + ", mouth " + mouthV.ToString("F3") + ")");
            return noseTipV;
        }
        private static readonly int celFrameId = Shader.PropertyToID("_MarusCelFrame");
        // The cheeks' blush, drawn with the cel-shaded skin (MarusFace.frag.glsl's Blush; its place, size and tone are
        // constants there): how strong at its middle (a man's lighter, Maru 2026-12-08), and whether it is on (the blush
        // option, "Rosy cheeks").
        internal static float BlushStrength = 0.55f, BlushStrengthMale = 0.25f;
        public static bool BlushOn { get { return SettingsMod.Settings == null || SettingsMod.Settings.blush; } }
        // The nose mark under the nose's tip (the noseMark option), with the cel shade.
        public static bool NoseMarkOn { get { return SettingsMod.Settings == null || SettingsMod.Settings.noseMark; } }
        private Vector4 celFrame;   // the ball in the patch's texture places (u, v middle; u, v radius), made once from the base shape
        private bool celFrameMade;
        private static Material celSkin;
        private static bool celSkinTried;
        private const int CelSkinQueue = 2949;   // before the face layers (2950 on)
        private const int BlushQueue = 2995;     // after them (under the lid cover it was cut off), before the hair's shadow
        private static Material blushMat;

        // Sets the shaders' globals for this frame's faces (cheap; every draw, as the option can change).
        private void SetCelGlobals()
        {
            if (!celFrameMade)
            {
                celFrameMade = true;
                celFrame = Vector4.zero;
                if (faceRest != null && faceUvs != null && faceRest.Length == faceUvs.Length)
                {
                    System.Collections.Generic.List<Vector2> placed = FaceLayers.PatchPlaces(faceUvs);
                    float a, b, c, d;
                    Fit(faceRest, placed, 0, out a, out b);
                    Fit(faceRest, placed, 1, out c, out d);
                    float radius = 1e-4f;
                    for (int i = 0; i < faceRest.Length; i++)
                    {
                        radius = Mathf.Max(radius, Mathf.Abs(faceRest[i].x - faceCentre.x));
                    }
                    celFrame = new Vector4(a * faceCentre.x + b, c * faceCentre.y + d, a * radius, c * radius);
                }
            }
            bool made = celFrame.z != 0f && celFrame.w != 0f;
            float noseV = NoseTipV();
            // x the ball's middle's v, yz its radius (u, v), w the nose tip's v in ball radii from the middle; all zero
            // without a face patch. The switches ride on signs, as the stacked shader's uniforms are full: x below zero is
            // the cel shade off (the blush still reads the ball), z below zero the nose mark off.
            Shader.SetGlobalVector(celFrameId, made ? new Vector4(CelFaceOn ? celFrame.y : -celFrame.y, celFrame.z,
                NoseMarkOn ? celFrame.w : -celFrame.w, (noseV - celFrame.y) / celFrame.w) : Vector4.zero);
        }

        // The cel-shaded skin of a furred face (CoatFace: the coat laid out on the patch), one material per coat image.
        private static Material celCoat;
        private static Color32[] celCoatOf;

        // Draws the face's cel-shaded skin on the patch (mode 9), over the head's own shading, under the face layers. coat:
        // a Furskin pawn's coat as it lies under the patch (CoatFace), so the face keeps the painting (the nose's dark tip,
        // the pale muzzle), which the flat skin colour covered (2026-12-13, Maru: the nose dot gone); null: the skin alone.
        // Without it the furred face showed the head's own banded light in a hard line round the muzzle (2026-12-14, Maru).
        // The copy is mipmapped as the coat's own texture is, so seen from afar it softens as the coat round it does: made
        // without, its dark nose tip stood out sharper than the head's just below the patch.
        public void DrawFaceShade(Posed p, Vector3 position, float yaw, float size, Color skin, bool male, Color32[] coat = null)
        {
            SetCelGlobals();
            if (p.face == null || celFrame.z == 0f)
            {
                return;
            }
            if (CelFaceOn && !celSkinTried)
            {
                celSkinTried = true;
                celSkin = FaceLayers.FlatMaterial(Texture2D.whiteTexture);
                if (celSkin != null)
                {
                    celSkin.name = "MarusFace_cel_skin";
                    celSkin.renderQueue = CelSkinQueue;
                    celSkin.SetFloat("_FaceMode", 9f);
                }
            }
            Material mat = celSkin;
            if (CelFaceOn && coat != null && coat.Length >= CoatFaceSize * CoatFaceSize)
            {
                if (celCoatOf != coat)
                {
                    Texture2D t = new Texture2D(CoatFaceSize, CoatFaceSize, TextureFormat.RGBA32, true);
                    t.name = "Marus_coat_face";
                    t.wrapMode = TextureWrapMode.Clamp;
                    t.filterMode = FilterMode.Trilinear;
                    t.SetPixels32(coat);   // (rows bottom first, as the face's art)
                    t.Apply(true, true);
                    celCoat = FaceLayers.FlatMaterial(t);
                    if (celCoat != null)
                    {
                        celCoat.name = "MarusFace_cel_coat";
                        celCoat.renderQueue = CelSkinQueue;
                        celCoat.SetFloat("_FaceMode", 9f);
                    }
                    celCoatOf = coat;
                }
                mat = celCoat ?? celSkin;
            }
            if (CelFaceOn && mat != null)
            {
                FaceLayers.DrawFlat(p.face, mat, Shade(Rounded(skin), 1f), position, yaw, size);
            }
            float blush = BlushOn ? (male ? BlushStrengthMale : BlushStrength) : 0f;
            if (blush > 0f)
            {
                if (blushMat == null)
                {
                    blushMat = FaceLayers.ShadowMaterial(Texture2D.whiteTexture);   // multiplies, as the hair's shadow
                    if (blushMat != null)
                    {
                        blushMat.name = "MarusFace_blush";
                        blushMat.renderQueue = BlushQueue;
                        blushMat.SetFloat("_FaceMode", 10f);
                    }
                }
                if (blushMat != null)
                {
                    FaceLayers.DrawFlat(p.face, blushMat, Color.white, position, yaw, size, false, new Color(blush, 0f, 0f, 0f));
                }
            }
        }
    }
}
