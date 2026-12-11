"""Videos of clips on the chibi, the stylized body as the clip poses it, and with arm_ik.py's IK (STYLE_IK=1, HEAD,
CONTACT), side by side from the front three-quarter and the side, at 20 frames a second and a slow copy at 8.

  python3 ik_videos.py <posable .blend> <out folder> clip[:frames] ...     (frames: at most that many, every frame;
                                                                        longer clips are stepped to fit, default 90)"""
import os, sys, subprocess, shutil
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
_argv = sys.argv; sys.argv = sys.argv[:1]
sys.path.insert(0, HERE); import clip_renders
sys.argv = _argv

def main():
    blend, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]); os.makedirs(out, exist_ok=True)
    bones, keyed, clips = clip_renders.read_anim()
    want = []
    for a in sys.argv[3:]:
        c, _, most = a.partition(':'); n = len(clips[c]); most = int(most or 90)
        step = max(1, -(-n // most)); want.append((c, list(range(0, n, step))))
    work = os.path.join(out, '_frames'); os.makedirs(work, exist_ok=True)
    picks = ['%s:%d' % (c, f) for c, fs in want for f in fs]
    env_ik = dict(os.environ, STYLE_IK='1', STYLE_IK_HEAD='1', STYLE_IK_CONTACT='1')
    env_fk = {k: v for k, v in os.environ.items() if not k.startswith('STYLE_IK')}
    rw = os.path.join(HERE, 'render_worst.py')
    ps = [subprocess.Popen([sys.executable, rw, blend, os.path.join(work, v + '.png')] + picks + ['--turn', '90'], env=e,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for v, e in (('fk', env_fk), ('ik', env_ik))]
    for p in ps: p.wait()
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype('DejaVuSans.ttf', 20)
    for c, fs in want:
        d = os.path.join(work, 'v_' + c); shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
        for i, fr in enumerate(fs):
            row = Image.new('RGB', (6 * 300, 420), (40, 40, 40)); dr = ImageDraw.Draw(row)
            for t, lab in ((0, 'front'), (1, 'side')):
                for j, (v, side, name) in enumerate((('fk', 0, 'chibi'), ('fk', 1, 'now'), ('ik', 1, 'IK'))):
                    im = Image.open(os.path.join(work, '%s.png_frames' % v, 't%d' % t, '%s__%03d_%d.png' % (c, fr, side))).convert('RGB')
                    row.paste(im.crop((80, 20, 480, 580)).resize((300, 420)), ((t * 3 + j) * 300, 0))
                    dr.text(((t * 3 + j) * 300 + 8, 6), name + ' ' + lab, fill=(230, 230, 230), font=font)
            dr.text((8, 392), '%s %d' % (c, fr), fill=(230, 230, 230), font=font)
            row.save(os.path.join(d, '%04d.png' % i))
        for fps, suf in ((20, ''), (8, '_slow')):
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-framerate', str(fps), '-i', os.path.join(d, '%04d.png'),
                            '-pix_fmt', 'yuv420p', os.path.join(out, c + suf + '.mp4')], check=True)
        print('video', c, len(fs), 'frames')

if __name__ == '__main__':
    main()
