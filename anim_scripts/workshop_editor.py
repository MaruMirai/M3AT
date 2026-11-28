"""A local web page for editing the English Workshop description with a live
Workshop-styled preview, which saves straight back to the file that
workshop_i18n.py translates from.

    python3 anim_scripts/workshop_editor.py [description.txt] [--port 8765]

Then open http://127.0.0.1:8765/ (it is only served to this machine). The left
side is the BBCode, the right side the page as Steam shows it (the same
rendering as workshop_page.py). Under the text it counts the UTF-8 bytes
against Steam's 8000 and lists the lines no translation memory has yet, which
are the ones the next sync will ask to be translated. Save (or Ctrl+S) writes
the file, keeping the copy it replaced in previews/workshop_backups/, and
refuses if the file was changed on disk since the page loaded it. After saving,
push to every language with workshop_i18n.py sync, fill in the nulls, build
and upload.
"""
import sys, os, json, html, time, shutil, http.server, socketserver

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import workshop_i18n as i18n

args = [a for a in sys.argv[1:]]
port = 8765
if '--port' in args:
    k = args.index('--port'); port = int(args[k + 1]); del args[k:k + 2]
SOURCE = os.path.abspath(args[0]) if args else i18n.SOURCE
PREVIEW = os.path.join(ROOT, "M3AT: Maru's 3D Animated Toons", 'About', 'Preview.png')
BACKUPS = os.path.join(ROOT, 'previews', 'workshop_backups')


def known_lines():
    """Every English line that every language's memory already translates."""
    sets = []
    for lang in i18n.LANGUAGES:
        memory = i18n.load_memory(lang)
        sets.append({line for line, text in memory.items() if text is not None})
    return sorted(set.intersection(*sets)) if sets else []


def state():
    with open(SOURCE, encoding='utf-8') as f:
        text = f.read()
    return {'text': text, 'mtime': os.path.getmtime(SOURCE), 'known': known_lines(),
            'name': os.path.basename(SOURCE), 'most': i18n.DESCRIPTION_MOST}


