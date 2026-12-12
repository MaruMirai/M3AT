#version 450

// Facial Animation's face layers on the chibi's head, up to eight in one draw (FaceLayers.DrawStacked): each layer as
// MarusFace.frag.glsl draws it on its own (its _FaceMode colour maths 0, 1, 3 or 5, its missing-eye cut, the mouth's
// zoomed texture places), laid over the ones before it in order as the separate draws' alpha blending laid them, then the
// hit flash and the sun's shade once over the lot, as they are the same for every layer. Drawn one at a time the layers
// took about ten draws a face; the face changes on few frames (a blink, a new mouth), so each mix of layers gets its
// material once and keeps it. Highlights (mode 4, added on after the light pass) and wounds on the eye are drawn as before.
//
// The engine takes at most 16 textures and 512 bytes of uniforms a material: layer i reads _Ti and its mask _Mi, each
// through its _ST (filled in by the engine: Facial Animation's textures are tiles of an atlas, which read without it put
// the eyes on the forehead), its colour _Ci, and its mode, eye cut and whether it is on the mouth's texture places packed
// into one number of _Q0/_Q1. CutoutComplex layers (a second colour) are drawn on their own (FaceLayers.Solo). The
// textures take bindings 1 .. 16, the pawn's bones 17 (MarusFaceStack.vert.glsl) and the layers' shifts 18.

layout(location = 0) in vec4 vColor;
layout(location = 1) in vec2 vUv;
layout(location = 2) in vec3 vWorldPos;
layout(location = 3) in vec3 vSmoothNormal;   // the patch's normal, drawn space (squashed), not normalised
layout(location = 4) in vec2 vLocal;   // a wound's place in its own square (mode 6)
layout(location = 6) in vec3 vAxisX;   // the model's own axes where the patch is posed, drawn space (CelFace)
layout(location = 7) in vec3 vAxisY;
layout(location = 8) in vec3 vAxisZ;
layout(location = 5) in float vUnder;   // how far the patch turns under here: 1 - 1 / the art's stretch down it (FaceLayers.UnderOf)

layout(location = 0) out vec4 outColor;

layout(set = 2, binding = 0) uniform MaterialUniforms
{
    vec4 _IsoSun;     // global, no default: xyz = direction toward IsoRim's sun (or moon)
    vec4 _IsoView;    // global, no default: xyz = true-space direction toward the camera, w = Squash
    vec4 _IsoEye;     // global, no default: xyz = the eye in drawn space, w = 1 with a perspective camera (IsoRim's figure shader contract)
    vec4 _MarusCelFrame;   // global, no default (FaceShading.cs): x the ball's middle's v, yz its radius in u and v (texture places, signed), w the nose's v (ball radii from the middle); y 0: off
    vec4 _MouthMap;   // @default = vec4(1.0, 1.0, 0.0, 0.0)   the mouth's texture places from the face's: xy scale, zw offset (FaceLayers.Zoomed)
    vec4 _Q0;         // @default = vec4(0.0, 0.0, 0.0, 0.0)   layers 0 .. 3: each 0 (not in use) or 1 + mode + 8 cut + 32 on the mouth's places
    vec4 _Q1;         // @default = vec4(0.0, 0.0, 0.0, 0.0)   layers 4 .. 7
    vec4 _C0;   // @color @default = vec4(1.0, 1.0, 1.0, 1.0)
    vec4 _T0_ST; // @default = vec4(0.0, 0.0, 1.0, 1.0)   its texture's place (the engine's: a tile of an atlas)
    vec4 _M0_ST; // @default = vec4(0.0, 0.0, 1.0, 1.0)
    vec4 _C1;   // @color @default = vec4(1.0, 1.0, 1.0, 1.0)
    vec4 _T1_ST; // @default = vec4(0.0, 0.0, 1.0, 1.0)   its texture's place (the engine's: a tile of an atlas)
    vec4 _M1_ST; // @default = vec4(0.0, 0.0, 1.0, 1.0)
    vec4 _C2;   // @color @default = vec4(1.0, 1.0, 1.0, 1.0)
    vec4 _T2_ST; // @default = vec4(0.0, 0.0, 1.0, 1.0)   its texture's place (the engine's: a tile of an atlas)
    vec4 _M2_ST; // @default = vec4(0.0, 0.0, 1.0, 1.0)
    vec4 _C3;   // @color @default = vec4(1.0, 1.0, 1.0, 1.0)
    vec4 _T3_ST; // @default = vec4(0.0, 0.0, 1.0, 1.0)   its texture's place (the engine's: a tile of an atlas)
    vec4 _M3_ST; // @default = vec4(0.0, 0.0, 1.0, 1.0)
    vec4 _C4;   // @color @default = vec4(1.0, 1.0, 1.0, 1.0)
    vec4 _T4_ST; // @default = vec4(0.0, 0.0, 1.0, 1.0)   its texture's place (the engine's: a tile of an atlas)
    vec4 _M4_ST; // @default = vec4(0.0, 0.0, 1.0, 1.0)
    vec4 _C5;   // @color @default = vec4(1.0, 1.0, 1.0, 1.0)
    vec4 _T5_ST; // @default = vec4(0.0, 0.0, 1.0, 1.0)   its texture's place (the engine's: a tile of an atlas)
    vec4 _M5_ST; // @default = vec4(0.0, 0.0, 1.0, 1.0)
    vec4 _C6;   // @color @default = vec4(1.0, 1.0, 1.0, 1.0)
    vec4 _T6_ST; // @default = vec4(0.0, 0.0, 1.0, 1.0)   its texture's place (the engine's: a tile of an atlas)
    vec4 _M6_ST; // @default = vec4(0.0, 0.0, 1.0, 1.0)
    vec4 _C7;   // @color @default = vec4(1.0, 1.0, 1.0, 1.0)
    vec4 _T7_ST; // @default = vec4(0.0, 0.0, 1.0, 1.0)   its texture's place (the engine's: a tile of an atlas)
    vec4 _M7_ST; // @default = vec4(0.0, 0.0, 1.0, 1.0)
    float _Smooth;    // @default = 0.0   1: shade by vSmoothNormal (the skinned chibi)
    float _IsoFlash;   // @default = 0.0   per draw (FaceLayers.Flash): how red a hit figure is now
    float _MarusFaceSet;   // global, no default (FaceLayers.SetFaceGlobals): three face options packed in one, as this block is full (FaceSetBits)
    float _MarusShadeLowSkin;    // global, no default (SkinnedFigure.SetFacet): the skin's, as MarusSmooth.frag.glsl's FigureShade on it, so the face shades as the head
} uMaterial;

