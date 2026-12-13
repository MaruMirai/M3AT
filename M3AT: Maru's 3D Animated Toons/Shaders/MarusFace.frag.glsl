#version 450

// Facial Animation's face layers on the chibi's head (FaceLayers.cs), lit by IsoRim's sun exactly as the head under
// them is (IsoRimSolid.frag.glsl, _LightMode 1: ModelShade of the facet's direction, snapped to IsoRim's 26 groups), so
// a skin-coloured layer (the eyelid cover, blush) matches the head instead of standing out brighter. The face patch is
// the head's own triangles lifted a little, so each facet is shaded as the one under it. Taken from the IsoRim Nals
// Experimentals Patch (IsoRimNalsFace.frag.glsl).
//
// _FaceMode copies the colour maths of the game shader the layer was made for:
//   0 Transparent, 1 CutoutSkin / CutoutSkinOverride (cut out below alpha 0.1, no shadow tint: the 3D head has none),
//   2 CutoutComplex (mask r = _Color, g = _ColorTwo, cut out below 0.5), 3 CutoutSkinOverlay (times the mask),
//   4 MoteGlow (highlights: unlit, drawn additively by the MarusFaceGlow def),
//   5 the lid cover (CutoutSkinOverlay over Facial Animation's render texture of the sprite head): skin colour times the
//     lid mask (which carries the lashes), the head art's alpha. The art itself is left out: it is the sprite head's own
//     painted shading, run through CutoutSkin with its red shadow tint, which matches the sprite head under it but shows
//     as a darker, warmer mask round the eyes on the plain-coloured 3D head.
//   6 wounds (Wounds.cs): the texture as it is, cut to the wound's own square (vLocal 0 .. 1): the patch it is laid on
//     runs past it, and past it the sheet holds the next wound. A vertex alpha under 1 makes it a scar, its colour the
//     skin's: the sprite's brightness alone is kept, its dark seams a darker skin and the rest pale healed skin, so no
//     red or bruise blue is left and a scar shows on any skin.
//   8 the hair's shadow (HairShadow.cs): _MainTex is a depth picture in the patch's layout (r hair in front, g its
//     depth nearest the face, b its furthest, a the face's; 1 + (z - _WoundAt.z) / _WoundAt.w, 0 none), read unfiltered.
//     From the face's point the shader steps toward a light just above the camera (the way to the eye, in the head's
//     frame, its up part raised by _WoundCell.x), _WoundCell.y steps over _WoundCell.z cells, and shades the point in
//     _Color (a multiplier: drawn by the MarusFaceShadow def, which multiplies) if a step is inside the hair (between its depths, grown _WoundCell.w). _WoundAt.xy: texture places per cell
//     along the model's x and y.
//   10 the cheeks' blush (Blush), a multiplier, drawn by the MarusFaceShadow def after the layers.
//   9 the face's cel-shaded skin (FaceShading.cs): _Color, its alpha the cel shade's weight (CelFace), drawn on the patch
//     before the other layers.
//   7 a wound on the eye (FaceLayers.DrawEyeWounds), drawn on the face patch under the lids: the sheet's square at _WoundAt,
//     a _Color alpha under 1 making it a scar as in mode 6, cut to the eye's shape (the alpha of _MaskTex: the white, or
//     for a prosthetic eye Facial Animation's iris, moved with it by the shift). With _Recolour (a prosthetic eye or a
//     clouded one on a measured iris, FaceLayers.DrawEyeWounds) the cell is not art but a recolouring
//     (make_prosthetic_decals.py's RAMPS): the iris's own art, blurred by the cell's settings, looked up by its brightness
//     in the cell's ramp, plus the cell's ring by the distance from the iris's middle, so it keeps that eye style's
//     drawing.
// _Smooth 1 (set per draw for the runtime-skinned chibi, FaceLayers.Patch.smooth): shaded by the patch's own normals,
// rounded to _ShadeBands levels, as MarusSmooth.frag.glsl shades the body under it.
// _EyeCut (set per draw): halves of the face left out, so a missing eye's eyeball and open lid go and Facial Animation's
// closed lid is drawn on that half only (1 the left, 2 the right); 4 fades the layer where the patch turns under (UnderFrom).
// Night and lamp light: none here. The layers write no depth, so the head's own light pass (IsoRim, queue 3099)
// multiplies them with the head.

