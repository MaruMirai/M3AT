#version 450

// The screen-space outline (ScreenOutlines.cs, def MarusEdge): drawn over a box round each figure (and each weapon it
// holds) after its parts have written their codes into the picture's alpha (defs MarusOutlineId*, queue 2455). It reads
// the picture as it is then (scene grab MarusEdge) and the scene depth IsoRim copies at its ambient occlusion's grab
// (_IsoSceneDepth, reverse-Z: 1 near, 0 nothing drawn; copied at 2450, and nothing between writes depth).
//
// A part's code: 2 + 8 * the figure's code slot this frame (0..30) + its kind (0 skin, 1 weapon, 2 hair, 3..7 garments),
// over 255; anything else (alpha 1, as the picture is everywhere else) is no part. A pixel is outline where, within the line's width round it, there is a pixel of
// another part (another figure, or the weapon over the body, or the body over the weapon) nearer the camera than this
// pixel: so the line goes round the outside of each part, open meshes and thin ones too, with no shell to push out, and
// over the part's own faces only with the self-outline on (_EdgeTune.z), where one place of it is that much nearer than
// the one beside it (an arm across the chest), as IsoRim's outlines go over its figures. That step is measured from the
// surface this pixel lies on carried on at its own slope (_EdgeSelf.z), not from this pixel's depth: a forearm pointing
// at the camera gets nearer all along itself, and measured from the pixel it outlined itself in a blot; carried on, only a
// real step (or a fold) is. The self-outline has its own width and shade (_EdgeSelf.x, .y). Its width is the part's kind's (cells, as many pixels as a cell is at that part's
// depth), inside one figure the thinner of the two kinds', and at least one pixel. Its colour is those nearer pixels' mean
// colour times the line's shade, as the shell outline's is the part's colour times it; off the figure its depth theirs, so
// what is drawn later behind the figure (a plant card, a sprite) stays behind its line, and over a part that part's own,
// so the face layers still go over it. Every other pixel is written back as it was
// with alpha 1 and its own depth; the pass also clears stencil bit 64, which the part pass set.
//
// With the lines at clothes' and hair's edges on (_EdgeSeam.x > 0), a figure's skin, hair and garments (five codes in
// turn) are parts of their own (ScreenOutlines.cs CodeOf). Where two of them meet, the farther side is drawn as a line when the other stands in front of its surface carried on (as the self-outline's
// step is measured) by _EdgeSeam.x, which is nearly nothing: a neckline lying on the skin gets its line, which no step
// would find. It takes the self-outline's width, limit and shade.

layout(location = 0) flat in float vBoxW;

layout(location = 0) out vec4 outColor;

layout(set = 2, binding = 0) uniform MaterialUniforms
{
    vec4 _EdgeProj;   // @default = vec4(1.0, 1.0, 0.01, 0.5)   the camera's projection: m00, m11, m22, m23
    vec4 _EdgeWidth;  // @default = vec4(0.03, 0.015, 1.0, 0.3)   cells: the figure's line, a weapon's; perspective (1); the line's shade
    vec4 _EdgeShape;  // @default = vec4(8.0, 2.0, 10.0, 1.0)   the quick look's points a ring and rings; the full search's most rings; 1: the quick look counts only nearer parts
    vec4 _EdgeTune;   // @default = vec4(10.0, 0.01, 0.0, 0.0)   the most pixels looked round; cells nearer a part must be to draw over another; cells nearer a part must be to draw over itself (0: never, the silhouette); 1: no quick look first
    vec4 _EdgeSelf;   // @default = vec4(0.03, 0.3, 1.0, 0.0)   the self-outline's width (cells) and shade; 1: its step measured from this pixel's surface carried on at its slope, 0: from this pixel's depth; its widest in pixels at 1080 rows (0: only the reach's limit)
    vec4 _EdgeSeam;   // @default = vec4(0.0, 0.0, 0.0, 0.0)   cells one of a figure's skin, clothes and hair must stand in front of another for a line at their edge (0: off); cells past which two garments meeting go by depth, nearer than which the inner one (the lower code) takes the line; 1: hair's edges too (0: hair is one part with whatever it meets)
} u;

layout(set = 2, binding = 1) uniform sampler2D _GrabMarusEdge;
layout(set = 2, binding = 2) uniform sampler2D _IsoSceneDepth;

ivec2 gSize;
ivec2 gHere;
float gDepthHere;
vec2 gSlope;   // the scene depth's change a pixel across and up on this pixel's own surface (0 with no slope used)