layout(set = 2, binding = 1) uniform sampler2D _T0; // @default = black
layout(set = 2, binding = 2) uniform sampler2D _M0; // @default = white
layout(set = 2, binding = 3) uniform sampler2D _T1; // @default = black
layout(set = 2, binding = 4) uniform sampler2D _M1; // @default = white
layout(set = 2, binding = 5) uniform sampler2D _T2; // @default = black
layout(set = 2, binding = 6) uniform sampler2D _M2; // @default = white
layout(set = 2, binding = 7) uniform sampler2D _T3; // @default = black
layout(set = 2, binding = 8) uniform sampler2D _M3; // @default = white
layout(set = 2, binding = 9) uniform sampler2D _T4; // @default = black
layout(set = 2, binding = 10) uniform sampler2D _M4; // @default = white
layout(set = 2, binding = 11) uniform sampler2D _T5; // @default = black
layout(set = 2, binding = 12) uniform sampler2D _M5; // @default = white
layout(set = 2, binding = 13) uniform sampler2D _T6; // @default = black
layout(set = 2, binding = 14) uniform sampler2D _M6; // @default = white
layout(set = 2, binding = 15) uniform sampler2D _T7; // @default = black
layout(set = 2, binding = 16) uniform sampler2D _M7; // @default = white

// The pawn's bones, read only by the vertex stage (MarusFaceStack.vert.glsl); declared here as the engine reads the material
// layout from the fragment stage.
layout(std430, set = 2, binding = 17) readonly buffer _MarusBones
{
    vec4 marusBones[];
};

// Each layer's Facial Animation offset now (FaceLayers.SetStackShifts, FaceGaze.cs): face texture places it is moved by,
// layer i in faceShift[i / 2], xy for even i and zw for odd. In a buffer, as it changes every frame and the materials
// are kept for each mix of layers, and the uniforms are full.
layout(std430, set = 2, binding = 18) readonly buffer _MarusFaceShift
{
    vec4 faceShift[];
};

// Then each layer's spread from faceShift[4] (FaceGaze's ShiftSlots), four a vec4.
float SpreadOf(int layer)
{
    if (faceShift.length() <= 4 + layer / 4)
        return 0.0;
    return faceShift[4 + layer / 4][layer % 4];
}

