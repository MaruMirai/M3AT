#version 450

// The chibi's smooth-shaded body (SkinnedFigure.cs, def MarusSmooth): IsoRim's own IsoRim.vert.glsl, copied from the
// installed IsoRim as it is, plus the mesh's vertex normal handed on to MarusSmooth.frag.glsl (vSmoothNormal) so the
// sun can be worked out per pixel from a normal that bends smoothly over the body instead of one per flat triangle,
// the GPU skinning, and an outline corner under the ground slid back over it (after the push), so the terrain doesn't
// cut the outline off at the feet. Keep the rest in step with IsoRim's file when it changes.
//
// IsoRim's notes on its vertex stage follow.
//
// IsoRim 3D view: vertex stage of the IsoRimSolid, IsoRimLitMark and IsoRimOutline defs. The game's
// SceneDefault.vert.glsl (same inputs and outputs) plus two adjustments that depend on where the
// camera looks from, so the baked meshes need no rebuild when it turns:
//
// 1. Wall end lines (texture coordinate z = 2 + face 0..3 for south, north, west, east). At an
//    outside corner both faces draw a line up the corner, meeting in one seamless line; the inner
//    edge of each (stored on the corner) moves into its face by its share of the full width, given
//    in uv.xy: half each when both faces are turned equally toward the camera, all of it on the one
//    face that shows when the other is turned away (the block's silhouette). z = 10..73: the same for
//    faces at any of the eight compass directions (gravship hull corner pieces).
// 2. Outline shells of moving models (_OutlinePush > 0): pushed straight away from the camera by
//    _OutlinePush (true cells), which hides the rims where one part's shell tucks into another
//    (hat crown, hair line, waist) without moving anything on screen. Trade-off: a part close in
//    front of a wall loses its outline where the wall is less than that far behind it.

layout(location = 0) in vec3 inPosition; // @vertex Position required
layout(location = 1) in vec3 inNormal;   // @vertex Normal optional @default = vec4(0.0, 1.0, 0.0, 0.0)
layout(location = 2) in vec4 inColor; // @vertex Color optional @default = vec4(1.0, 1.0, 1.0, 1.0)
layout(location = 3) in vec4 inUv0; // @vertex TexCoord0 optional @default = vec4(0.0, 0.0, 0.0, 0.0)
layout(location = 4) in vec4 inUv1; // @vertex TexCoord1 optional @default = vec4(0.0, 0.0, 0.0, 0.0)
// GPU skinning (SkinnedFigure's GpuSkinning.cs): a mesh posed on the graphics card carries its rest pose and, for each
// vertex, up to twelve bones that move it, packed one to a number as bone + weight / 2 (so a weight of 1 is still under
// the next bone), in texture coordinates 2 and 3 and the tangent. Zero is no bone; a mesh without them (posed by the
// CPU, or any other) is drawn as it is.
layout(location = 5) in vec4 inUv2; // @vertex TexCoord2 optional @default = vec4(0.0, 0.0, 0.0, 0.0)
layout(location = 6) in vec4 inUv3; // @vertex TexCoord3 optional @default = vec4(0.0, 0.0, 0.0, 0.0)
layout(location = 7) in vec4 inTangent; // @vertex Tangent optional @default = vec4(0.0, 0.0, 0.0, 0.0)

layout(push_constant) uniform Push { mat4 modelMatrix; } push;

// Instanced draws (DrawMeshInstanced: the same part of many doors, animals or people at once,
// PartBatches): the engine compiles this variant with INSTANCED and fills _InstanceTransforms with one
// matrix per copy. Binding 4 (2 is the glow texture); declared in IsoRimSolid.frag.glsl too, where the
// engine reads the material layout from.
#ifdef INSTANCED
layout(std430, set = 2, binding = 4) readonly buffer _InstanceTransforms
{
    mat4 instanceTransforms[];
};
#endif

// The pawn's bones for GPU skinning: each the top three rows of its matrix, model units (SkinnedFigure.BlockOf, one
// block per pawn). Binding 6 (4 is the instanced draws', 5 the roof texture); declared in MarusSmooth.frag.glsl too, where
// the engine reads the material layout from.
layout(std430, set = 2, binding = 6) readonly buffer _MarusBones
{
    vec4 marusBones[];
};

layout(location = 0) out vec4 vColor;
layout(location = 1) out vec2 vUv;
layout(location = 2) out vec3 vWorldPos;
layout(location = 3) out vec3 vNormal;
layout(location = 4) out vec3 vPosLocal;
layout(location = 5) out vec3 vSmoothNormal;   // drawn space (squashed); not normalised