// This pixel's surface's slope in the scene depth, which is even across the screen on a flat face in either projection.
// Each way the gentler of the two one-sided steps is taken, so a pixel at the edge of a part takes its slope from its own
// side, not from the step to what is beside it.
float SlopeOf(ivec2 a, ivec2 b)
{
    float da = texelFetch(_IsoSceneDepth, clamp(a, ivec2(0), gSize - 1), 0).r;
    float db = texelFetch(_IsoSceneDepth, clamp(b, ivec2(0), gSize - 1), 0).r;
    float back = da > 0.0 ? gDepthHere - da : 1e9;
    float on = db > 0.0 ? db - gDepthHere : 1e9;
    float s = abs(back) <= abs(on) ? back : on;
    return abs(s) < 1e8 ? s : 0.0;
}

// The part a pixel's alpha names: 0 none, else its code (2..249).
int PartOf(float a)
{
    int v = int(round(a * 255.0));
    return v >= 2 && v < 255 ? v : 0;
}

bool IsWeapon(int code)
{
    return ((code - 2) & 7) == 1;
}

// The figure's slot a code is in.
int FigureOf(int code)
{
    return (code - 2) >> 3;
}

bool IsGarment(int code)
{
    return ((code - 2) & 7) >= 3;
}


bool IsHair(int code)
{
    return ((code - 2) & 7) == 2;
}

// With hair's lines off (_EdgeSeam.z 0), hair and what it meets in its own figure (skin or a garment, not a weapon) are
// one part, as before there were seam lines: only the self-outline's step draws between them.
bool SamePart(int a, int b)
{
    return a == b || (u._EdgeSeam.z < 0.5 && a != 0 && b != 0 && (IsHair(a) || IsHair(b)) && !IsWeapon(a) && !IsWeapon(b)
        && FigureOf(a) == FigureOf(b));
}

// Two different parts of one figure's own (skin, hair, garments; not a weapon): their edge is a seam line.
bool IsSeam(int a, int b)
{
    return u._EdgeSeam.x > 0.0 && a != 0 && b != 0 && !SamePart(a, b) && !IsWeapon(a) && !IsWeapon(b) && FigureOf(a) == FigureOf(b);
}

// Camera-space z (cells; the camera looks down -z, so nearer is larger), as IsoRim's ambient occlusion works it out.
float ViewZ(float d)
{
    if (d <= 0.0)
    {
        return -1e6;
    }
    if (u._EdgeWidth.z > 0.5)
    {
        return -u._EdgeProj.w / (d + u._EdgeProj.z);
    }
    return (d - u._EdgeProj.w) / u._EdgeProj.z;
}

// Pixels a cell is across, at camera-space z (perspective) or anywhere (orthographic).
float PixelsPerCell(float z)
{
    float across = 0.5 * float(gSize.y) * abs(u._EdgeProj.y);
    return u._EdgeWidth.z > 0.5 ? across / max(-z, 0.05) : across;
}

float WidthOf(int code)
{
    return IsWeapon(code) ? u._EdgeWidth.y : u._EdgeWidth.x;
}

// Cells the same part at pixel q (at camera-space z) stands in front of this pixel's surface carried on to q.
float SelfStep(ivec2 q, float z, float zHere)
{
    if (u._EdgeSelf.z < 0.5)
    {
        return z - zHere;
    }
    // Kept in the depth's range: a surface seen nearly edge on would be carried behind the far plane or past the camera.
    float d = clamp(gDepthHere + dot(gSlope, vec2(q - gHere)), 1e-6, 1.0);
    return z - ViewZ(d);
}