// Then each layer's tuning by the player (FaceLayers.TuneOf, FaceTuning.cs) from faceShift[6], a vec4 each: its texture
// places scaled by 1 + x and moved by yz; all zero, as they are.
vec2 TuneOf(int layer, vec2 place)
{
    if (faceShift.length() <= 6 + layer)
        return place;
    vec4 t = faceShift[6 + layer];
    return place * (1.0 + t.x) + t.yz;
}

// How much the player's tuning scales the layer's places (TuneOf's 1 + x).
float TuneScale(int layer)
{
    if (faceShift.length() <= 6 + layer)
        return 1.0;
    return 1.0 + faceShift[6 + layer].x;
}

// Another race's eyes set as far apart as a human's (FaceGaze.RaceEyeSpread): the layer's left half read further right
// and its right half further left by spread (texture widths), so its art moves out, the move easing to none over
// SpreadEase either side of the middle so the strip between the eyes is stretched rather than shown twice.
const float SpreadEase = 0.03;

float SpreadAt(float x, float spread)
{
    return spread * clamp((0.5 - x) / SpreadEase, -1.0, 1.0);
}

vec2 ShiftOf(int layer)
{
    if (faceShift.length() <= layer / 2)
        return vec2(0.0);
    vec4 two = faceShift[layer / 2];
    return (layer & 1) == 0 ? two.xy : two.zw;
}

const float DEG = 0.017453292519943295;
vec3 Dir(float azimuthDeg, float elevationDeg)
{
    float az = azimuthDeg * DEG;
    float el = elevationDeg * DEG;
    return vec3(sin(az) * cos(el), sin(el), cos(az) * cos(el));
}

// IsoRimSolid.frag.glsl BinNormal (keep in step with IsoRim).
vec3 BinNormal(vec3 n)
{
    if (n.y >= 0.90)
        return vec3(0.0, 1.0, 0.0);
    if (n.y <= -0.485)
        return vec3(0.0, -1.0, 0.0);
    float elevation = n.y < 0.235 ? 0.0 : (n.y < 0.635 ? 35.0 : 62.0);
    float az = atan(n.x, n.z) / DEG;
    az = az - 360.0 * floor(az / 360.0);
    float sector = mod(floor((az + 1.5) / 45.0 + 0.5), 8.0);
    return Dir(sector * 45.0, elevation);
}

// IsoRimSolid.frag.glsl ModelShade: 1 on top by day, 0.5 facing away from the sun.
float ModelShade(vec3 n, vec3 L)
{
    float d = max(0.0, dot(n, L));
    float low = uMaterial._MarusShadeLowSkin > 0.0 ? uMaterial._MarusShadeLowSkin : 0.5;
    return low + (1.0 - low) * clamp(d / max(0.2, L.y), 0.0, 1.0);
}

// MarusSmooth.frag.glsl Banded (keep in step): the shade rounded to bands levels, called before any discard.
// SkinnedFigure.ShadeBands (0, smooth), a constant here rather than a uniform: this shader's uniforms are at the engine's
// 512 bytes (MaterialLayout.MaxUniformBytes) with the cel shade's frame. Make it a uniform again if ShadeBands changes.
const float StackShadeBands = 0.0;
float Banded(float shade, float bands)
{
    if (bands < 1.5)
        return shade;
    float x = (shade - 0.5) * 2.0 * (bands - 1.0);
    float w = max(fwidth(x) * 0.5, 1e-4);
    float i = floor(x);
    return 0.5 + 0.5 * min(1.0, (i + smoothstep(0.5 - w, 0.5 + w, x - i)) / (bands - 1.0));
}

// The direction from a fragment at p (true space) toward the camera, as MarusSmooth.frag.glsl's (IsoRim's M229): toward
// the eye with a perspective camera, else the camera's own direction.
vec3 ToEye(vec3 p)
{
    vec4 eye = uMaterial._IsoEye;
    if (eye.w > 0.5)
        return vec3(eye.x, eye.y * uMaterial._IsoView.w, eye.z) - p;
    return uMaterial._IsoView.xyz;
}