layout(location = 0) in vec4 vColor;
layout(location = 1) in vec2 vUv;
layout(location = 2) in vec3 vWorldPos;
layout(location = 3) in vec3 vSmoothNormal;   // the patch's normal, drawn space (squashed), not normalised
layout(location = 4) in vec2 vLocal;   // a wound's place in its own square (mode 6)
layout(location = 5) in float vUnder;   // how far the patch turns under here: 1 - 1 / the art's stretch down it (FaceLayers.UnderOf)
layout(location = 6) in vec3 vAxisX;   // the model's own axes where the patch is posed, drawn space (mode 8)
layout(location = 7) in vec3 vAxisY;
layout(location = 8) in vec3 vAxisZ;

layout(location = 0) out vec4 outColor;

layout(set = 2, binding = 0) uniform MaterialUniforms
{
    vec4 _Color;      // @color @default = vec4(1.0, 1.0, 1.0, 1.0)
    vec4 _MainTex_ST; // @default = vec4(0.0, 0.0, 1.0, 1.0)
    vec4 _ColorTwo;   // @color @default = vec4(1.0, 1.0, 1.0, 1.0)
    // (Beside the other vec4s: after the run of floats below they read as nothing in the game, and no eye wound showed.)
    vec4 _WoundAt;     // @default = vec4(0.0, 0.0, 0.0, 0.0)   mode 7, per draw: its middle (face texture places), its way across over its span
    vec4 _WoundCell;   // @default = vec4(0.0, 0.0, 0.0, 0.0)   mode 7, per draw: its square on the sheet, place and size
    float _FaceMode;  // @default = 0.0
    vec4 _IsoSun;     // global, no default: xyz = direction toward IsoRim's sun (or moon)
    vec4 _IsoView;    // global, no default: xyz = true-space direction toward the camera, w = Squash
    vec4 _IsoEye;     // global, no default: xyz = the eye in drawn space, w = 1 with a perspective camera (IsoRim's figure shader contract)
    vec4 _MarusCelFrame;   // global, no default (FaceShading.cs): x the ball's middle's v, yz its radius in u and v (texture places, signed), w the nose's v (ball radii from the middle); y 0: off
    float _Smooth;    // @default = 0.0   1: shade by vSmoothNormal (the skinned chibi)
    float _ShadeBands; // @default = 0.0  as MarusSmooth.frag.glsl
    float _EyeCut;    // @default = 0.0   set per draw (FaceLayers.EyeCut): 1 leaves out the texture's left half, 2 its right; 4 fades under
    float _IsoFlash;   // @default = 0.0   per draw (FaceLayers.Flash): how red a hit figure is now, as MarusSmooth.frag.glsl; not on wounds (modes 6, 7)
    float _Recolour;   // @default = 0.0   mode 7: 1 redraws the iris under it (_MaskTex) in its cell's colours rather than drawing the cell's art
    float _MarusFaceSet;   // global, no default (FaceLayers.SetFaceGlobals): three face options packed in one, as this block is full (FaceSetBits)
    float _MarusShadeLowSkin;    // global, no default (SkinnedFigure.SetFacet): the skin's, as MarusSmooth.frag.glsl's FigureShade on it, so the face shades as the head
} uMaterial;

layout(set = 2, binding = 1) uniform sampler2D _MainTex;
layout(set = 2, binding = 2) uniform sampler2D _MaskTex; // @default = black   always set by FaceLayers.LitFor where it is read
layout(set = 2, binding = 3) uniform sampler2D _MaskTwo; // @default = black   mode 7 only (FaceLayers.DrawEyeWounds)

// The pawn's bones, read only by the vertex stage (the face patch skinned on the graphics card, MarusFace.vert.glsl);
// declared here as the engine reads the material layout from the fragment stage.
layout(std430, set = 2, binding = 6) readonly buffer _MarusBones
{
    vec4 marusBones[];
};