layout(set = 0, binding = 0) uniform VertexUniforms
{
    mat4 ViewProj;
} uVertex;

// Must match IsoRimSolid.frag.glsl exactly (the layout is read from the fragment stage).
layout(set = 2, binding = 0) uniform MaterialUniforms
{
    vec4 _Color;      // @color @default = vec4(1.0, 1.0, 1.0, 1.0)
    vec4 _MainTex_ST; // @default = vec4(0.0, 0.0, 1.0, 1.0)
    float _LightMode; // @default = 0.0
    vec4 _IsoSun;     // global, no default: xyz = direction toward IsoRim's sun (or moon)
    vec4 _IsoView;    // global, no default: xyz = true-space direction toward the camera, w = Squash
    vec4 _IsoSky;     // global, no default: rgb = the game's sky light colour (the LightOverlay _Color)
    vec4 _IsoGlowMap; // global, no default: (origin x, origin z, 1/(W+1), 1/(H+1)) of the glow texture
    float _GlowMode;  // @default = 0.0
    float _MarkPass;  // @default = 0.0     1 on the light-pass materials (IsoRimLitMark*)
    float _OutlinePush; // @default = 0.0   vertex stage only (IsoRim.vert.glsl): moving outlines
    vec4 _IsoCellMap; // global, no default: (origin x, origin z, W, H) of the cell texture (IsoCellMap)
    vec4 _IsoLevel;   // global, no default: x = the map's ground height in cells, y = what is left of a cut wall
    vec4 _IsoFloorGlow; // global, no default: stacked floors (Floors.GlowFloors): x = floors above the ground, y = storey height (true cells), z = rows from one floor to the next, w = 1 + the highest floor drawn solid (the slab clip); 0 without floors
    vec4 _IsoRoof;    // global, no default: roof and fog clipping (RoofClip): x = bits 1 roofs, 2 the fog, 4 slabs, y = wall height, z = Rise, w = Pitch
    vec4 _IsoEye;     // global, no default: xyz = the eye in drawn space, w = 1 with a perspective camera (View3D)
    vec4 _IsoSee;     // global, no default: see-through while building (BuildSee): x, y = the pointer (drawn x, z), z = the viewed floor's height (true cells), w = coverage at the pointer (0 = off)
    vec4 _IsoSee2;    // global, no default: x = radius of full coverage, y = radius where it ends (cells), z = dither cell (pixels)
    float _IsoOwnerFloor; // @default = 0.0   per draw (RoofClip.FloorBlock): 1 + the floor a moving model stands on; 0 = not given
} uMaterial;

// ---- Step 7: the cut-away in the vertex stage (C# ShaderCut, Source\ShaderCut.cs). IsoRim's walls, damage,
// trees and roofs layers carry in texture coordinate 1 the cell a vertex belongs to (x + 0.5, z + 0.5) and what may
// happen to it (z, flags); the map's cell texture (IsoCellMap) says, per cell, the full top height (r, g), how far the
// cell's block is cut down (b) and whether its tree is thinned (a & 1) or its roof open (a & 2). _IsoLevel.y = the part
// of a cut wall that is left (cutHeight).
layout(set = 2, binding = 3) uniform sampler2D _IsoCellTex;

const ivec2 CutDirs[9] = ivec2[9](ivec2(0, 0), ivec2(0, -1), ivec2(0, 1), ivec2(-1, 0), ivec2(1, 0),
                                  ivec2(-1, -1), ivec2(1, -1), ivec2(-1, 1), ivec2(1, 1));
const float CutFoot = 0.06;   // cells: below this nothing moves (the dark line along the ground)

vec4 CutCell(ivec2 c)
{
    ivec2 size = ivec2(uMaterial._IsoCellMap.zw);
    c -= ivec2(floor(uMaterial._IsoCellMap.xy + 0.5));
    if (c.x < 0 || c.y < 0 || c.x >= size.x || c.y >= size.y)
    {
        return vec4(0.0);
    }
    return texelFetch(_IsoCellTex, ivec2(c.x, size.y - 1 - c.y), 0);   // rows stored north first
}

float CutFull(vec4 t)
{
    return (round(t.r * 255.0) * 256.0 + round(t.g * 255.0)) / 4096.0;
}

float CutTop(vec4 t, float cut)
{
    return CutFull(t) * (1.0 - (1.0 - uMaterial._IsoLevel.y) * cut);
}