// The face's cel shade (FaceShading.cs, the celFace option; keep MarusFace.frag.glsl's and MarusFaceStack.frag.glsl's
// copies in step, and CelTone with FaceLayers.ShadowShade): instead of the patch's own normals, whose few broad planes
// drew a straight line down the face, the face is shaded as a ball round the head's middle, worked out per pixel from its
// texture place (a projection from the front), in two tones: lit, and the skin times CelTone, eased across the edge over
// CelSoft of the sun's dot. A little shadow under the nose's tip.
// weight: how much the cel shade takes over from the head's own shading here, all of it in the face's middle, none from
// past the ball's rim (CelFadeFrom .. CelFadeTo of its radius) and at the patch's edge, so the head's sides shade as before. Its numbers are constants,
// as the stacked shader's uniforms are near the engine's 512 bytes.
const vec3 CelTone = vec3(0.82, 0.72, 0.73);
// _MarusFaceSet (FaceLayers.SetFaceGlobals; keep in step) packs four options in one float, as the stacked shader's
// uniforms are at the engine's 512 bytes: bit 0 the sharper art (sharpFaceArt), bits 1-8 the face's shadow depth in
// hundredths of the body's (faceShadowDepth), bits 9-15 the skin's faceting in hundredths (facetedSkin), bits 16-23 the
// shadow's warmth (a saturation) in hundredths (faceShadowWarmth).
int FaceSetBits()
{
    return int(max(uMaterial._MarusFaceSet, 0.0) + 0.5);
}
float FaceSharp()
{
    return float(FaceSetBits() & 1);
}
float FaceShadowDepth()
{
    return float((FaceSetBits() >> 1) & 255) * 0.01;
}
float SkinFacet()
{
    return float((FaceSetBits() >> 9) & 127) * 0.01;
}
// The shadow's tint over its red (FaceLayers.WarmShadowShade; keep in step): its saturation (faceShadowWarmth), green
// that share under red, blue in CelTone's proportion; 0 a plain grey darkening, CelTone as drawn about 0.12.
vec3 WarmTint()
{
    float saturation = float((FaceSetBits() >> 16) & 255) * 0.01;
    vec3 drop = vec3(1.0) - CelTone / CelTone.r;
    return max(vec3(1.0) - saturation * drop / drop.g, vec3(0.0));
}
// The shadow's tone: CelTone's tint, as dark as FaceShadowDepth of the skin's own shadow (_MarusShadeLowSkin, IsoRim's
// 0.5): 1 as dark as the body's, 0 none. Maru's pick (Dec 9 2026) was halfway from CelTone to the body's, 0.68 (the default since Dec 12 2026 is 0.38)
// (Settings.DefaultFaceShadowDepth); the hair's shadow (mode 8) is as strong as drawn there and scales with the depth.
const float HairShadowAtDepth = 0.68;
vec3 CelShadowTone()
{
    float low = uMaterial._MarusShadeLowSkin > 0.0 ? uMaterial._MarusShadeLowSkin : 0.5;
    return max(1.0 - FaceShadowDepth() * (1.0 - low), 0.0) * WarmTint();
}
// The head's own shading's normal round the face: smooth, turned toward the triangle's own by the skin's faceting
// (SkinFacet), as MarusSmooth.frag.glsl does on the skin, so where the face hands over to the head they match.
vec3 SkinNormal(vec3 smoothN, vec3 n)
{
    float facet = SkinFacet();
    if (facet <= 0.0)
        return smoothN;
    vec3 fn = dot(n, smoothN) < 0.0 ? -n : n;
    vec3 mixed = mix(smoothN, fn, facet);
    return dot(mixed, mixed) > 1e-8 ? normalize(mixed) : fn;
}
const float CelEdge = -0.08;      // the sun's dot with the ball's normal where lit turns to shadow (below 0: more of the face lit)
const float CelSoft = 0.03;       // eased over this much either side
// Where it gives way to the head's own shading, in the ball's radii: only past the ball (the patch's corners), as the
// patch's own edge fades it too (FaceLayers.EdgeOf). From 0.72 inside it, the upper forehead (to about 1.0) took the
// head's flat facets and showed their edge as a straight line across it (Maru, Dec 9 2026).
const float CelFadeFrom = 1.0;
const float CelFadeTo = 1.35;
const float NoseHalf = 0.045;     // the nose shadow's half width (half as tall), ball radii
const float NoseStrength = 0.85;  // how much of the shadow's shade it takes
const float NoseInShadow = 0.6;   // how much deeper it is in the shadow
const float NoseFront = 0.7;      // of that with the sun straight in front (all of it to one side)
// edge: how near the patch's edge this point is (FaceLayers.EdgeOf, vLocal.x on the patch; 0 elsewhere), the weight
// gone at 1, so the face's shading meets the head's where the patch ends rather than in a line.
vec3 CelFace(vec2 place, vec3 sun, float edge, out float weight)
{
    vec4 frame = uMaterial._MarusCelFrame;   // x below zero: the cel shade off; z below zero: the nose mark off (FaceShading.cs)
    weight = 0.0;
    if (frame.x <= 0.0 || abs(frame.y) < 1e-6 || abs(frame.z) < 1e-6)
        return vec3(1.0);
    vec2 e = (place - vec2(0.5, frame.x)) / vec2(frame.y, abs(frame.z));
    float r = length(e);
    // Faceted skin (SkinFacet) takes the face too, by its share: at 100% the face is shaded face by face as the head
    // round it (the head's own shading, SkinNormal), the two tones and the nose mark gone (Maru, Dec 12 2026).
    weight = (1.0 - smoothstep(CelFadeFrom, CelFadeTo, r)) * (1.0 - clamp(edge, 0.0, 1.0)) * (1.0 - SkinFacet());
    if (weight <= 0.0)
        return vec3(1.0);
    float squash = uMaterial._IsoView.w;
    vec3 ax = normalize(vec3(vAxisX.x, vAxisX.y * squash, vAxisX.z));
    vec3 ay = normalize(vec3(vAxisY.x, vAxisY.y * squash, vAxisY.z));
    vec3 az = normalize(vec3(vAxisZ.x, vAxisZ.y * squash, vAxisZ.z));
    vec3 ball = normalize(ax * e.x + ay * e.y + az * sqrt(max(0.0, 1.0 - r * r)));
    float lit = smoothstep(CelEdge - CelSoft, CelEdge + CelSoft, dot(ball, sun));
    // Always there, as drawn noses are: in the middle, its top at the nose's tip (_MarusCelFrame.w), whatever the sun.
    float turned = smoothstep(0.05, 0.5, abs(dot(sun, ax)));
    vec2 tick = (e - vec2(0.0, frame.w - NoseHalf * 0.5)) / vec2(NoseHalf, NoseHalf * 0.5);
    float noseShade = frame.z > 0.0 ? (1.0 - smoothstep(0.6, 1.0, length(tick))) * mix(NoseFront, 1.0, turned) * NoseStrength : 0.0;
    // On the lit side it takes the shadow's shade; in the shadow, a deeper one (NoseInShadow more of it), so it still shows.
    vec3 shade = mix(CelShadowTone(), vec3(1.0), min(lit, 1.0 - noseShade));
    return shade * mix(vec3(1.0), CelTone.r * WarmTint(), noseShade * (1.0 - lit) * NoseInShadow);
}