// Facial Animation's offset of this layer now (FaceLayers.ShiftOf, FaceGaze.cs): face texture places it is moved by, in the
// first slot's xy (the stacked shader's layout, two layers a vec4), and the player's tuning in the second (FaceTuning.cs).
// Set on every block these draws are given; none: none.
layout(std430, set = 2, binding = 7) readonly buffer _MarusFaceShift
{
    vec4 faceShift[];
};

// Another race's eyes set as far apart as a human's (FaceGaze.RaceEyeSpread): the layer's left half read further right
// and its right half further left by spread (texture widths), so its art moves out, the move easing to none over
// SpreadEase either side of the middle so the strip between the eyes is stretched rather than shown twice.
const float SpreadEase = 0.03;

float SpreadAt(float x, float spread)
{
    return spread * clamp((0.5 - x) / SpreadEase, -1.0, 1.0);
}

const float DEG = 0.017453292519943295;

// The scar filter (mode 6). The sheet's wounds are dark: their brightness runs from about 0.03 to 0.15.
const float SCAR_DARK = 0.03;    // the sprite's brightness at the seam's colour
const float SCAR_LIGHT = 0.14;   // and at the pale's
const float SCAR_PALE = 0.45;   // how far the healed skin goes from the skin's colour to SCAR_PALE_COLOUR
const vec3 SCAR_PALE_COLOUR = vec3(1.0, 0.86, 0.82);
const vec3 SCAR_SEAM = vec3(0.72, 0.59, 0.59);   // the seam, times the skin's colour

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

// The scar filter's colour for a sprite's colour and the skin's.
vec3 ScarColour(vec3 sprite, vec3 skin)
{
    float ridge = smoothstep(SCAR_DARK, SCAR_LIGHT, dot(sprite, vec3(0.3, 0.59, 0.11)));
    return mix(skin * SCAR_SEAM, mix(skin, SCAR_PALE_COLOUR, SCAR_PALE), ridge);
}

// MarusSmooth.frag.glsl Banded (keep in step): the shade rounded to bands levels, called before any discard.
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
// (Settings.DefaultFaceShadowDepth); the hair's shadow (mode 8) takes this same tone.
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
// Mode 11's sheen: of the way from the hair colour to white its highlights go, plus this much more for black hair.
const float BeardSheenLift = 0.18;
const float BeardSheenDark = 0.22;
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
// Mode 10, the blush (FaceShading.cs, the blush option; its strength per draw in _ColorTwo.r, lighter on men, 0 off): two soft ovals on
// the cheeks, the skin times BlushTone at their middles, fading out to their rims, as anime faces are drawn. Placed in the
// ball's units (CelFace): BlushAt across and below the nose's height, BlushSize their half width and height.
const vec3 BlushTone = vec3(1.0, 0.78, 0.80);
const vec2 BlushAt = vec2(0.42, -0.08);  // across from the middle, and up from the nose (lowered from 0.05, off the eyes, Maru 2026-12-12)
const vec2 BlushSize = vec2(0.24, 0.12);
vec3 Blush(vec2 place)
{
    vec4 frame = uMaterial._MarusCelFrame;
    float strength = uMaterial._ColorTwo.r;
    if (abs(frame.y) < 1e-6 || abs(frame.z) < 1e-6 || strength <= 0.0)
        return vec3(1.0);
    vec2 e = (place - vec2(0.5, abs(frame.x))) / vec2(frame.y, abs(frame.z));
    vec2 d = (vec2(abs(e.x), e.y) - vec2(BlushAt.x, frame.w + BlushAt.y)) / BlushSize;
    float amount = (1.0 - smoothstep(0.2, 1.0, length(d))) * strength;
    return mix(vec3(1.0), BlushTone, amount);
}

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

// Mode 7's recolouring cells (make_prosthetic_decals.py's RAMPS; keep in step): the iris's radius over the art's cell,
// FaceGaze.cs's IrisArtShare, and the blur in iris radii at a settings red of 1.
const float IrisArtShare = 34.0 / 128.0;
const float BlurMost = 0.5;
const float OwnIris = 2.5;   // iris radii from its middle that a recolouring reaches