// False: the vertex is hidden (a leaf of a thinned tree, an open roof, a side against a block that is not lower).
// Otherwise a vertex of a cut block above CutFoot is pressed down so the top lands at the cut height (and a textured
// side's v follows, so the pattern is cut off rather than squeezed, as when the wall was baked lower).
bool CutAway(inout vec3 pos, inout vec2 uv)
{
    int flags = int(inUv1.z + 0.5);
    if (flags == 0 || uMaterial._IsoCellMap.z < 1.0)
    {
        return true;
    }
    ivec2 own = ivec2(floor(inUv1.xy));
    vec4 o = CutCell(own);
    int bits = int(round(o.a * 255.0));
    if ((flags & 64) != 0 && (bits & 1) != 0)
        return false;
    if ((flags & 128) != 0 && (bits & 1) == 0)
        return false;
    if ((flags & 256) != 0 && (bits & 2) != 0)
        return false;
    float cut = o.b;
    int second = (flags >> 9) & 15;
    if (second != 0)
    {
        cut = max(cut, CutCell(own + CutDirs[second]).b);
    }
    float full = CutFull(o);
    if ((flags & 65536) != 0 && cut > 0.0)
        return false;   // (Api 11) a wall top's crown (WallTops.cs, ShaderCut.Crown): hidden while its wall is cut down
    int cond = (flags >> 1) & 15;
    if (cond != 0)
    {
        vec4 n = CutCell(own + CutDirs[cond]);
        if (CutTop(n, n.b) >= CutTop(o, cut) - 0.01)
            return false;
    }
    float squash = uMaterial._IsoView.w;
    if ((flags & 1) != 0 && cut > 0.0 && full > CutFoot + 0.01 && squash > 0.0)
    {
        float yc = pos.y * squash - uMaterial._IsoLevel.x;
        if (yc > CutFoot)
        {
            float s = max(0.0, (full * uMaterial._IsoLevel.y - CutFoot) / (full - CutFoot));
            float yn = mix(yc, CutFoot + (yc - CutFoot) * s, cut);
            if ((flags & 32) != 0)
                uv.y *= yn / yc;
            pos.y = (yn + uMaterial._IsoLevel.x) / squash;
        }
    }
    return true;
}


// ---- Roof clipping (Source\RoofClip.cs): which cell's roof clips this vertex (texture coordinate 1 flags: 8192 =
// baked, the cell in x, y and the mesh position already in that cell's map space; 16384 = a moving model, the cell
// where the matrix puts the origin) and where the vertex is in that roof's space (x, true height, z, on the owner's
// floor). Handed to IsoRimSolid.frag.glsl in vNormal (x = 4, y z = the cell) and vPosLocal, which it reads only then.
bool RoofSpace(vec3 local, vec3 world, vec3 origin, out vec2 owner, out vec3 roofPos)
{
    owner = vec2(0.0);
    roofPos = local;
    float squash = uMaterial._IsoView.w;
    if (uMaterial._IsoRoof.x < 0.5 || squash <= 0.0)
        return false;
    int flags = int(inUv1.z + 0.5);
    if ((flags & 8192) != 0)
    {
        owner = inUv1.xy;
        roofPos = vec3(local.x, local.y * squash - uMaterial._IsoLevel.x, local.z);
        return true;
    }
    if ((flags & 16384) != 0)
    {
        // Stacked floors (Floors.GlowFloors): a thing on floor k is clipped in that floor's rows (further north, as the
        // light pass reads them). k is the floor of the cell the thing stands in, given per draw (_IsoOwnerFloor,
        // DynamicModels.Submit); only without it is it guessed from the height of the model's origin, which a pose
        // can put under the floor (a work stroke's dip, a lying animal) or above the next one (a tall animal's parts).
        vec4 fg = uMaterial._IsoFloorGlow;
        float k = 0.0;
        if (fg.x > 0.5 && fg.y > 0.0)
            k = uMaterial._IsoOwnerFloor > 0.5 ? clamp(uMaterial._IsoOwnerFloor - 1.0, 0.0, fg.x)
                : clamp(floor((origin.y * squash - uMaterial._IsoLevel.x + 0.01) / fg.y), 0.0, fg.x);
        owner = vec2(origin.x, origin.z + k * fg.z);
        roofPos = vec3(world.x, world.y * squash - uMaterial._IsoLevel.x - k * fg.y, world.z + k * fg.z);
        return true;
    }
    return false;
}