// Reading the face art (keep in step with MarusFace.frag.glsl). Facial Animation's art is 512 px for a 2D head, and
// the chibi's face spans three head heights of it, so in play a face is drawn smaller than its texture, seen slanted at
// IsoRim's camera, and in a close-up (the freecam, a still) magnified up to four times or more.
//   - Slanted, the GPU picks a blurrier mip than the art needs, so it is read ArtMipBias mips sharper (the gradients
//     scaled by 2^bias, as textureGrad takes no bias).
//   - Magnified, bilinear filtering draws its soft, stair-stepped edges several screen pixels wide. Nearly every set
//     draws its lines as a solid core with an anti-aliased edge, so from SharpFrom texels a pixel the alpha is read as a
//     cubic B-spline (smooth contours, no overshoot; four bilinear taps) and stretched about half its local peak (the
//     most of it a texel round) so the edge is about a screen pixel wide, SharpEdge of the way, at most as at SharpMost.
//     About the local peak rather than 0.5, so a thin or faint line (a mouth a texel or two thick, Kiiro's faint brows)
//     keeps its strength and shape instead of thinning to a dot. Art fainter than SharpFaint is left as it is.
//   Both only with FaceSharp() (the sharpFaceArt mod option); without it the art is read as it always was.
const float ArtMipBias = -0.5;
const float SharpFrom = 1.25;   // screen pixels a texel from which edges start being sharpened
const float SharpFull = 2.0;    // and are wholly
// An overlay that fades where the face patch turns under (FaceLayers.FadesUnder: _EyeCut's 4, the stacked code's 64): from
// art stretched UnderFrom times down the surface (1 - 1 / stretch) to gone at UnderGone. The patch's texture places are
// projected from the front, so under the chin a few rows of the art (Wanted's stubble on the sprite head's jaw line) were
// spread over the whole underside. The chin's front is stretched under 1.5 times, its underside 5 to 10.
const float UnderFrom = 0.5;   // stretched twice
const float UnderGone = 0.8;   // five times

