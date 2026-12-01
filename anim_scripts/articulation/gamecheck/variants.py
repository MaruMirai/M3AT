"""Writes copies of MarusSmooth.vert.glsl, as it is and with its skinning changed, to a scratch folder:
  python3 variants.py <folder>
dq: dual quaternions. cor: centres of rotation. Both want four vec4s a bone in _MarusBones, its three rows and then its
turn as a quaternion (x y z w), worked out in C# where the rows are. cor also wants each vertex's centre, in the spare
uv0.z, uv0.w and uv1.w (uv0.z is IsoRim's wall line code, so it must stay under 1.5: scaled here by 0.5 from -1.25 to 1.25
cells, which never reaches it). A bone that is thinned or cut has no turn to blend (its rows are not a turn), so it is
marked with a zero quaternion, and a vertex with any such bone is skinned linearly."""
import sys, os, re
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '../../..')
src = open(os.path.join(ROOT, "M3AT: Maru's 3D Animated Toons/Shaders/MarusSmooth.vert.glsl")).read(); out = sys.argv[1]
a = src.index('// One packed bone of a vertex (GPU skinning)'); z = src.index('void main()')
slots = ['inUv2.' + c for c in 'xyzw'] + ['inUv3.' + c for c in 'xyzw'] + ['inTangent.' + c for c in 'xyzw']
common = '''
vec3 Turned(vec4 q, vec3 v)
{
    return v + 2.0 * cross(q.xyz, cross(q.xyz, v) + q.w * v);
}

// One packed bone: its share of the blended rows (linear skinning) and of the blended quaternion (signed by the first
// bone's), with the dual part too for dual quaternions.
void Influence(float packed, inout vec4 m0, inout vec4 m1, inout vec4 m2, inout float total,
    inout vec4 first, inout vec4 real, inout vec4 dual, inout bool plain)
{
    if (packed <= 0.0)
    {
        return;
    }
    float bone = floor(packed);
    float w = (packed - bone) * 2.0;
    int o = 4 * int(bone);
    vec4 r0 = marusBones[o], r1 = marusBones[o + 1], r2 = marusBones[o + 2], q = marusBones[o + 3];
    m0 += r0 * w;
    m1 += r1 * w;
    m2 += r2 * w;
    total += w;
    if (dot(q, q) < 0.5)
    {
        plain = true;   // thinned or cut: not a turn
        return;
    }
    if (dot(first, first) < 0.5)
    {
        first = q;
    }
    float s = dot(first, q) < 0.0 ? -w : w;
    real += q * s;
    vec3 t = vec3(r0.w, r1.w, r2.w);
    dual += 0.5 * vec4(t * q.w + cross(t, q.xyz), -dot(t, q.xyz)) * s;
}

void Skin(inout vec3 pos, inout vec3 normal)
{
    vec4 m0 = vec4(0.0), m1 = vec4(0.0), m2 = vec4(0.0);
    float total = 0.0;
    vec4 first = vec4(0.0), real = vec4(0.0), dual = vec4(0.0);
    bool plain = false;
%s
    if (total <= 0.0)
    {
        return;
    }
    float n = length(real);
    if (plain || n < 1e-4)
    {
        vec4 at = vec4(pos, 1.0);
        pos = vec3(dot(m0, at), dot(m1, at), dot(m2, at));
        normal = vec3(dot(m0.xyz, normal), dot(m1.xyz, normal), dot(m2.xyz, normal));
        return;
    }
    real /= n;
    normal = Turned(real, normal);
%s
}

'''
calls = '\n'.join('    Influence(%s, m0, m1, m2, total, first, real, dual, plain);' % s for s in slots)
dq = '''    dual /= n;
    pos = Turned(real, pos) + 2.0 * (real.w * dual.xyz - dual.w * real.xyz + cross(real.xyz, dual.xyz));'''
cor = '''    vec3 centre = vec3(inUv0.z, inUv0.w, inUv1.w) * 2.0;
    vec4 at = vec4(centre, 1.0);
    pos = vec3(dot(m0, at), dot(m1, at), dot(m2, at)) + Turned(real, pos - centre);'''
open(os.path.join(out, '0_linear_now.vert.glsl'), 'w').write(src)
open(os.path.join(out, '1_dual_quaternion.vert.glsl'), 'w').write(src[:a] + common % (calls, dq) + src[z:])
open(os.path.join(out, '2_centres.vert.glsl'), 'w').write(src[:a] + common % (calls, cor) + src[z:])
