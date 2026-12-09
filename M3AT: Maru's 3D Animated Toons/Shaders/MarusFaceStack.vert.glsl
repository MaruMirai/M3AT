#version 450

// MarusFace.vert.glsl with the pawn's bones at binding 17, for MarusFaceStack.frag.glsl (FaceLayers.DrawStacked). Keep
// the two in step.

// Facial Animation's face layers on the chibi's head (FaceLayers.cs): the game's Transparent.vert.glsl plus the world
// position, which the fragment stage needs to find the head facet's direction (as IsoRimSolid.frag.glsl does), and the
// mesh normal for the smooth shade (as MarusSmooth.vert.glsl; zero-length when the patch has none), and the texture
// place's second pair (the wound's own square, Wounds.cs).
// Taken from the IsoRim Nals Experimentals Patch (IsoRimNalsFace.vert.glsl).

layout(location = 0) in vec3 inPosition; // @vertex Position required
layout(location = 1) in vec3 inNormal;   // @vertex Normal optional @default = vec4(0.0, 0.0, 0.0, 0.0)
layout(location = 2) in vec4 inColor; // @vertex Color optional @default = vec4(1.0, 1.0, 1.0, 1.0)
layout(location = 3) in vec4 inUv0; // @vertex TexCoord0 optional @default = vec4(0.0, 0.0, 0.0, 0.0)
// The roof clip tag (xyz, IsoRim's) and how far the patch turns under there (w, FaceLayers.UnderOf; 0 on meshes without it).
layout(location = 4) in vec4 inUv1; // @vertex TexCoord1 optional @default = vec4(0.0, 0.0, 0.0, 0.0)
// GPU skinning of the face patch (SkinnedFigure's FaceOnGpu), as MarusSmooth.vert.glsl skins the body: up to twelve bones
// a vertex, packed one to a number as bone + weight / 2, in texture coordinates 2 and 3 and the tangent (those of the body
// vertex the face vertex was made from). Zero is no bone; a mesh without them (a wound decal, a patch posed on the CPU,
// the baked frames' faces) is drawn as it is.
layout(location = 5) in vec4 inUv2; // @vertex TexCoord2 optional @default = vec4(0.0, 0.0, 0.0, 0.0)
layout(location = 6) in vec4 inUv3; // @vertex TexCoord3 optional @default = vec4(0.0, 0.0, 0.0, 0.0)
layout(location = 7) in vec4 inTangent; // @vertex Tangent optional @default = vec4(0.0, 0.0, 0.0, 0.0)

layout(push_constant) uniform Push { mat4 modelMatrix; } push;

layout(location = 0) out vec4 vColor;
layout(location = 1) out vec2 vUv;
layout(location = 2) out vec3 vWorldPos;
layout(location = 3) out vec3 vSmoothNormal;   // drawn space (squashed); not normalised
layout(location = 4) out vec2 vLocal;   // a wound's place in its own square, 0 .. 1 (zero for the face layers)
layout(location = 5) out float vUnder;   // how far the patch turns under here (FaceLayers.UnderOf)
// The model's own axes where this vertex is posed, drawn space: the head's frame, for the face's cel shade (FaceShading.cs),
// as MarusFace.vert.glsl.
layout(location = 6) out vec3 vAxisX;
layout(location = 7) out vec3 vAxisY;
layout(location = 8) out vec3 vAxisZ;

layout(set = 0, binding = 0) uniform VertexUniforms
{
    mat4 ViewProj;
} uVertex;

// The pawn's bones: each the top three rows of its matrix, model units (FaceLayers.BlockFor, from SkinnedFigure.BlockOf's).
// Binding 17, after MarusFaceStack.frag.glsl's sixteen textures; declared there too, where the engine reads the material layout from.
layout(std430, set = 2, binding = 17) readonly buffer _MarusBones
{
    vec4 marusBones[];
};

// One packed bone of a vertex: its share of where the bone takes the rest place at and the normal (MarusSmooth.vert.glsl's).
void Influence(float packed, vec4 at, vec3 normal, inout vec3 moved, inout vec3 turned, inout float total, inout mat3 axes)
{
    if (packed <= 0.0)
    {
        return;
    }
    float bone = floor(packed);
    float w = (packed - bone) * 2.0;
    int o = 3 * int(bone);
    vec4 r0 = marusBones[o], r1 = marusBones[o + 1], r2 = marusBones[o + 2];
    moved += vec3(dot(r0, at), dot(r1, at), dot(r2, at)) * w;
    turned += vec3(dot(r0.xyz, normal), dot(r1.xyz, normal), dot(r2.xyz, normal)) * w;
    axes += mat3(r0.x, r1.x, r2.x, r0.y, r1.y, r2.y, r0.z, r1.z, r2.z) * w;   // columns: where x, y and z go
    total += w;
}

// Poses the vertex and its normal by its bones, as SkinnedFigure does the patch on the CPU; left as it is with none.
void Skin(inout vec3 pos, inout vec3 normal, out mat3 frame)
{
    vec4 at = vec4(pos, 1.0);
    vec3 moved = vec3(0.0), turned = vec3(0.0);
    mat3 axes = mat3(0.0);
    float total = 0.0;
    Influence(inUv2.x, at, normal, moved, turned, total, axes);
    Influence(inUv2.y, at, normal, moved, turned, total, axes);
    Influence(inUv2.z, at, normal, moved, turned, total, axes);
    Influence(inUv2.w, at, normal, moved, turned, total, axes);
    Influence(inUv3.x, at, normal, moved, turned, total, axes);
    Influence(inUv3.y, at, normal, moved, turned, total, axes);
    Influence(inUv3.z, at, normal, moved, turned, total, axes);
    Influence(inUv3.w, at, normal, moved, turned, total, axes);
    Influence(inTangent.x, at, normal, moved, turned, total, axes);
    Influence(inTangent.y, at, normal, moved, turned, total, axes);
    Influence(inTangent.z, at, normal, moved, turned, total, axes);
    Influence(inTangent.w, at, normal, moved, turned, total, axes);
    frame = mat3(1.0);
    if (total > 0.0)
    {
        pos = moved;
        normal = turned;
        frame = axes;
    }
}

void main()
{
    vec3 pos = inPosition;
    vec3 normal = inNormal;
    mat3 frame;
    Skin(pos, normal, frame);
    vec4 world = push.modelMatrix * vec4(pos, 1.0);
    gl_Position = uVertex.ViewProj * world;
    vColor = inColor;
    vUv = inUv0.xy;
    vWorldPos = world.xyz;
    vSmoothNormal = mat3(push.modelMatrix) * normal;
    vLocal = inUv0.zw;
    vUnder = inUv1.w;
    mat3 model = mat3(push.modelMatrix);
    vAxisX = model * frame[0];
    vAxisY = model * frame[1];
    vAxisZ = model * frame[2];
}