const float SharpEdge = 0.9;
const float SharpMost = 6.0;
const float SharpFaint = 0.04;

// Face lines stored as distance fields (FaceEdges.cs, keep in step with it and the other face shader): 0.5 on the
// edge, EdgeSpread texels either way to 0 and 1. Which kind a texture is, from its corner texel (red 1, green 0, alpha
// 0, blue the kind), as there is no room for a uniform: 1 art (its alpha), 2 a grey mask (ink in red, the rest's
// brightness in green, the ink's in blue, the shape in alpha), 3 the same with its alpha as drawn, 4 a coloured mask
// (its alpha); 0 any other texture.
const float EdgeSpread = 4.0;

int EdgeKind(sampler2D tex)
{
    vec4 m = texelFetch(tex, ivec2(0, 0), 0);
    if (m.r < 0.99 || m.g > 0.01 || m.a > 0.01)
        return 0;
    if (m.b > 0.9)
        return 1;   // 255
    if (m.b > 0.6)
        return 4;   // 192
    if (m.b > 0.4)
        return 2;   // 128
    if (m.b > 0.15)
        return 3;   // 64
    return 0;
}

// How much of a screen pixel a distance field s covers, texels: the texture's texels a screen pixel, so the edge is
// about a pixel wide at any size.
float EdgeCover(float s, float texels)
{
    return clamp((s - 0.5) * 2.0 * EdgeSpread / max(texels, 1e-3) + 0.5, 0.0, 1.0);
}

// A cubic B-spline read of the top mip at uv (size: the texture's texels), from four bilinear taps.
vec4 BSpline(sampler2D tex, vec2 uv, vec2 size)
{
    vec2 st = uv * size - 0.5;
    vec2 i = floor(st);
    vec2 f = st - i;
    vec2 f2 = f * f;
    vec2 f3 = f2 * f;
    vec2 w0 = (1.0 - 3.0 * f + 3.0 * f2 - f3) / 6.0;
    vec2 w1 = (4.0 - 6.0 * f2 + 3.0 * f3) / 6.0;
    vec2 w2 = (1.0 + 3.0 * f + 3.0 * f2 - 3.0 * f3) / 6.0;
    vec2 w3 = f3 / 6.0;
    vec2 g0 = w0 + w1;
    vec2 g1 = w2 + w3;
    vec2 p0 = (i - 0.5 + w1 / g0) / size;   // between texels i - 1 and i (their middles at i - 0.5 and i + 0.5)
    vec2 p1 = (i + 1.5 + w3 / g1) / size;   // between i + 1 and i + 2
    return g0.y * (g0.x * textureLod(tex, vec2(p0.x, p0.y), 0.0) + g1.x * textureLod(tex, vec2(p1.x, p0.y), 0.0))
        + g1.y * (g0.x * textureLod(tex, vec2(p0.x, p1.y), 0.0) + g1.x * textureLod(tex, vec2(p1.x, p1.y), 0.0));
}

// The art at uv, dx and dy its texture places' change a screen pixel across and down.
vec4 FaceArt(sampler2D tex, vec2 uv, vec2 dx, vec2 dy)
{
    float on = FaceSharp();
    float bias = exp2(ArtMipBias * on);
    vec4 t = textureGrad(tex, uv, dx * bias, dy * bias);
    vec2 size = vec2(textureSize(tex, 0));
    float texels = max(length(dx * size), length(dy * size));
    if (EdgeKind(tex) == 1)
    {
        // A distance field's alpha (FaceEdges.cs), its smooth B-spline read close up.
        float s = mix(t.a, BSpline(tex, uv, size).a, smoothstep(1.0, 2.0, 1.0 / max(texels, 1e-4)));
        t.a = EdgeCover(s, texels);
        return t;
    }
    float strength = on * smoothstep(SharpFrom, SharpFull, 1.0 / max(texels, 1e-4));
    if (strength > 0.0)
    {
        float b = BSpline(tex, uv, size).a;
        vec2 o = 1.0 / size;
        float peak = max(max(t.a, b), max(max(textureLod(tex, uv + vec2(o.x, 0.0), 0.0).a, textureLod(tex, uv - vec2(o.x, 0.0), 0.0).a),
            max(textureLod(tex, uv + vec2(0.0, o.y), 0.0).a, textureLod(tex, uv - vec2(0.0, o.y), 0.0).a)));
        if (peak > SharpFaint)
        {
            float k = min(1.0 / max(texels, 1e-4), SharpMost) * SharpEdge;
            float sharp = clamp((b - 0.5 * peak) * k / peak + 0.5, 0.0, 1.0) * peak;
            t.a = mix(t.a, sharp, strength);
        }
    }
    return t;
}