// A place on one of a cell's strips: across (0 .. 1, inset), up its height (0 .. 1 from its bottom), on the sheet as
// the engine turns it.
vec2 Strip(vec4 cell, float across, float up)
{
    vec2 at = cell.xy + vec2(mix(0.02, 0.98, clamp(across, 0.0, 1.0)), up) * cell.zw;
    return vec2(at.x, 1.0 - at.y);
}

// Reading the face art (keep in step with MarusFaceStack.frag.glsl). Facial Animation's art is 512 px for a 2D head, and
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
// A wound (mode 6) fades the same way, by its square's stretch over skin turned from its way (SkinnedWounds.cs).
const float WoundFadeFrom = 0.45;   // a wound stretched 1.8 times (the skin 57 degrees off its way)
const float WoundFadeGone = 0.85;   // gone at 6.7 times (81 degrees)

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

// Mode 8: one texel of the hair's depth picture at a texture place (rows as the engine turns them, as the art is read).
vec4 DepthAt(vec2 place)
{
    return textureLod(_MainTex, place * uMaterial._MainTex_ST.zw + uMaterial._MainTex_ST.xy, 0.0) * 255.0;
}

// Mode 8: 1 if the hair is between this point of the face and the light, else 0. place: the point's texture place,
// z its depth, l the way to the light (head frame), steps over reach cells.
float HairRay(vec2 place, float z, vec3 l)
{
    float zLow = uMaterial._WoundAt.z, zStep = uMaterial._WoundAt.w;
    int steps = int(clamp(uMaterial._WoundCell.y, 1.0, 32.0));
    float reach = uMaterial._WoundCell.z, slack = uMaterial._WoundCell.w;
    for (int i = 1; i <= steps; i++)
    {
        float s = reach * float(i) / float(steps);
        vec3 q = vec3(place + vec2(l.x * uMaterial._WoundAt.x, l.y * uMaterial._WoundAt.y) * s, z + l.z * s);
        vec4 h = DepthAt(q.xy);
        if (h.r > 127.0)
        {
            float near = zLow + (h.g - 1.0) * zStep, far = zLow + (h.b - 1.0) * zStep;
            if (q.z >= near - slack && q.z <= far + slack)
                return 1.0;
        }
    }
    return 0.0;
}

// Mode 8: how much of this point of the face the hair shades from the light, 0 .. 1: eight rays from round it, a ring
// ShadowSpread texels (or a screen pixel, if more) across, so the edge is smooth rather than the depth picture's steps.
// p: the point, true space.
const float ShadowSpread = 1.6;
const float ShadowLeastFront = 0.5;   // the least of the way to the eye out of the face's front (about 30 degrees)
float HairShadow(vec2 place, vec3 p, vec2 placeDx, vec2 placeDy)
{
    vec4 here = DepthAt(place);
    if (here.a < 0.5)
        return 0.0;
    float z = uMaterial._WoundAt.z + (here.a - 1.0) * uMaterial._WoundAt.w;
    // The way to the eye in the head's own frame (its axes unsquashed as the point is), raised toward the light.
    float squash = uMaterial._IsoView.w;
    vec3 ax = normalize(vec3(vAxisX.x, vAxisX.y * squash, vAxisX.z));
    vec3 ay = normalize(vec3(vAxisY.x, vAxisY.y * squash, vAxisY.z));
    vec3 az = normalize(vec3(vAxisZ.x, vAxisZ.y * squash, vAxisZ.z));
    vec3 v = normalize(ToEye(p));
    // Kept at least ShadowLeastFront in front of the face. The way to a near camera turns from pixel to pixel, so with
    // the camera low and close and the head bowed, the plane through the camera square to the face's front cut the face:
    // on one side the light grazed the skin (rays run across the face, shading most of it in blotches), on the other it
    // was behind the face and the shadow stopped dead in a straight line (Maru's close-up, Dec 9 2026).
    vec3 toward = vec3(dot(v, ax), dot(v, ay), dot(v, az));
    toward.z = max(toward.z, ShadowLeastFront);
    vec3 l = normalize(normalize(toward) + vec3(0.0, uMaterial._WoundCell.x, 0.0));
    if (l.z <= 0.0)
        return 0.0;   // the light behind the face
    float texel = 1.0 / float(textureSize(_MainTex, 0).x);
    float r = max(ShadowSpread * texel, 0.5 * max(length(placeDx), length(placeDy)));
    float sum = 0.0;
    for (int i = 0; i < 8; i++)
    {
        float a = float(i) * 0.785398 + 0.3927;
        sum += HairRay(place + r * vec2(cos(a), sin(a)), z, l);
    }
    return sum / 8.0;
}