// One packed bone of a vertex (GPU skinning): its share of where the bone takes the rest place at and the normal. A
// pinned hem point's (PinnedHems.cs: edge not 0) is of its body edge's first end, or of its second if 128 is added to
// it; each end's bones' turns of the edge are added up apart, and the second end's shares, which are how far along the
// edge the point is.
void Influence(float packed, vec4 at, vec3 normal, bool pinned, vec3 edge, inout vec3 moved, inout vec3 turned,
    inout float total, inout vec3 turnA, inout vec3 turnB, inout float along)
{
    if (packed <= 0.0)
    {
        return;
    }
    bool second = packed >= 128.0;
    float bone = floor(packed);
    float w = (packed - bone) * 2.0;
    int o = 3 * (int(bone) - (second ? 128 : 0));
    vec4 r0 = marusBones[o], r1 = marusBones[o + 1], r2 = marusBones[o + 2];
    moved += vec3(dot(r0, at), dot(r1, at), dot(r2, at)) * w;
    turned += vec3(dot(r0.xyz, normal), dot(r1.xyz, normal), dot(r2.xyz, normal)) * w;
    total += w;
    if (pinned)
    {
        vec3 turn = vec3(dot(r0.xyz, edge), dot(r1.xyz, edge), dot(r2.xyz, edge)) * w;
        if (second)
        {
            turnB += turn;
            along += w;
        }
        else
        {
            turnA += turn;
        }
    }
}

// Poses the vertex and its normal by its bones, as SkinnedFigure.Pose does on the CPU (the normal left unnormalised, as
// there); left as it is with none. A pinned hem point carries its body edge in texture coordinate 1's fourth place
// (PinnedHems.cs, PinPacked: eight bits a part, steps of 0.0015 cells, 128 for none), and is moved onto it.
void Skin(inout vec3 pos, inout vec3 normal)
{
    vec4 at = vec4(pos, 1.0);
    vec3 moved = vec3(0.0), turned = vec3(0.0), turnA = vec3(0.0), turnB = vec3(0.0), edge = vec3(0.0);
    float total = 0.0, along = 0.0;
    bool pinned = inUv1.w > 0.5;
    if (pinned)
    {
        uint e = uint(inUv1.w + 0.5);
        edge = (vec3(float(e & 255u), float((e >> 8) & 255u), float((e >> 16) & 255u)) - 128.0) * 0.0015;
    }
    Influence(inUv2.x, at, normal, pinned, edge, moved, turned, total, turnA, turnB, along);
    Influence(inUv2.y, at, normal, pinned, edge, moved, turned, total, turnA, turnB, along);
    Influence(inUv2.z, at, normal, pinned, edge, moved, turned, total, turnA, turnB, along);
    Influence(inUv2.w, at, normal, pinned, edge, moved, turned, total, turnA, turnB, along);
    Influence(inUv3.x, at, normal, pinned, edge, moved, turned, total, turnA, turnB, along);
    Influence(inUv3.y, at, normal, pinned, edge, moved, turned, total, turnA, turnB, along);
    Influence(inUv3.z, at, normal, pinned, edge, moved, turned, total, turnA, turnB, along);
    Influence(inUv3.w, at, normal, pinned, edge, moved, turned, total, turnA, turnB, along);
    Influence(inTangent.x, at, normal, pinned, edge, moved, turned, total, turnA, turnB, along);
    Influence(inTangent.y, at, normal, pinned, edge, moved, turned, total, turnA, turnB, along);
    Influence(inTangent.z, at, normal, pinned, edge, moved, turned, total, turnA, turnB, along);
    Influence(inTangent.w, at, normal, pinned, edge, moved, turned, total, turnA, turnB, along);
    if (total > 0.0)
    {
        pos = moved - turnA * along + turnB * (1.0 - along);
        normal = turned;
    }
}