// A mask read at the art's sharper mip.
vec4 FaceMask(sampler2D tex, vec2 uv, vec2 dx, vec2 dy)
{
    float bias = exp2(ArtMipBias * FaceSharp());
    vec4 m = textureGrad(tex, uv, dx * bias, dy * bias);
    int kind = EdgeKind(tex);
    if (kind >= 2)
    {
        // A lid cover's mask as distance fields (FaceEdges.cs): a grey one's ink (red, its brightness in blue) over
        // the rest's brightness (green); its shape (alpha) unless kept soft.
        vec2 size = vec2(textureSize(tex, 0));
        float texels = max(length(dx * size), length(dy * size));
        vec4 b = mix(m, BSpline(tex, uv, size), smoothstep(1.0, 2.0, 1.0 / max(texels, 1e-4)));
        if (kind == 2 || kind == 3)
            m.rgb = vec3(mix(m.g, m.b, EdgeCover(b.r, texels)));
        if (kind == 2 || kind == 4)
            m.a = EdgeCover(b.a, texels);
    }
    return m;
}

// One layer's colour (MarusFace.frag.glsl's modes 0, 1, 3 and 5), false where it draws nothing (cut away or discarded).
// dx, dy: the face's texture places' (vUv's) change a screen pixel across and down, taken in main in uniform control flow.
bool LayerColour(sampler2D tex, vec4 texST, sampler2D mask, vec4 maskST, vec4 colour, float code, int layer, vec2 dx, vec2 dy, out vec4 c)
{
    c = vec4(0.0);
    int packed = int(code + 0.5);
    if (packed <= 0)
        return false;
    packed -= 1;
    int mode = packed % 8;
    int cut = (packed / 8) % 4;
    bool mouth = (packed & 32) != 0;
    bool under = (packed & 64) != 0;
    vec2 place = TuneOf(layer, mouth ? vUv * uMaterial._MouthMap.xy + uMaterial._MouthMap.zw : vUv);
    if (((cut & 1) != 0 && place.x < 0.5) || ((cut & 2) != 0 && place.x >= 0.5))
        return false;
    float across = place.x;
    place -= ShiftOf(layer);
    place.x += SpreadAt(across, SpreadOf(layer));
    // The layer's places are vUv's scaled (the mouth's zoom, the player's tuning, the texture's tile; the spread's
    // stretch about the middle left out), so their derivatives are vUv's scaled as much.
    vec2 scale = (mouth ? uMaterial._MouthMap.xy : vec2(1.0)) * TuneScale(layer);
    vec2 uv = place * texST.zw + texST.xy;
    vec4 t = FaceArt(tex, uv, dx * scale * texST.zw, dy * scale * texST.zw);
    vec4 tint = colour * vColor;
    if (mode == 1)
    {
        if (t.a < 0.1)
            return false;
        c = t * tint;
    }
    else if (mode == 3)
    {
        c = t * tint * FaceMask(mask, place * maskST.zw + maskST.xy, dx * scale * maskST.zw, dy * scale * maskST.zw);
    }
    else if (mode == 5)
    {
        c = vec4(tint.rgb, tint.a * t.a) * FaceMask(mask, place * maskST.zw + maskST.xy, dx * scale * maskST.zw, dy * scale * maskST.zw);
    }
    else
    {
        c = t * tint;
    }
    c = clamp(c, 0.0, 1.0);
    if (under)
        c.a *= 1.0 - smoothstep(UnderFrom, UnderGone, vUnder);
    return true;
}