PAGE = r'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Workshop Description Editor</title>
<style>
:root { color-scheme: dark; --bg:#1b2838; --panel:#16202d; --text:#acb2b8; --muted:#8f98a0; --line:#2a3f5a; --accent:#66c0f4; --warn:#e8a93a; --bad:#e05a4f; --good:#7fbf5a; }
* { box-sizing: border-box; }
html, body { height: 100%; }
body { margin:0; background:var(--bg); color:var(--text); font:14px/1.55 "Motiva Sans", Arial, Helvetica, sans-serif; display:flex; flex-direction:column; }
header { display:flex; flex-wrap:wrap; gap:8px; align-items:center; padding:8px 16px; border-bottom:1px solid var(--line); background:var(--panel); }
header .name { color:#dfe3e6; font-weight:bold; margin-right:8px; }
header .gap { flex:1; }
.tb { background:#2a3f5a; color:#dfe3e6; border:0; border-radius:2px; padding:4px 9px; font-size:13px; cursor:pointer; min-width:30px; }
.tb:hover { background:#36506f; }
.save { background:linear-gradient(to right,#47bfff 5%,#1a44c2 60%); color:#fff; border:0; border-radius:2px; padding:6px 16px; font-size:13px; cursor:pointer; }
.save:disabled { filter:grayscale(1) brightness(.7); cursor:default; }
#status { font-size:13px; color:var(--muted); min-width:120px; }
main { flex:1; display:grid; grid-template-columns: 1fr 1fr; min-height:0; }
.left { display:flex; flex-direction:column; min-height:0; border-right:1px solid var(--line); }
textarea { flex:1; width:100%; resize:none; background:#0f1722; color:#dfe3e6; border:0; padding:12px 14px; font:13px/1.5 ui-monospace, "DejaVu Sans Mono", monospace; outline:none; white-space:pre-wrap; }
.info { padding:8px 14px; border-top:1px solid var(--line); font-size:13px; max-height:34%; overflow:auto; background:var(--panel); }
.info .ok { color:var(--good); } .info .warn { color:var(--warn); } .info .bad { color:var(--bad); }
.info ol { margin:4px 0 0; padding-left:20px; color:#dfe3e6; font:12px/1.5 ui-monospace, monospace; }
.info li { cursor:pointer; word-break:break-word; } .info li:hover { color:var(--accent); }
.right { overflow:auto; min-height:0; }
.wrap { max-width: 960px; margin: 0 auto; padding: 16px 16px 48px; }
.hero { width:100%; display:block; border-radius:2px; margin-bottom:16px; }
.desc { background:rgba(0,0,0,.2); padding:18px 22px; border-radius:3px; }
.desc h1 { color:#5aa9d6; font-size:22px; font-weight:normal; margin:4px 0 10px; }
.desc h2 { color:#5aa9d6; font-size:18px; font-weight:normal; margin:14px 0 6px; }
.desc h3 { color:#5aa9d6; font-size:15px; font-weight:normal; margin:12px 0 4px; }
.desc strong { color:#dfe3e6; }
.desc a { color:#ffffff; text-decoration:none; } .desc a:hover { color:var(--accent); }
.desc hr { border:0; border-top:1px solid #4b5a68; margin:14px 0; }
.desc ul { margin:4px 0 8px; padding-left:22px; } .desc li { margin:2px 0; }
@media (max-width: 800px) { main { grid-template-columns: 1fr; grid-template-rows: 1fr 1fr; } .left { border-right:0; border-bottom:1px solid var(--line); } }
</style></head><body>
<header>
  <span class="name" id="name"></span>
  <button class="tb" data-w="b" title="Bold"><b>B</b></button>
  <button class="tb" data-w="i" title="Italic"><i>I</i></button>
  <button class="tb" data-w="u" title="Underline"><u>U</u></button>
  <button class="tb" data-w="h1" title="Heading 1">H1</button>
  <button class="tb" data-w="h2" title="Heading 2">H2</button>
  <button class="tb" data-w="url" title="Link">Link</button>
  <button class="tb" data-w="li" title="List item">&bull; Item</button>
  <button class="tb" data-w="hr" title="Rule">&mdash;</button>
  <span class="gap"></span>
  <span id="status"></span>
  <button class="tb" id="revert" title="Reload the file from disk">Revert</button>
  <button class="save" id="save">Save</button>
</header>
<main>
  <div class="left"><textarea id="src" spellcheck="true"></textarea><div class="info" id="info"></div></div>
  <div class="right"><div class="wrap"><img class="hero" src="/preview.png" alt="Mod preview picture"><div class="desc" id="out"></div></div></div>
</main>
<script>
let S = null, saved = '';
const src = document.getElementById('src'), out = document.getElementById('out'), info = document.getElementById('info');
const statusEl = document.getElementById('status'), saveBtn = document.getElementById('save');
const esc = t => t.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
const attr = t => esc(t).replace(/"/g,'&quot;');

// The same rendering as workshop_page.py's conv().
function conv(t) {
  t = esc(t);
  t = t.replace(/\[url=([^\]]+)\]([\s\S]*?)\[\/url\]/g, (m, u, s) => `<a href="${attr(u)}" target="_blank" rel="noopener">${s}</a>`);
  for (const [a, b] of [['b','strong'],['i','em'],['u','u'],['h1','h1'],['h2','h2'],['h3','h3']])
    t = t.split(`[${a}]`).join(`<${b}>`).split(`[/${a}]`).join(`</${b}>`);
  t = t.split('[hr][/hr]').join('<hr>');
  t = t.replace(/\[list\]\s*/g, '<ul>').replace(/\s*\[\/list\]/g, '</ul>');
  t = t.replace(/\[\*\]([\s\S]*?)(?=\n?\[\*\]|<\/ul>)/g, (m, s) => `<li>${s.trim()}</li>`);
  t = t.replace(/\n*(<(?:\/?ul|h1|h2|\/h1|\/h2|hr|li|\/li)[^>]*>)\n*/g, '$1');
  return t.replace(/\n/g, '<br>\n');
}
// workshop_i18n.py's has_words().
function hasWords(line) {
  const bare = line.replace(/\[\/?[a-z0-9*]+(=[^\]]*)?\]/g, '').replace(/https?:\/\/\S+/g, '');
  return /[\p{L}\p{N}_]/u.test(bare);
}
function render() {
  const text = src.value;
  out.innerHTML = conv(text);
  const bytes = new TextEncoder().encode(text).length;
  const known = new Set(S.known);
  const lines = text.replace(/\r/g, '').replace(/\n+$/, '').split('\n');
  const fresh = [];
  lines.forEach((l, i) => { if (hasWords(l) && !known.has(l) && !fresh.some(f => f.l === l)) fresh.push({ l, i }); });
  const cls = bytes > S.most ? 'bad' : bytes > S.most * 0.95 ? 'warn' : 'ok';
  let h = `<span class="${cls}">${bytes} / ${S.most} bytes</span> (English; the Russian, Korean and Japanese run longer). `;
  h += fresh.length ? `<span class="warn">${fresh.length} line${fresh.length > 1 ? 's' : ''} to translate on the next push:</span><ol>` +
       fresh.map(f => `<li data-line="${f.i}">${esc(f.l)}</li>`).join('') + '</ol>'
     : '<span class="ok">Every line is already translated.</span>';
  info.innerHTML = h;
  const dirty = text !== saved;
  saveBtn.disabled = !dirty;
  if (dirty) statusEl.textContent = 'Unsaved changes';
  try { if (dirty) localStorage.setItem('draft', JSON.stringify({ text, base: saved })); else localStorage.removeItem('draft'); } catch (_) {}
}
info.addEventListener('click', e => {
  const li = e.target.closest('li[data-line]'); if (!li) return;
  const n = +li.dataset.line, ls = src.value.split('\n');
  const start = ls.slice(0, n).reduce((a, l) => a + l.length + 1, 0);
  src.focus(); src.setSelectionRange(start, start + ls[n].length);
  src.scrollTop = Math.max(0, n * parseFloat(getComputedStyle(src).lineHeight) - src.clientHeight / 3);
});
function wrapSel(w) {
  const a = src.selectionStart, b = src.selectionEnd, sel = src.value.slice(a, b);
  let ins;
  if (w === 'url') { const u = prompt('Link address', 'https://'); if (!u) return; ins = `[url=${u}]${sel || 'link text'}[/url]`; }
  else if (w === 'li') ins = sel.split('\n').map(l => '[*]' + l).join('\n');
  else if (w === 'hr') ins = '[hr][/hr]';
  else ins = `[${w}]${sel}[/${w}]`;
  src.setRangeText(ins, a, b, sel ? 'select' : 'end');
  if (!sel && !['url','li','hr'].includes(w)) src.selectionStart = src.selectionEnd = a + w.length + 2;
  src.focus(); render();
}
document.querySelectorAll('[data-w]').forEach(b => b.addEventListener('click', () => wrapSel(b.dataset.w)));
src.addEventListener('input', render);
async function load(keepDraft) {
  S = await (await fetch('/state')).json();
  document.getElementById('name').textContent = S.name;
  saved = S.text; src.value = S.text;
  if (keepDraft) {
    try { const d = JSON.parse(localStorage.getItem('draft') || 'null');
      if (d && d.base === S.text && d.text !== S.text && confirm('Restore the unsaved draft from last time?')) src.value = d.text; } catch (_) {}
  }
  statusEl.textContent = 'Loaded'; render();
}
async function save() {
  if (src.value === saved) return;
  const r = await fetch('/save', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text: src.value, mtime: S.mtime }) });
  const j = await r.json();
  if (!r.ok) { statusEl.textContent = j.error; alert(j.error); return; }
  S.mtime = j.mtime; saved = src.value; render();
  statusEl.textContent = 'Saved ' + new Date().toLocaleTimeString();
}
saveBtn.addEventListener('click', save);
document.getElementById('revert').addEventListener('click', () => { if (src.value === saved || confirm('Throw away the unsaved changes?')) load(false); });
document.addEventListener('keydown', e => { if ((e.ctrlKey || e.metaKey) && e.key === 's') { e.preventDefault(); save(); } });
window.addEventListener('beforeunload', e => { if (src.value !== saved) { e.preventDefault(); e.returnValue = ''; } });
load(true);
</script>
</body></html>'''


class Handler(http.server.BaseHTTPRequestHandler):
    def send(self, code, body, kind):
        data = body if isinstance(body, bytes) else body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == '/':
            self.send(200, PAGE, 'text/html; charset=utf-8')
        elif self.path == '/state':
            self.send(200, json.dumps(state()), 'application/json')
        elif self.path == '/preview.png':
            with open(PREVIEW, 'rb') as f:
                self.send(200, f.read(), 'image/png')
        else:
            self.send(404, 'Not found', 'text/plain')

    def do_POST(self):
        if self.path != '/save':
            return self.send(404, 'Not found', 'text/plain')
        body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))))
        if abs(os.path.getmtime(SOURCE) - body['mtime']) > 1e-6:
            return self.send(409, json.dumps({'error': 'The file was changed on disk since this page loaded it. Copy your text aside, Revert, and merge.'}), 'application/json')
        text = body['text'].replace('\r', '')
        os.makedirs(BACKUPS, exist_ok=True)
        stamp = time.strftime('%Y%m%d-%H%M%S')
        shutil.copy2(SOURCE, os.path.join(BACKUPS, f'{os.path.splitext(os.path.basename(SOURCE))[0]}_{stamp}.txt'))
        with open(SOURCE, 'w', encoding='utf-8') as f:
            f.write(text if text.endswith('\n') else text + '\n')
        print(f'Saved {SOURCE} ({len(text.encode())} bytes)')
        self.send(200, json.dumps({'mtime': os.path.getmtime(SOURCE)}), 'application/json')

    def log_message(self, *a):
        pass


socketserver.TCPServer.allow_reuse_address = True
with socketserver.TCPServer(('127.0.0.1', port), Handler) as server:
    print(f'Editing {SOURCE}\nOpen http://127.0.0.1:{port}/  (Ctrl+C to stop)')
    server.serve_forever()