void main()
{
    gSize = textureSize(_GrabMarusEdge, 0);
    ivec2 p = clamp(ivec2(gl_FragCoord.xy), ivec2(0), gSize - 1);
    vec4 here = texelFetch(_GrabMarusEdge, p, 0);
    float depthHere = texelFetch(_IsoSceneDepth, p, 0).r;
    int partHere = PartOf(here.a);
    float zHere = ViewZ(depthHere);
    gHere = p;
    gDepthHere = depthHere;
    gSlope = vec2(0.0);
    bool selfOn = u._EdgeTune.z > 0.0;
    bool seamOn = u._EdgeSeam.x > 0.0;
    if ((selfOn || seamOn) && partHere != 0 && u._EdgeSelf.z > 0.5)
    {
        gSlope = vec2(SlopeOf(p - ivec2(1, 0), p + ivec2(1, 0)), SlopeOf(p - ivec2(0, 1), p + ivec2(0, 1)));
    }

    // How far round to look: the wider kind's width at the box's middle, with room for parts nearer than that.
    float boxPixels = u._EdgeWidth.z > 0.5 ? 0.5 * float(gSize.y) * abs(u._EdgeProj.y) / max(vBoxW, 0.05)
        : 0.5 * float(gSize.y) * abs(u._EdgeProj.y);
    // The most is _EdgeTune.x pixels at 1080 rows, as many more as the picture is taller. Past Rings rings they are
    // spaced out (and the directions round each with them), so the lines' edges step by that much on a large screen
    // close up, but a pixel never looks at more than about Rings * 32 others.
    int Rings = max(1, int(u._EdgeShape.z + 0.5));
    float most = u._EdgeTune.x * max(1.0, float(gSize.y) / 1080.0);
    float widest = max(max(u._EdgeWidth.x, u._EdgeWidth.y), selfOn || seamOn ? u._EdgeSelf.x : 0.0);
    int reach = int(clamp(ceil(widest * boxPixels * 1.25), 1.0, most));
    int step = max(1, (reach + Rings - 1) / Rings);

    // Most pixels of a box are well inside one part or well clear of every part, and the full search below (up to
    // Rings * 32 pixels looked at) finds nothing there; close up that was most of the screen and nearly doubled the
    // frame. So first a few pixels on rings out to the reach (_EdgeShape: two of eight, turned against each other): only if
    // one of them is another part (or none, beside a part), or with the self-outline on the same part at a depth that far
    // off, is the full search made. A part small and thin enough to fall between them all (the very tip of a barrel)
    // can lose a little of its line. _EdgeTune.w 1 makes the full search everywhere (the autotest's comparison).
    bool look = u._EdgeTune.w > 0.5;
    if (!look)
    {
        int ProbeDirs = max(4, int(u._EdgeShape.x + 0.5));
        bool nearerOnly = u._EdgeShape.w > 0.5;
        int probeRings = max(1, int(u._EdgeShape.y + 0.5));
        for (int k = 0; k < probeRings && !look; k++)
        {
            // from the reach in to a quarter of it
            float radius = max(1.0, float(reach) * (probeRings == 1 ? 1.0 : 1.0 - 0.75 * float(k) / float(probeRings - 1)));
            for (int i = 0; i < ProbeDirs && !look; i++)
            {
                float a = 6.2831853 * (float(i) + float(k) / float(probeRings)) / float(ProbeDirs);
                ivec2 q = clamp(p + ivec2(round(vec2(cos(a), sin(a)) * radius)), ivec2(0), gSize - 1);
                int part = PartOf(texelFetch(_GrabMarusEdge, q, 0).a);
                if (nearerOnly)
                {
                    // Only what can put a line here: a part nearer than this pixel (never the ground or sky, so the band
                    // just inside a part's own edge, where the line is outside, has no full search), or with the
                    // self-outline the same part nearer by half its step.
                    if (part != 0 && (!SamePart(part, partHere) || u._EdgeTune.z > 0.0))
                    {
                        float z = ViewZ(texelFetch(_IsoSceneDepth, q, 0).r);
                        look = IsSeam(partHere, part) ? (IsGarment(partHere) && IsGarment(part)
                                ? SelfStep(q, z, zHere) >= u._EdgeSeam.y || (partHere < part && SelfStep(q, z, zHere) > -u._EdgeSeam.y)
                                : SelfStep(q, z, zHere) > -u._EdgeSeam.x)
                            : !SamePart(part, partHere) ? z > zHere : SelfStep(q, z, zHere) >= 0.5 * u._EdgeTune.z;
                    }
                }
                else if (!SamePart(part, partHere))
                {
                    look = true;
                }
                else if (part != 0 && u._EdgeTune.z > 0.0
                    && abs(SelfStep(q, ViewZ(texelFetch(_IsoSceneDepth, q, 0).r), zHere)) >= 0.5 * u._EdgeTune.z)
                {
                    look = true;   // a step a self-outline may be drawn for
                }
            }
        }
    }

    vec3 sum = vec3(0.0);
    float count = 0.0;
    float nearest = -1e9, nearestDepth = depthHere;
    float seamDepth = 0.0;   // the nearest depth of a part this pixel is a seam line for (reverse-Z: larger is nearer)
    for (int r = 1; look && r <= reach && count == 0.0; r = (r == 1 && step > 1 ? step : r + step))
    {
        int dirs = clamp(int(6.2831853 * float(r) / float(step) + 0.5), 8, 32);
        for (int i = 0; i < dirs; i++)
        {
            float a = 6.2831853 * (float(i) + 0.5 * float((r / step) & 1)) / float(dirs);
            ivec2 q = p + ivec2(round(vec2(cos(a), sin(a)) * float(r)));
            if (q.x < 0 || q.y < 0 || q.x >= gSize.x || q.y >= gSize.y)
            {
                continue;
            }
            vec4 there = texelFetch(_GrabMarusEdge, q, 0);
            int part = PartOf(there.a);
            bool self = SamePart(part, partHere);
            if (part == 0 || (self && u._EdgeTune.z <= 0.0))
            {
                continue;
            }
            bool seam = IsSeam(partHere, part);
            bool tie = false;
            float d = texelFetch(_IsoSceneDepth, q, 0).r;
            float z = ViewZ(d);
            if (seam)
            {
                // Clearly in front: the line is all on this side. At one depth (a trouser cuff over a boot's top, which
                // cross each other), half of it on each side, so it sits on the edge whichever wins a pixel; drawn whole
                // on the farther side only, it flipped from side to side along the edge in blots. Clearly behind: the line
                // is on the other side.
                float st = SelfStep(q, z, zHere);
                if (IsGarment(partHere) && IsGarment(part))
                {
                    // Two garments: within _EdgeSeam.y of one depth the inner one (ranked by ScreenOutlines.cs's codes, the
                    // lower) takes the line, whichever a pose puts a hair nearer (a trouser crotch through a shirt's hem,
                    // a boot's top under a cuff); past it, the farther one (a leg in front of a coat's tail).
                    if (st < u._EdgeSeam.y && (st <= -u._EdgeSeam.y || partHere > part))
                    {
                        continue;
                    }
                }
                else
                {
                    float need = u._EdgeSeam.x;
                    if (st <= -need)
                    {
                        continue;
                    }
                    tie = st < need;
                }
            }
            else if (self ? SelfStep(q, z, zHere) < u._EdgeTune.z : z < zHere + u._EdgeTune.y)
            {
                continue;   // not in front of this pixel (a part over itself by the self-outline's step): its own line is drawn on the other side
            }
            float width = WidthOf(part);
            if (seam)
            {
                width = u._EdgeSelf.x * (tie ? 0.5 : 1.0);   // clothes or hair ending on the skin: the self-outline's line
            }
            else if (self)
            {
                width = IsWeapon(part) ? min(width, u._EdgeSelf.x) : u._EdgeSelf.x;   // a weapon over itself: no wider than its line
            }
            else if (partHere != 0 && FigureOf(partHere) == FigureOf(part))
            {
                width = min(width, WidthOf(partHere));   // inside one figure: the thinner kind's
            }
            float pixels = width * PixelsPerCell(z);
            if ((self || seam) && u._EdgeSelf.w > 0.0)
            {
                pixels = min(pixels, u._EdgeSelf.w * max(1.0, float(gSize.y) / 1080.0));   // the self-outline's own close-up limit
            }
            if (float(r) > max(pixels, 1.0) + 0.5 * float(step - 1) + 0.25)
            {
                continue;
            }
            if (seam && IsHair(part))
            {
                // Hair's cut-out strand tips (side locks on the cheeks): each tip ringed made a dark tuft, so only hair that
                // goes on past q by half the line's width (at least two pixels) is lined.
                vec2 way = vec2(q - p) / float(r);
                ivec2 beyond = clamp(q + ivec2(round(way * max(2.0, 0.5 * pixels))), ivec2(0), gSize - 1);
                if (PartOf(texelFetch(_GrabMarusEdge, beyond, 0).a) != part)
                {
                    continue;
                }
            }
            sum += there.rgb * (self || seam ? u._EdgeSelf.y : u._EdgeWidth.w);   // each line's own shade
            count += 1.0;
            if (z > nearest)
            {
                nearest = z;
                nearestDepth = d;
            }
            if (seam)
            {
                seamDepth = max(seamDepth, d);
            }
        }
    }
    if (count > 0.0)
    {
        outColor = vec4(sum / count, 1.0);
        // Over a part (a weapon's line over the body, a self-outline) the pixel keeps its own depth, so what is drawn on
        // that part later (the face layers, wounds) still goes over the line; outside the figure the line takes the depth
        // of the part it outlines, so what is drawn later behind it stays behind.
        // A seam line takes the nearer part's depth: the face layers (drawn after, depth-tested) covered the line under a
        // fringe on the forehead, and now stay under it.
        gl_FragDepth = partHere != 0 ? max(depthHere, seamDepth) : nearestDepth;
    }
    else
    {
        outColor = vec4(here.rgb, 1.0);
        gl_FragDepth = depthHere;
    }
}