void main()
{
    // Derivatives first, in uniform control flow (before any discard), as MarusFace.frag.glsl.
    float squash = uMaterial._IsoView.w;
    vec3 p = vec3(vWorldPos.x, vWorldPos.y * squash, vWorldPos.z);
    vec3 n = cross(dFdx(p), dFdy(p));
    float len = length(n);
    n = len > 1e-20 ? n / len : vec3(0.0, 1.0, 0.0);
    if (dot(n, ToEye(p)) < 0.0)
        n = -n;
    vec3 sn = vec3(vSmoothNormal.x, vSmoothNormal.y * squash, vSmoothNormal.z);
    float snLen = length(sn);
    bool smoothed = uMaterial._Smooth > 0.5 && snLen > 1e-6;
    float smoothShade = Banded(ModelShade(smoothed ? SkinNormal(sn / snLen, n) : n, uMaterial._IsoSun.xyz), StackShadeBands);

    vec2 uvDx = dFdx(vUv);
    vec2 uvDy = dFdy(vUv);

    // Laid one over another in order, premultiplied: what the separate draws' SrcAlpha, OneMinusSrcAlpha blending gave.
    vec3 rgb = vec3(0.0);
    float alpha = 0.0;
    vec4 c;
    if (LayerColour(_T0, uMaterial._T0_ST, _M0, uMaterial._M0_ST, uMaterial._C0, uMaterial._Q0.x, 0, uvDx, uvDy, c))
    {
        rgb = c.rgb * c.a + rgb * (1.0 - c.a);
        alpha = c.a + alpha * (1.0 - c.a);
    }
    if (LayerColour(_T1, uMaterial._T1_ST, _M1, uMaterial._M1_ST, uMaterial._C1, uMaterial._Q0.y, 1, uvDx, uvDy, c))
    {
        rgb = c.rgb * c.a + rgb * (1.0 - c.a);
        alpha = c.a + alpha * (1.0 - c.a);
    }
    if (LayerColour(_T2, uMaterial._T2_ST, _M2, uMaterial._M2_ST, uMaterial._C2, uMaterial._Q0.z, 2, uvDx, uvDy, c))
    {
        rgb = c.rgb * c.a + rgb * (1.0 - c.a);
        alpha = c.a + alpha * (1.0 - c.a);
    }
    if (LayerColour(_T3, uMaterial._T3_ST, _M3, uMaterial._M3_ST, uMaterial._C3, uMaterial._Q0.w, 3, uvDx, uvDy, c))
    {
        rgb = c.rgb * c.a + rgb * (1.0 - c.a);
        alpha = c.a + alpha * (1.0 - c.a);
    }
    if (LayerColour(_T4, uMaterial._T4_ST, _M4, uMaterial._M4_ST, uMaterial._C4, uMaterial._Q1.x, 4, uvDx, uvDy, c))
    {
        rgb = c.rgb * c.a + rgb * (1.0 - c.a);
        alpha = c.a + alpha * (1.0 - c.a);
    }
    if (LayerColour(_T5, uMaterial._T5_ST, _M5, uMaterial._M5_ST, uMaterial._C5, uMaterial._Q1.y, 5, uvDx, uvDy, c))
    {
        rgb = c.rgb * c.a + rgb * (1.0 - c.a);
        alpha = c.a + alpha * (1.0 - c.a);
    }
    if (LayerColour(_T6, uMaterial._T6_ST, _M6, uMaterial._M6_ST, uMaterial._C6, uMaterial._Q1.z, 6, uvDx, uvDy, c))
    {
        rgb = c.rgb * c.a + rgb * (1.0 - c.a);
        alpha = c.a + alpha * (1.0 - c.a);
    }
    if (LayerColour(_T7, uMaterial._T7_ST, _M7, uMaterial._M7_ST, uMaterial._C7, uMaterial._Q1.w, 7, uvDx, uvDy, c))
    {
        rgb = c.rgb * c.a + rgb * (1.0 - c.a);
        alpha = c.a + alpha * (1.0 - c.a);
    }
    if (alpha <= 0.0)
        discard;
    vec3 colour = rgb / alpha;
    colour.gb *= 1.0 - uMaterial._IsoFlash;   // the game's damage flash (HitFlash), as the head under it
    if (squash > 0.0)
    {
        float celWeight;
        vec3 cel = CelFace(vUv, uMaterial._IsoSun.xyz, vLocal.x, celWeight);
        colour *= mix(vec3(smoothed ? smoothShade : ModelShade(BinNormal(n), uMaterial._IsoSun.xyz)), cel, celWeight);
    }
    outColor = vec4(colour, alpha);
}