void main()
{
    vec3 pos = inPosition;
    vec3 normal = inNormal;
    Skin(pos, normal);
    vec2 uv = inUv0.xy;
    bool keep = CutAway(pos, uv);
#ifdef INSTANCED
    mat4 model = instanceTransforms[gl_InstanceIndex];
#else
    mat4 model = push.modelMatrix;
#endif
    vec4 world = model * vec4(pos, 1.0);
    vec2 roofOwner;
    vec3 roofPos;
    bool roofClip = RoofSpace(pos, world.xyz, model[3].xyz, roofOwner, roofPos);
    vec3 toCamera = uMaterial._IsoView.xyz;
    float squash = uMaterial._IsoView.w;

    float code = inUv0.z;
    if (code > 1.5 && code < 5.5)
    {
        int f = int(code - 1.5);   // 0 south, 1 north, 2 west, 3 east
        vec2 n = f == 0 ? vec2(0.0, -1.0) : (f == 1 ? vec2(0.0, 1.0) : (f == 2 ? vec2(-1.0, 0.0) : vec2(1.0, 0.0)));
        vec2 along = inUv0.xy;                 // into the face from the corner, full line width long
        float share = 0.5;
        float lv = length(toCamera.xz);
        float la = length(along);
        if (lv > 1e-4 && la > 1e-6)
        {
            vec2 v = toCamera.xz / lv;
            float mine = max(0.0, dot(n, v));
            float other = max(0.0, dot(-along / la, v));   // the block's end face round the corner
            share = mine + other > 1e-4 ? mine / (mine + other) : 0.5;
        }
        world.xz += along * share;
    }
    else if (code > 9.5 && code < 73.5)
    {
        // The same for a corner line between faces at any of the eight compass directions (gravship hull
        // corner pieces, Gravship.cs: a diagonal face meeting a straight one): z = 10 + 8 * this face + the
        // face round the corner, each 0..7 = east, north-east, north, ... counter-clockwise seen from above.
        int k = int(code - 9.5);
        int ka = k / 8;
        vec2 n = vec2(cos(float(ka) * 0.78539816), sin(float(ka) * 0.78539816));
        vec2 o = vec2(cos(float(k - ka * 8) * 0.78539816), sin(float(k - ka * 8) * 0.78539816));
        vec2 along = inUv0.xy;
        float share = 0.5;
        float lv = length(toCamera.xz);
        if (lv > 1e-4)
        {
            vec2 v = toCamera.xz / lv;
            float mine = max(0.0, dot(n, v));
            float other = max(0.0, dot(o, v));
            share = mine + other > 1e-4 ? mine / (mine + other) : 0.5;
        }
        world.xz += along * share;
    }

    float pushBy = uMaterial._OutlinePush;
    if (pushBy > 0.0 && squash > 0.0)
    {
        vec4 eye = uMaterial._IsoEye;
        if (eye.w > 0.5)
        {
            // Perspective: along the ray from the eye, which alone leaves the point where it is on screen (a push
            // along the view direction moved the shell aside, a dark ghost beside a close figure).
            vec3 ray = world.xyz - eye.xyz;
            vec3 t = vec3(ray.x, ray.y * squash, ray.z);
            if (dot(t, t) > 1e-8)
            {
                t = normalize(t) * pushBy;
                world.xyz += vec3(t.x, t.y / squash, t.z);
            }
        }
        else
        {
            world.xyz -= vec3(toCamera.x, toCamera.y / squash, toCamera.z) * pushBy;
        }

        // An outline corner under the ground (the shell round the feet, more so once pushed back) would be hidden by
        // the terrain, cutting the outline off at the soles. Slid back toward the eye along its own ray, which leaves it
        // where it is on screen, until it is OutlineOverGround over the ground: in front of the terrain there, and still
        // under IsoRim's water sheet (0.012 cells up), so a wading figure's sunk legs keep theirs hidden.
        const float OutlineOverGround = 0.006;   // true cells over the map's ground height
        float floorY = (uMaterial._IsoLevel.x + OutlineOverGround) / squash;   // drawn space
        if (world.y < floorY)
        {
            if (eye.w > 0.5)
            {
                if (eye.y > floorY)
                {
                    float s = (eye.y - floorY) / (eye.y - world.y);
                    world.xyz = eye.xyz + (world.xyz - eye.xyz) * s;
                }
            }
            else if (toCamera.y > 1e-4)
            {
                world.xyz += vec3(toCamera.x, toCamera.y / squash, toCamera.z) * ((floorY - world.y) * squash / toCamera.y);
            }
        }
    }

    gl_Position = keep ? uVertex.ViewProj * world : vec4(2.0, 2.0, 0.5, 1.0);   // hidden: outside the view, all corners alike

    vPosLocal = roofClip ? roofPos : pos;
    vColor = inColor;
    vUv = uv;
    vWorldPos = world.xyz;
    // See-through while building (BuildSee, ShaderCut.See = bit 15): vNormal.x + 10 tells IsoRimSolid.frag.glsl.
    bool see = (int(inUv1.z + 0.5) & 32768) != 0;
    vNormal = roofClip ? vec3(see ? 14.0 : 4.0, roofOwner) : (see ? vec3(10.0, 0.0, 0.0) : normal);
    // The matrix is the squash times a turn and an even scale (DynamicModels.DrawParts), so the normal turns with the
    // model as it is; the fragment stage undoes the squash.
    vSmoothNormal = mat3(model) * normal;
}