void main()
{
    // Derivatives first, in uniform control flow (before any discard).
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
    float smoothShade = Banded(ModelShade(smoothed ? SkinNormal(sn / snLen, n) : n, uMaterial._IsoSun.xyz), uMaterial._ShadeBands);

    // The player's tuning of the layer's mod (FaceLayers.TuneOf, FaceTuning.cs), in the second slot: its texture places
    // scaled by 1 + x and moved by yz, all zero (the wounds, ridges and flat beard, SetNoShift) leaving them as they are.
    vec2 tuned = faceShift.length() > 1 ? vUv * (1.0 + faceShift[1].x) + faceShift[1].yz : vUv;

    // Where the layer is read: moved by Facial Animation's offset (where its eyes look, its brows and mouth shift). Its
    // derivatives here too, before the discard below.
    vec2 place = faceShift.length() > 0 ? tuned - faceShift[0].xy : tuned;
    if (faceShift.length() > 0)
        place.x += SpreadAt(tuned.x, faceShift[0].z);
    vec2 uv = place * uMaterial._MainTex_ST.zw + uMaterial._MainTex_ST.xy;
    vec2 uvDx = dFdx(uv);
    vec2 uvDy = dFdy(uv);
    vec2 placeDx = dFdx(place), placeDy = dFdy(place);   // mode 8's

    // A missing eye: Facial Animation's face is split down the middle, one eye to each half (0.5 across).
    int cut = int(uMaterial._EyeCut + 0.5);
    if (((cut & 1) != 0 && tuned.x < 0.5) || ((cut & 2) != 0 && tuned.x >= 0.5))
        discard;

    int mode = int(uMaterial._FaceMode + 0.5);
    // A painted beard (mode 11, already sharp, whose faint stubble FaceArt's sharpening broke into a checker) is read as
    // it is, as the wounds' sheet (modes 6 and 7) is; Facial Animation's art by FaceArt.
    vec4 t = mode == 6 || mode == 7 || mode == 11 ? texture(_MainTex, uv) : FaceArt(_MainTex, uv, uvDx, uvDy);
    vec4 tint = uMaterial._Color * vColor;
    vec4 c;
    if (mode == 1)
    {
        if (t.a < 0.1)
            discard;
        c = t * tint;
    }
    else if (mode == 2)
    {
        vec4 m = FaceMask(_MaskTex, uv, uvDx, uvDy);
        m.rg *= clamp(m.a * 255.0, 0.0, 1.0);   // the game's MaskGate
        c = t * (m.r * tint + (1.0 - m.r)) * (m.g * uMaterial._ColorTwo + (1.0 - m.g));
        if (c.a < 0.5)
            discard;
    }
    else if (mode == 3)
    {
        c = t * tint * FaceMask(_MaskTex, uv, uvDx, uvDy);
    }
    else if (mode == 5)
    {
        c = vec4(tint.rgb, tint.a * t.a) * FaceMask(_MaskTex, uv, uvDx, uvDy);
    }
    else if (mode == 6)
    {
        if (vLocal.x < 0.0 || vLocal.x > 1.0 || vLocal.y < 0.0 || vLocal.y > 1.0)
            discard;
        c = t * tint;
        if (vColor.a < 0.99)
            c.rgb = ScarColour(t.rgb, vColor.rgb);
        // Faded where the skin turns away from the wound's way and its square is stretched over it (vUnder: 1 - the
        // skin's facing, SkinnedWounds.cs), so it wraps round a bend and goes before it smears, not cut off in a line.
        c.a *= 1.0 - smoothstep(WoundFadeFrom, WoundFadeGone, vUnder);
    }
    else if (mode == 7)
    {
        vec2 from = place - uMaterial._WoundAt.xy;   // a prosthetic eye's iris moves with the iris's shift
        vec2 local = vec2(dot(from, uMaterial._WoundAt.zw), dot(from, vec2(-uMaterial._WoundAt.w, uMaterial._WoundAt.z))) + 0.5;
        // The eye's shape read where the face layers read their art (uv, by _MainTex_ST, through which the engine turns its
        // textures the right way up), not at vUv, which read the masks upside down and clear.
        vec4 shape = texture(_MaskTex, uv);
        float onEye = smoothstep(0.3, 0.7, max(shape.a, texture(_MaskTwo, uv).a));
        if (uMaterial._Recolour > 0.5)
        {
            // The cell's strips, read at their middles (a sixth, a half and five sixths up), at the top mip, as they are
            // thin; across inset a little, so the next cell doesn't bleed in. The engine turns the sheet as for the art.
            // Only round its own iris: Facial Animation's iris texture holds both eyes' (each eye's layer takes its half by
            // its mask), so cut to its alpha alone this would cover the other eye too. They are some 4.7 radii apart, and an
            // iris's soft edge reaches about 1.5.
            float radii = length(local - 0.5) / IrisArtShare;
            if (radii > OwnIris)
                discard;
            vec4 cell = uMaterial._WoundCell;
            float blur = textureLod(_MainTex, Strip(cell, 0.5, 5.0 / 6.0), 0.0).r * BlurMost;
            // The iris's radius in face texture places: _WoundAt.z is IrisArtShare over it (FaceLayers.DrawEyeWounds).
            float radius = IrisArtShare / max(uMaterial._WoundAt.z, 1e-4);
            vec2 reach = blur * radius * uMaterial._MainTex_ST.zw;
            vec4 iris = shape;
            if (blur > 0.0)
            {
                iris += texture(_MaskTex, uv + vec2(reach.x, 0.0)) + texture(_MaskTex, uv - vec2(reach.x, 0.0))
                    + texture(_MaskTex, uv + vec2(0.0, reach.y)) + texture(_MaskTex, uv - vec2(0.0, reach.y))
                    + texture(_MaskTex, uv + reach * 0.7) + texture(_MaskTex, uv - reach * 0.7)
                    + texture(_MaskTex, uv + vec2(reach.x, -reach.y) * 0.7) + texture(_MaskTex, uv + vec2(-reach.x, reach.y) * 0.7);
                iris /= 9.0;
            }
            // Brightness of the art alone, not darkened by its own soft edge (the art's colours are not premultiplied).
            float bright = clamp(dot(iris.rgb, vec3(1.0 / 3.0)), 0.0, 1.0);
            vec4 ramp = textureLod(_MainTex, Strip(cell, bright, 1.0 / 6.0), 0.0);
            vec4 ring = textureLod(_MainTex, Strip(cell, radii * 0.5, 0.5), 0.0);
            c = vec4(ramp.rgb + ring.rgb * ring.a, ramp.a) * tint;
        }
        else
        {
            if (local.x < 0.0 || local.x > 1.0 || local.y < 0.0 || local.y > 1.0)
                discard;
            // The engine turns a texture upside down against a place worked out here (a mesh's UVs are turned with it), so
            // the square's place on the sheet is turned back; without it the eye took the sheet's top row, a stab wound.
            vec2 at = uMaterial._WoundCell.xy + local * uMaterial._WoundCell.zw;
            vec4 sprite = texture(_MainTex, vec2(at.x, 1.0 - at.y));
            c = sprite * tint;
            if (tint.a < 0.99)
                c.rgb = ScarColour(sprite.rgb, tint.rgb);
        }
        c.a *= onEye;
    }
    else if (mode == 8)
    {
        // Multiplied into what is under it (the MarusFaceShadow def): 1 where unshaded, _Color's shade where shaded, as
        // strong as _Color's alpha; not lit, as what it darkens already is.
        // Only where the cel shade (CelFace) has the face lit, so where the two meet they are one shadow of one tone, not
        // the hair's laid over the face's a second time.
        float celWeight;
        vec3 cel = CelFace(vUv, uMaterial._IsoSun.xyz, mode == 6 ? 0.0 : vLocal.x, celWeight);
        float tone = CelShadowTone().r;
        float lit = 1.0 - tone > 0.01 ? clamp((cel.r - tone) / (1.0 - tone), 0.0, 1.0) : 1.0;
        float shaded = HairShadow(place, p, placeDx, placeDy) * mix(1.0, lit, celWeight) * (1.0 - clamp(vLocal.x, 0.0, 1.0));   // gone at the patch's edge, as the cel shade
        // The face's own shadow's tone (CelShadowTone: its depth and warmth), so the two are one shade. It was _Color's
        // (ShadowShade, 0.82) scaled by the depth over HairShadowAtDepth, the tone the cel shadow had before it was made
        // deeper (0.66 at the default depth), so the face's lower shadow came out a fifth darker than the hair's (Maru,
        // Dec 12 2026). _Color's alpha still sets how strong it is.
        outColor = vec4(max(mix(vec3(1.0), CelShadowTone(), tint.a * shaded), vec3(0.0)), 1.0);
        return;
    }
    else if (mode == 10)
    {
        // The cheeks' blush, multiplied into what is under it (the MarusFaceShadow def), after the face layers: drawn under
        // them, the lid cover (skin-coloured round the eyes) painted over its top in a hard line.
        outColor = vec4(Blush(vUv), 1.0);
        return;
    }
    else if (mode == 11)
    {
        // A painted beard (FlatBeards.cs): red its tone, multiplied into the hair colour (shadows, strokes, the rim at the
        // ends); green its sheen, the hair colour lifted toward white, more for dark hair than light, so its highlights
        // show on black and dark brown hair, where a multiply alone left the beard one dark mass. Cut only where clear:
        // the stubble's shadow fades in from nothing, and a cut at 0.1 drew its edge as a line.
        if (t.a < 0.01)
            discard;
        float dark = 1.0 - dot(tint.rgb, vec3(0.299, 0.587, 0.114));
        vec3 lighter = tint.rgb + (vec3(1.0) - tint.rgb) * (BeardSheenLift + BeardSheenDark * dark);
        c = vec4(mix(tint.rgb * t.r, lighter, t.g), t.a * tint.a);
    }
    else if (mode == 4)
    {
        outColor = clamp(t * tint, 0.0, 1.0);
        return;
    }
    else
    {
        c = t * tint;
    }
    if ((cut & 4) != 0)
        c.a *= 1.0 - smoothstep(UnderFrom, UnderGone, vUnder);

    // The game's damage flash (HitFlash), as the head under it; the game does not flash its wound overlays.
    if (mode != 6 && mode != 7)
        c.gb *= 1.0 - uMaterial._IsoFlash;
    if (squash > 0.0)
    {
        float celWeight;
        vec3 cel = CelFace(vUv, uMaterial._IsoSun.xyz, mode == 6 ? 0.0 : vLocal.x, celWeight);
        float shade = smoothed ? smoothShade : ModelShade(BinNormal(n), uMaterial._IsoSun.xyz);
        // Mode 9 is the cel-shaded skin itself, laid over the head's own shading by its alpha.
        // Mode 11, a painted beard, is laid out round the jaw, not in the face's texture places, so it takes the head's own
        // shading, not the face's cel shade (worked out from those places).
        c.rgb *= mode == 9 ? cel : mode == 11 ? vec3(shade) : mix(vec3(shade), cel, celWeight);
        if (mode == 9)
            c.a *= celWeight;
    }
    else if (mode == 9)
        discard;
    outColor = c;
}
