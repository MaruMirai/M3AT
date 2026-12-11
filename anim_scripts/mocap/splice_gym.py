# Splices the Rimbody gym clips (gym_*) and their prop lines (gym_prop/p, gym_fixed, gym_once) from a side export's
# anim.txt into another anim.txt (the shipped one), leaving everything else as it is: for shipping the gym clips while
# walk.py holds other work not yet exported (as the cleaning clip was spliced in on 2026-12-08). Run again after a new
# side export: the old gym lines are taken out first. Checks the two files' skeletons (bone and keyed lines) match.
#   python3 anim_scripts/mocap/splice_gym.py <side export anim.txt> <anim.txt to change>
import sys


def read(path):
    with open(path) as f:
        return f.read().split('\n')


def skeleton(lines):
    return [l for l in lines if l.startswith(('bone ', 'keyed '))]


def gym_parts(lines):
    """(clip blocks, other gym lines) of a file: each gym_ clip's clip line and its k lines; the gym prop lines."""
    clips, other = [], []
    i = 0
    while i < len(lines):
        l = lines[i]
        if l.startswith('clip gym_'):
            j = i + 1
            while j < len(lines) and lines[j].startswith('k '):
                j += 1
            clips.append(lines[i:j])
            i = j
            continue
        if l.startswith(('gym_prop ', 'gym_fixed ', 'gym_once ')) or l.startswith('# gym_prop') or l.startswith("# IsoRim loads them, in the clips' model space. gym_fixed") or l.startswith('# one-shot clip, not a loop. Models: pack:'):
            other.append(l)
            if l.startswith('gym_prop '):
                n = int(l.split()[4])
                other.extend(lines[i + 1:i + 1 + n])
                i += 1 + n
                continue
        i += 1
    return clips, other


def without_gym(lines):
    out = []
    i = 0
    while i < len(lines):
        l = lines[i]
        if l.startswith('clip gym_'):
            i += 1
            while i < len(lines) and lines[i].startswith('k '):
                i += 1
            continue
        if l.startswith('gym_prop '):
            i += 1 + int(l.split()[4])
            continue
        if l.startswith(('gym_fixed ', 'gym_once ', '# gym_prop')) or l.startswith("# IsoRim loads them, in the clips' model space. gym_fixed") or l.startswith('# one-shot clip, not a loop. Models: pack:'):
            i += 1
            continue
        out.append(l)
        i += 1
    return out


def main(src_path, dst_path):
    src, dst = read(src_path), read(dst_path)
    if skeleton(src) != skeleton(dst):
        raise SystemExit('the two files\' skeletons differ: export the whole rig instead of splicing')
    clips, other = gym_parts(src)
    if not clips:
        raise SystemExit('no gym clips in ' + src_path)
    dst = without_gym(dst)
    # The clips after the last clip block (before the first line after the clips that is neither a clip nor a k line).
    last = max(i for i, l in enumerate(dst) if l.startswith('clip '))
    at = last + 1
    while at < len(dst) and dst[at].startswith('k '):
        at += 1
    merged = dst[:at] + [l for block in clips for l in block] + dst[at:]
    while merged and merged[-1] == '':
        merged.pop()
    merged += other + ['']
    with open(dst_path, 'w') as f:
        f.write('\n'.join(merged))
    print('spliced %d gym clips (%s) and %d prop lines into %s' % (len(clips), ', '.join(b[0].split()[1] for b in clips), len(other), dst_path))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
