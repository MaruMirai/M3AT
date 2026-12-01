"""Copies some clips from one anim.txt into another, leaving the rest of it as it is.

    python3 anim_scripts/merge_clips.py <exported anim.txt> <shipped anim.txt> <clip> [<clip> ...]

For a clip made or changed in walk.py while the rig .blend holds other work not ready to ship: export into a scratch folder
(export_frames.py -- <scratch folder>), then copy just those clips into the mod's Models/chibi/anim.txt. Stops unless both
files' bone lines are the same (names, rest heads, parents), as a clip's frames are a line per bone in that order. Each
clip's block (its clip line and its k lines) and its over line replace the shipped ones, or go in where the export has
them: after the clip (over line) it follows there. A .before copy of the shipped file is left beside it."""
import shutil
import sys


def blocks(lines):
    """Each clip's (first line, end) in lines."""
    out = {}
    i = 0
    while i < len(lines):
        if lines[i].startswith('clip '):
            j = i + 1
            while j < len(lines) and lines[j].startswith('k '):
                j += 1
            out[lines[i].split()[1]] = (i, j)
            i = j
        else:
            i += 1
    return out


def main(a):
    if len(a) < 3:
        sys.exit(__doc__)
    new = open(a[0]).read().split('\n')
    old = open(a[1]).read().split('\n')
    if [l for l in new if l.startswith('bone ')] != [l for l in old if l.startswith('bone ')]:
        sys.exit('the bone lines differ: export the whole figure instead')
    shutil.copy(a[1], a[1] + '.before')
    for clip in a[2:]:
        nb = blocks(new)
        if clip not in nb:
            sys.exit('no clip %s in %s' % (clip, a[0]))
        i, j = nb[clip]
        block = new[i:j]
        ob = blocks(old)
        if clip in ob:
            oi, oj = ob[clip]
            old[oi:oj] = block
            how = 'replaced'
        else:
            prev = [l for l in new[:i] if l.startswith('clip ')]
            if not prev or prev[-1].split()[1] not in ob:
                sys.exit('nowhere to put %s: the clip before it in the export is not in the shipped file' % clip)
            old[ob[prev[-1].split()[1]][1]:ob[prev[-1].split()[1]][1]] = block
            how = 'added after ' + prev[-1].split()[1]
        over = [l for l in new if l.startswith('over %s ' % clip)]
        at = [k for k, l in enumerate(old) if l.startswith('over %s ' % clip)]
        if over and at:
            old[at[0]] = over[0]
        elif over:
            names = [l.split()[1] for l in new if l.startswith('over ')]
            before = names[:names.index(clip)]
            spots = [k for k, l in enumerate(old) if l.startswith('over ') and l.split()[1] in before]
            old.insert((spots[-1] + 1) if spots else len(old), over[0])
        print('MERGE %s: %s (%d frame lines)%s' % (clip, how, len(block) - 1, ', its over line' if over else ''))
    open(a[1], 'w').write('\n'.join(old))


main(sys.argv[1:])
