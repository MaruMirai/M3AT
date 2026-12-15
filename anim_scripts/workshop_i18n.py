"""Workshop description translations, kept line by line and uploaded to Steam.

The English description (workshop_description_short_bold.txt at the repository's
root) is the only text edited by hand. Each language has a translation memory,
workshop_i18n/<language>.json: every English line that has words in it, mapped
to its translation ("" to leave the line out there). A line with no words (blank, [list], [hr][/hr]) is copied as
it is. Changing one English line leaves only that line untranslated, so the
rest of every translation stays exactly as it was, hand fixes included.

    python3 anim_scripts/workshop_i18n.py sync     # add the new English lines to every memory as null, drop lines gone from the English
    python3 anim_scripts/workshop_i18n.py todo     # list the lines each language still needs
    python3 anim_scripts/workshop_i18n.py build    # write workshop_i18n/out/<language>.txt (fails while any line is null)
    python3 anim_scripts/workshop_i18n.py upload [--dry] [--only lang,...] [--no-english] [--force] [--note file]
    python3 anim_scripts/workshop_i18n.py note <file> [--dry] [--yes]   # post a change note alone
    python3 anim_scripts/workshop_i18n.py changelog [count]             # print the live change notes
    python3 anim_scripts/workshop_i18n.py publish <mod folder> --note <file> [--dry] [--yes]   # upload a release

upload builds, then sets each language's title and description on the Workshop
item through the Steamworks API (RimWorld's own libsteam_api.so, Steam running,
the game not needed), the English one as the item's default. Before that it
fetches the live English description and stops if it differs from the last one
this script uploaded (workshop_i18n/uploaded_english.txt), as then it was edited
on the website and uploading would lose that; --force uploads anyway. With no
change note given, Steam adds no change note entry for a text-only update.

publish uploads a release as RimWorld's own "Update on Steam Workshop" button does
(Verse.Steam.Workshop.SetWorkshopItemDataFrom: the title from About.xml's name, the
preview About/Preview.png, the tags Mod and each supported version, the whole folder
as the content, the description left alone), but with the given change note in place
of the game's "[Auto-generated text]" one. Before anything is sent it checks the folder
(PublishCheck): its PublishedFileId is this item, its modVersion is the note's, the DLL
is not an autotest build, nothing development-only is in it; then shows the note and
waits for "yes". --dry does all of that and starts the item update with Steam (which
checks the login and the item), but submits nothing.
"""

import ctypes
import html
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(ROOT, 'workshop_description_short_bold.txt')
FOLDER = os.path.join(ROOT, 'workshop_i18n')
OUT = os.path.join(FOLDER, 'out')
UPLOADED = os.path.join(FOLDER, 'uploaded_english.txt')
ITEM_FILE = os.path.join(ROOT, "M3AT: Maru's 3D Animated Toons", 'About', 'PublishedFileId.txt')
STEAM_API = os.path.expanduser('~/.local/share/Steam/steamapps/common/RimWorld/libsteam_api.so')
APP_ID = 294100

# The title is the mod's name in every language.
TITLE = "M3AT: Maru's 3D Animated Toons (IsoRim)"

# Steam's language codes for the API, and the memory files' names.
LANGUAGES = ['schinese', 'tchinese', 'russian', 'brazilian', 'koreana', 'japanese', 'latam']

# Steam's limit on a description (k_cchPublishedDocumentDescriptionMax), in UTF-8
# bytes: a Russian description of 7931 characters (11274 bytes) was refused with
# EResult 8 while a Chinese one of 7722 bytes went through. So Cyrillic, Korean
# and Japanese have to be put more briefly than the English; a translation of ""
# leaves that line out of its language.
DESCRIPTION_MOST = 8000

# Steam's limit on a change note (k_cchPublishedDocumentChangeDescriptionMax).
NOTE_MOST = 8000


def source_lines():
    with open(SOURCE, encoding='utf-8') as f:
        return f.read().replace('\r', '').rstrip('\n').split('\n')


def has_words(line):
    """Whether a line has text to translate once its tags and links are taken out."""
    bare = re.sub(r'\[/?[a-z0-9*]+(=[^\]]*)?\]', '', line)
    bare = re.sub(r'https?://\S+', '', bare)
    return re.search(r'\w', bare) is not None


# Steam's BBCode tags. Anything else in square brackets ("[early]") is shown as written, so it is text, not a tag.
STEAM_TAGS = {'b', 'i', 'u', 's', 'strike', 'h1', 'h2', 'h3', 'url', 'list', 'olist', '*', 'hr', 'quote', 'code',
              'spoiler', 'noparse', 'img', 'table', 'tr', 'td', 'th', 'previewyoutube'}


def tags(line):
    """A line's BBCode tags and links, which a translation must keep (in any order)."""
    found = re.findall(r'\[(/?)([a-z*0-9]+)((?:=[^\]]*)?)\]', line)
    return sorted('[' + a + n + v + ']' for a, n, v in found if n in STEAM_TAGS)


def tags_kept(translation, english):
    """The translation keeps the English line's tags and links. It may leave out every link of a line (the names kept
    as plain text), to fit a language under Steam's limit (Russian's mod list, 2026-12-08), but not some of them."""
    have, want = tags(translation), tags(english)
    if have == want:
        return True
    unlinked = [t for t in want if not t.startswith('[url') and t != '[/url]']
    return have == unlinked


def memory_path(lang):
    return os.path.join(FOLDER, lang + '.json')


def load_memory(lang):
    path = memory_path(lang)
    if not os.path.exists(path):
        return {}
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def save_memory(lang, memory):
    os.makedirs(FOLDER, exist_ok=True)
    with open(memory_path(lang), 'w', encoding='utf-8') as f:
        json.dump(memory, f, ensure_ascii=False, indent=1)
        f.write('\n')


def sync():
    wanted = [line for line in source_lines() if has_words(line)]
    for lang in LANGUAGES:
        memory = load_memory(lang)
        kept = {line: memory.get(line) for line in dict.fromkeys(wanted)}
        dropped = [line for line in memory if line not in kept]
        save_memory(lang, kept)
        missing = sum(1 for v in kept.values() if v is None)
        print(f'{lang}: {missing} to translate, {len(dropped)} dropped')


def todo():
    total = 0
    for lang in LANGUAGES:
        missing = [line for line, text in load_memory(lang).items() if text is None]
        total += len(missing)
        if missing:
            print(f'== {lang} ({len(missing)})')
            for line in missing:
                print('  ' + line)
    if total == 0:
        print('Every language is complete.')


def build():
    lines = source_lines()
    texts = {}
    problems = []
    for lang in LANGUAGES:
        memory = load_memory(lang)
        out = []
        for line in lines:
            if not has_words(line):
                out.append(line)
            elif memory.get(line) is None:
                problems.append(f'{lang}: no translation for: {line}')
                out.append(line)
            elif memory[line] != '':
                if not tags_kept(memory[line], line):
                    problems.append(f'{lang}: tags or links differ from the English in: {memory[line]}')
                out.append(memory[line])
        text = '\n'.join(out) + '\n'
        texts[lang] = text
        if len(text.encode()) > DESCRIPTION_MOST:
            problems.append(f'{lang}: {len(text.encode())} bytes, over Steam\'s {DESCRIPTION_MOST}')
    if problems:
        print('\n'.join(problems))
        print('Run sync, fill in the nulls in workshop_i18n/<language>.json, then build again.')
        sys.exit(1)
    os.makedirs(OUT, exist_ok=True)
    for lang, text in texts.items():
        with open(os.path.join(OUT, lang + '.txt'), 'w', encoding='utf-8') as f:
            f.write(text)
        print(f'{lang}: {len(text)} characters, {len(text.encode())} bytes')
    return texts


def item_id():
    with open(ITEM_FILE) as f:
        return int(f.read().strip())


def live_english(item):
    data = urllib.parse.urlencode({'itemcount': 1, 'publishedfileids[0]': item}).encode()
    url = 'https://api.steampowered.com/ISteamRemoteStorage/GetPublishedFileDetails/v1/'
    with urllib.request.urlopen(url, data, timeout=30) as reply:
        details = json.load(reply)['response']['publishedfiledetails'][0]
    return details['description'].replace('\r', '')


class SubmitResult(ctypes.Structure):
    # SubmitItemUpdateResult_t, packed to 4 on Linux.
    _pack_ = 4
    _fields_ = [('result', ctypes.c_int32), ('needs_agreement', ctypes.c_bool), ('item', ctypes.c_uint64)]


SUBMIT_CALLBACK = 3404


class Steam:
    def __init__(self):
        os.environ['SteamAppId'] = str(APP_ID)
        os.environ['SteamGameId'] = str(APP_ID)
        api = ctypes.CDLL(STEAM_API)
        error = ctypes.create_string_buffer(1024)
        api.SteamAPI_InitFlat.argtypes = [ctypes.c_char_p]
        api.SteamAPI_InitFlat.restype = ctypes.c_int
        if api.SteamAPI_InitFlat(error) != 0:
            raise SystemExit('Steam would not start its API (is Steam running and logged in?): '
                             + error.value.decode(errors='replace'))
        api.SteamAPI_SteamUGC_v021.restype = ctypes.c_void_p
        # The game's library names the utils interface by its version, which game updates raise (v010, then v011 by
        # 2026-12-15); the calls made through it are the same in each, so take whichever this one has.
        utils = next(getattr(api, n) for n in ('SteamAPI_SteamUtils_v011', 'SteamAPI_SteamUtils_v010') if hasattr(api, n))
        utils.restype = ctypes.c_void_p
        self.ugc = api.SteamAPI_SteamUGC_v021()
        self.utils = utils()
        api.SteamAPI_ISteamUGC_StartItemUpdate.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint64]
        api.SteamAPI_ISteamUGC_StartItemUpdate.restype = ctypes.c_uint64
        for name in ('SetItemUpdateLanguage', 'SetItemTitle', 'SetItemDescription'):
            fn = getattr(api, 'SteamAPI_ISteamUGC_' + name)
            fn.argtypes = [ctypes.c_void_p, ctypes.c_uint64, ctypes.c_char_p]
            fn.restype = ctypes.c_bool
        api.SteamAPI_ISteamUGC_SubmitItemUpdate.argtypes = [ctypes.c_void_p, ctypes.c_uint64, ctypes.c_char_p]
        api.SteamAPI_ISteamUGC_SubmitItemUpdate.restype = ctypes.c_uint64
        api.SteamAPI_ISteamUtils_IsAPICallCompleted.argtypes = [ctypes.c_void_p, ctypes.c_uint64, ctypes.POINTER(ctypes.c_bool)]
        api.SteamAPI_ISteamUtils_IsAPICallCompleted.restype = ctypes.c_bool
        api.SteamAPI_ISteamUtils_GetAPICallResult.argtypes = [ctypes.c_void_p, ctypes.c_uint64, ctypes.c_void_p,
                                                             ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_bool)]
        api.SteamAPI_ISteamUtils_GetAPICallResult.restype = ctypes.c_bool
        self.api = api

    def set_text(self, item, lang, title, description, note=None):
        """Sets one language's title and description. With a note (only ever
        given with the English), Steam also adds it as a new change note entry;
        description None submits the note alone, changing no text."""
        api = self.api
        handle = api.SteamAPI_ISteamUGC_StartItemUpdate(self.ugc, APP_ID, item)
        fields = [('SetItemUpdateLanguage', lang)]
        if description is not None:
            fields += [('SetItemTitle', title), ('SetItemDescription', description)]
        for name, value in fields:
            if not getattr(api, 'SteamAPI_ISteamUGC_' + name)(self.ugc, handle, value.encode('utf-8')):
                raise SystemExit(f'{lang}: Steam refused {name}')
        call = api.SteamAPI_ISteamUGC_SubmitItemUpdate(self.ugc, handle,
                                                       note.encode('utf-8') if note is not None else None)
        failed = ctypes.c_bool(False)
        deadline = time.time() + 120
        while not api.SteamAPI_ISteamUtils_IsAPICallCompleted(self.utils, call, ctypes.byref(failed)):
            api.SteamAPI_RunCallbacks()
            if time.time() > deadline:
                raise SystemExit(f'{lang}: no answer from Steam in two minutes')
            time.sleep(0.1)
        result = SubmitResult()
        api.SteamAPI_ISteamUtils_GetAPICallResult(self.utils, call, ctypes.byref(result), ctypes.sizeof(result),
                                                  SUBMIT_CALLBACK, ctypes.byref(failed))
        if failed.value or result.result != 1:
            raise SystemExit(f'{lang}: upload failed, EResult {result.result}')
        if result.needs_agreement:
            print('Steam says the Workshop legal agreement needs accepting.')
        print(f'{lang}: uploaded')

    def close(self):
        self.api.SteamAPI_Shutdown()


def read_note(path):
    """A change note from a file (Steam BBCode), checked against Steam's limit."""
    with open(path, encoding='utf-8') as f:
        note = f.read().strip() + '\n'
    if len(note.encode()) > NOTE_MOST:
        raise SystemExit(f'The change note is {len(note.encode())} bytes; Steam takes at most {NOTE_MOST}.')
    return note


def confirm_note(note, args):
    """Change notes are public the moment they are posted and the API can't
    take one back, so it is shown and has to be confirmed (or --yes)."""
    print('--- change note ---')
    print(note.rstrip('\n'))
    print(f'--- {len(note.encode())} bytes ---')
    if '--dry' in args or '--yes' in args:
        return
    if input('Post this as a new public change note? Type yes: ').strip().lower() != 'yes':
        raise SystemExit('Not posted.')


def note(args):
    """Posts a change note alone, leaving the title and description as they are."""
    files = [a for a in args if not a.startswith('--')]
    if not files:
        raise SystemExit('usage: workshop_i18n.py note <file> [--dry] [--yes]')
    text = read_note(files[0])
    confirm_note(text, args)
    if '--dry' in args:
        return
    steam = Steam()
    try:
        steam.set_text(item_id(), 'english', TITLE, None, text)
    finally:
        steam.close()


def changelog(args):
    """Prints the live change notes, newest first, from the public changelog page
    (no login needed). Each one's id is the one the website's edit form uses."""
    count = int(args[0]) if args and args[0].isdigit() else 3
    url = f'https://steamcommunity.com/sharedfiles/filedetails/changelog/{item_id()}'
    # Steam answers Python's own user agent with 429, so a plain one is sent.
    request = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(request, timeout=30) as reply:
        page = reply.read().decode('utf-8', errors='replace')
    found = re.findall(r'class="changelog headline"[^>]*>(.*?)</div>.*?<p id="(\d+)"[^>]*>(.*?)</p>', page, re.S)
    for headline, ident, body in found[:count]:
        body = re.sub(r'<br\s*/?>', '\n', body)
        body = re.sub(r'<li>', '[*]', body)
        body = re.sub(r'</?(ul|li)[^>]*>', '', body)
        body = re.sub(r'<(/?)(b|i|u)>', r'[\1\2]', body)
        headline = re.sub(r'\s+', ' ', headline).strip()
        print(f'== {headline} (id {ident})')
        print(html.unescape(body).strip() + '\n')


class SteamStrings(ctypes.Structure):
    # SteamParamStringArray_t
    _fields_ = [('strings', ctypes.POINTER(ctypes.c_char_p)), ('count', ctypes.c_int32)]


# Folders and files that are development only and must never ship (the mod's folder is meant to hold none).
DEV_ONLY = re.compile(r'(^|/)(\.git|unused|Source|anim_scripts|archive|generationAssets|previews)(/|$)'
                      r'|\.(blend\d?|cs|csproj|py|pyc|sh|psd|kra|xcf|orig|rej|swp)$|~$', re.I)


def publish_check(folder):
    """Reads and checks a mod folder for publishing; stops on anything wrong. Returns its facts."""
    import xml.etree.ElementTree as ET
    folder = os.path.realpath(folder)
    about = os.path.join(folder, 'About', 'About.xml')
    if not os.path.isfile(about):
        raise SystemExit(f'No About/About.xml in {folder}')
    meta = ET.parse(about).getroot()
    name = (meta.findtext('name') or '').strip()
    version = (meta.findtext('modVersion') or '').strip()
    supported = [li.text.strip() for li in meta.findall('supportedVersions/li')]
    pfid_file = os.path.join(folder, 'About', 'PublishedFileId.txt')
    pfid = int(open(pfid_file).read().strip()) if os.path.isfile(pfid_file) else None
    preview = os.path.join(folder, 'About', 'Preview.png')
    problems = []
    # M3AT itself is held to its own title and DLL; another of our mods (M3AT Apparel, defs only) is published to the
    # item its own PublishedFileId names.
    m3at = pfid == item_id()
    if pfid is None:
        problems.append('it has no About/PublishedFileId.txt (make its item first: create)')
    if not name or not version or not supported:
        problems.append('About.xml lacks a name, modVersion or supportedVersions')
    if m3at and name != TITLE:
        problems.append(f'its name "{name}" is not the Workshop title "{TITLE}" (TITLE here)')
    if not os.path.isfile(preview):
        problems.append('there is no About/Preview.png')
    files, total, dev = [], 0, []
    for top, dirs, names in os.walk(folder):
        for n in names:
            path = os.path.join(top, n)
            rel = os.path.relpath(path, folder)
            if os.path.islink(path):
                dev.append(rel + ' (a symlink)')
            elif (DEV_ONLY.search(rel.replace(os.sep, '/')) and not rel.startswith('Docs' + os.sep)
                  and not (rel.startswith('Tools' + os.sep) and not re.search(r'__pycache__|\.pyc$', rel))):
                # (the guides ship, and the modders' tools in Tools/, bundle_tools.py's copy; nothing else of that kind)
                dev.append(rel)
            else:
                size = os.path.getsize(path)
                files.append((size, rel))
                total += size
        for d in [d for d in dirs if os.path.islink(os.path.join(top, d))]:
            dev.append(os.path.relpath(os.path.join(top, d), folder) + '/ (a symlink)')
            dirs.remove(d)
    if dev:
        problems.append('development-only or linked files in it: ' + ', '.join(sorted(dev)[:12]) + (' ...' if len(dev) > 12 else ''))
    # M3AT ships the modders' tools (Tools/), copied by bundle_tools.py: they must be the release's own, as the loops in
    # them only fit the body they were made on.
    if m3at:
        bundle = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'bundle_tools.py')
        if os.path.realpath(os.path.dirname(os.path.dirname(bundle))) == os.path.dirname(folder):
            check = subprocess.run([sys.executable, bundle, '--check'], capture_output=True, text=True)
            if check.returncode != 0:
                problems.append("its Tools/ is not the modding tools as they are now (python3 anim_scripts/bundle_tools.py):\n      "
                                + '\n      '.join(check.stdout.strip().splitlines()[1:6]))
        elif not os.path.isdir(os.path.join(folder, 'Tools')):
            problems.append('it has no Tools/ (python3 anim_scripts/bundle_tools.py, in its repository)')
    dll = os.path.join(folder, '1.7', 'Assemblies', 'M3AT.dll')
    if m3at and not os.path.isfile(dll):
        problems.append('there is no 1.7/Assemblies/M3AT.dll')
    elif os.path.isfile(dll) and b'AutoTest' in open(dll, 'rb').read():
        problems.append('M3AT.dll is an autotest build (rebuild: dotnet build Source/M3AT.csproj)')
    if problems:
        raise SystemExit('Not publishing ' + folder + ':\n  - ' + '\n  - '.join(problems))
    files.sort(reverse=True)
    return {'folder': folder, 'item': pfid, 'name': name, 'version': version, 'tags': ['Mod'] + supported, 'preview': preview,
            'files': len(files), 'bytes': total, 'largest': files[:3],
            'dll_time': time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(dll))) if os.path.isfile(dll) else None}


def publish(args):
    rest = [a for a in args if not a.startswith('--')]
    if '--note' not in args or not rest:
        raise SystemExit('usage: workshop_i18n.py publish <mod folder> --note <file> [--dry] [--yes]')
    note_file = args[args.index('--note') + 1]
    folders = [a for a in rest if a != note_file]
    if len(folders) != 1:
        raise SystemExit('Give exactly one mod folder.')
    facts = publish_check(folders[0])
    text = read_note(note_file)
    said = re.match(r'\[b\](\d+(?:\.\d+)+)[:\s]', text)
    if not said or said.group(1) != facts['version']:
        raise SystemExit(f'The note is for {said.group(1) if said else "no version"}, the folder is {facts["version"]}.')
    print(f'Publishing {facts["folder"]}')
    print(f'  {facts["name"]} {facts["version"]}, item {facts["item"]}, tags {facts["tags"]}'
          + (f', M3AT.dll built {facts["dll_time"]}' if facts['dll_time'] else ', no DLL'))
    print(f'  {facts["files"]} files, {facts["bytes"] / 1e6:.1f} MB; largest: '
          + ', '.join(f'{r} ({b / 1e6:.1f} MB)' for b, r in facts['largest']))
    confirm_note(text, args)
    if '--dry' not in args and '--yes' not in args:
        if input(f'Upload {facts["version"]} to every subscriber now? Type yes: ').strip().lower() != 'yes':
            raise SystemExit('Not published.')
    steam = Steam()
    api = steam.api
    try:
        item = facts['item']
        handle = api.SteamAPI_ISteamUGC_StartItemUpdate(steam.ugc, APP_ID, item)
        if handle == 0xFFFFFFFFFFFFFFFF:
            raise SystemExit('Steam would not start an update of the item.')
        for fn, value in (('SetItemTitle', facts['name']), ('SetItemPreview', facts['preview']),
                          ('SetItemContent', facts['folder'])):
            f = getattr(api, 'SteamAPI_ISteamUGC_' + fn)
            f.argtypes = [ctypes.c_void_p, ctypes.c_uint64, ctypes.c_char_p]
            f.restype = ctypes.c_bool
            if not f(steam.ugc, handle, value.encode('utf-8')):
                raise SystemExit(f'Steam refused {fn}({value})')
        tags = (ctypes.c_char_p * len(facts['tags']))(*[t.encode() for t in facts['tags']])
        arr = SteamStrings(ctypes.cast(tags, ctypes.POINTER(ctypes.c_char_p)), len(facts['tags']))
        api.SteamAPI_ISteamUGC_SetItemTags.argtypes = [ctypes.c_void_p, ctypes.c_uint64, ctypes.POINTER(SteamStrings), ctypes.c_bool]
        api.SteamAPI_ISteamUGC_SetItemTags.restype = ctypes.c_bool
        if not api.SteamAPI_ISteamUGC_SetItemTags(steam.ugc, handle, ctypes.byref(arr), False):
            raise SystemExit('Steam refused SetItemTags')
        if '--dry' in args:
            print('Dry run: Steam took the update (title, preview, tags, content folder); nothing was submitted.')
            return
        call = api.SteamAPI_ISteamUGC_SubmitItemUpdate(steam.ugc, handle, text.encode('utf-8'))
        api.SteamAPI_ISteamUGC_GetItemUpdateProgress.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
                                                                 ctypes.POINTER(ctypes.c_uint64), ctypes.POINTER(ctypes.c_uint64)]
        api.SteamAPI_ISteamUGC_GetItemUpdateProgress.restype = ctypes.c_int
        stages = {1: 'preparing the config', 2: 'preparing the content', 3: 'uploading the content',
                  4: 'uploading the preview', 5: 'committing'}
        failed = ctypes.c_bool(False)
        done, total = ctypes.c_uint64(0), ctypes.c_uint64(0)
        last = None
        deadline = time.time() + 3600
        while not api.SteamAPI_ISteamUtils_IsAPICallCompleted(steam.utils, call, ctypes.byref(failed)):
            api.SteamAPI_RunCallbacks()
            stage = api.SteamAPI_ISteamUGC_GetItemUpdateProgress(steam.ugc, handle, ctypes.byref(done), ctypes.byref(total))
            line = stages.get(stage, '') + (f' {done.value / 1e6:.0f}/{total.value / 1e6:.0f} MB' if total.value else '')
            if line != last and line:
                print('  ' + line, flush=True)
                last = line
            if time.time() > deadline:
                raise SystemExit('No answer from Steam in an hour.')
            time.sleep(0.5)
        result = SubmitResult()
        api.SteamAPI_ISteamUtils_GetAPICallResult(steam.utils, call, ctypes.byref(result), ctypes.sizeof(result),
                                                  SUBMIT_CALLBACK, ctypes.byref(failed))
        if failed.value or result.result != 1:
            raise SystemExit(f'Publishing failed, EResult {result.result}')
        if result.needs_agreement:
            print('Steam says the Workshop legal agreement needs accepting.')
        print(f'Published {facts["version"]}: https://steamcommunity.com/sharedfiles/filedetails/?id={item}')
    finally:
        steam.close()


def upload(args):
    texts = build()
    change_note = None
    if '--note' in args:
        change_note = read_note(args[args.index('--note') + 1])
        confirm_note(change_note, args)
    only = None
    if '--only' in args:
        only = set(args[args.index('--only') + 1].split(','))
    english = '\n'.join(source_lines()) + '\n'
    item = item_id()
    with_english = '--no-english' not in args and (only is None or 'english' in only)
    if with_english and '--force' not in args:
        live = live_english(item).rstrip('\n') + '\n'
        last = open(UPLOADED, encoding='utf-8').read() if os.path.exists(UPLOADED) else None
        if live != english and live != last:
            raise SystemExit('The live English description differs from both the file and the last upload, '
                             'so it was edited on the website. Copy those edits into the file, or --force.')
    jobs = ([('english', english)] if with_english else []) + \
           [(lang, texts[lang]) for lang in LANGUAGES if only is None or lang in only]
    if '--dry' in args:
        for lang, text in jobs:
            print(f'would upload {lang}: {len(text)} characters')
        return
    steam = Steam()
    try:
        for lang, text in jobs:
            steam.set_text(item, lang, TITLE, text, change_note if lang == 'english' else None)
            if lang == 'english':
                with open(UPLOADED, 'w', encoding='utf-8') as f:
                    f.write(text)
    finally:
        steam.close()


class CreateResult(ctypes.Structure):
    # CreateItemResult_t, packed to 4 on Linux.
    _pack_ = 4
    _fields_ = [('result', ctypes.c_int32), ('item', ctypes.c_uint64), ('needs_agreement', ctypes.c_bool)]


CREATE_CALLBACK = 3403

# ERemoteStoragePublishedFileVisibility.
VISIBILITY = {'public': 0, 'friends': 1, 'private': 2, 'unlisted': 3}


def wait_call(steam, call, result, callback, what, seconds=3600, progress=None):
    """Runs Steam's callbacks until an API call is done, then reads its result into result."""
    api = steam.api
    failed = ctypes.c_bool(False)
    deadline = time.time() + seconds
    while not api.SteamAPI_ISteamUtils_IsAPICallCompleted(steam.utils, call, ctypes.byref(failed)):
        api.SteamAPI_RunCallbacks()
        if progress:
            progress()
        if time.time() > deadline:
            raise SystemExit(f'{what}: no answer from Steam')
        time.sleep(0.5)
    api.SteamAPI_ISteamUtils_GetAPICallResult(steam.utils, call, ctypes.byref(result), ctypes.sizeof(result),
                                              callback, ctypes.byref(failed))
    if failed.value or result.result != 1:
        raise SystemExit(f'{what} failed, EResult {result.result}')
    if result.needs_agreement:
        print('Steam says the Workshop legal agreement needs accepting (on the item\'s page).')


def create(args):
    """A new Workshop item from a mod folder that has none yet (no About/PublishedFileId.txt), as the game's own
    upload button makes one: the title from About.xml's name, its description, About/Preview.png, tags Mod and each
    supported version, the whole folder. --visibility private (the default), friends, unlisted or public. The new id
    is written to About/PublishedFileId.txt as soon as Steam gives it, before the upload."""
    import xml.etree.ElementTree as ET
    rest = [a for a in args if not a.startswith('--')]
    visibility = args[args.index('--visibility') + 1] if '--visibility' in args else 'private'
    rest = [a for a in rest if a != visibility]
    if len(rest) != 1 or visibility not in VISIBILITY:
        raise SystemExit('usage: workshop_i18n.py create <mod folder> [--visibility private|friends|unlisted|public] [--yes]')
    folder = os.path.realpath(rest[0])
    about = os.path.join(folder, 'About', 'About.xml')
    pfid_file = os.path.join(folder, 'About', 'PublishedFileId.txt')
    preview = os.path.join(folder, 'About', 'Preview.png')
    if not os.path.isfile(about) or not os.path.isfile(preview):
        raise SystemExit(f'{folder} needs About/About.xml and About/Preview.png')
    if os.path.exists(pfid_file):
        raise SystemExit(f'{folder} already has a Workshop item ({open(pfid_file).read().strip()}): use publish to update it.')
    meta = ET.parse(about).getroot()
    name = (meta.findtext('name') or '').strip()
    description = (meta.findtext('description') or '').strip()
    supported = [li.text.strip() for li in meta.findall('supportedVersions/li')]
    if not name or not supported:
        raise SystemExit('About.xml lacks a name or supportedVersions')
    dev, total, count = [], 0, 0
    for top, dirs, names in os.walk(folder):
        for n in names + [d for d in dirs if os.path.islink(os.path.join(top, d))]:
            path = os.path.join(top, n)
            rel = os.path.relpath(path, folder)
            if os.path.islink(path) or DEV_ONLY.search(rel.replace(os.sep, '/')):
                dev.append(rel)
            elif os.path.isfile(path):
                total += os.path.getsize(path)
                count += 1
    if dev:
        raise SystemExit('Development-only or linked files in it: ' + ', '.join(sorted(dev)[:12]))
    tags = ['Mod'] + supported
    print(f'Creating a {visibility} Workshop item for {folder}')
    print(f'  "{name}", tags {tags}, {count} files, {total / 1e6:.1f} MB, description {len(description)} characters')
    if '--yes' not in args and input('Create and upload it? Type yes: ').strip().lower() != 'yes':
        raise SystemExit('Not created.')
    steam = Steam()
    api = steam.api
    try:
        api.SteamAPI_ISteamUGC_CreateItem.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int]
        api.SteamAPI_ISteamUGC_CreateItem.restype = ctypes.c_uint64
        made = CreateResult()
        wait_call(steam, api.SteamAPI_ISteamUGC_CreateItem(steam.ugc, APP_ID, 0), made, CREATE_CALLBACK, 'Creating the item', 120)
        item = made.item
        with open(pfid_file, 'w') as f:
            f.write(str(item))
        print(f'  created item {item} (written to About/PublishedFileId.txt)')
        handle = api.SteamAPI_ISteamUGC_StartItemUpdate(steam.ugc, APP_ID, item)
        for fn, value in (('SetItemTitle', name), ('SetItemDescription', description), ('SetItemPreview', preview),
                          ('SetItemContent', folder)):
            f = getattr(api, 'SteamAPI_ISteamUGC_' + fn)
            f.argtypes = [ctypes.c_void_p, ctypes.c_uint64, ctypes.c_char_p]
            f.restype = ctypes.c_bool
            if not f(steam.ugc, handle, value.encode('utf-8')):
                raise SystemExit(f'Steam refused {fn}')
        api.SteamAPI_ISteamUGC_SetItemVisibility.argtypes = [ctypes.c_void_p, ctypes.c_uint64, ctypes.c_int]
        api.SteamAPI_ISteamUGC_SetItemVisibility.restype = ctypes.c_bool
        if not api.SteamAPI_ISteamUGC_SetItemVisibility(steam.ugc, handle, VISIBILITY[visibility]):
            raise SystemExit('Steam refused SetItemVisibility')
        tag_array = (ctypes.c_char_p * len(tags))(*[t.encode() for t in tags])
        arr = SteamStrings(ctypes.cast(tag_array, ctypes.POINTER(ctypes.c_char_p)), len(tags))
        api.SteamAPI_ISteamUGC_SetItemTags.argtypes = [ctypes.c_void_p, ctypes.c_uint64, ctypes.POINTER(SteamStrings), ctypes.c_bool]
        api.SteamAPI_ISteamUGC_SetItemTags.restype = ctypes.c_bool
        if not api.SteamAPI_ISteamUGC_SetItemTags(steam.ugc, handle, ctypes.byref(arr), False):
            raise SystemExit('Steam refused SetItemTags')
        call = api.SteamAPI_ISteamUGC_SubmitItemUpdate(steam.ugc, handle, b'First upload.')
        api.SteamAPI_ISteamUGC_GetItemUpdateProgress.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
                                                                 ctypes.POINTER(ctypes.c_uint64), ctypes.POINTER(ctypes.c_uint64)]
        api.SteamAPI_ISteamUGC_GetItemUpdateProgress.restype = ctypes.c_int
        stages = {1: 'preparing the config', 2: 'preparing the content', 3: 'uploading the content',
                  4: 'uploading the preview', 5: 'committing'}
        last = [None]

        def progress():
            done, whole = ctypes.c_uint64(0), ctypes.c_uint64(0)
            stage = api.SteamAPI_ISteamUGC_GetItemUpdateProgress(steam.ugc, handle, ctypes.byref(done), ctypes.byref(whole))
            line = stages.get(stage, '')
            if line and line != last[0]:
                print('  ' + line, flush=True)
                last[0] = line
        wait_call(steam, call, SubmitResult(), SUBMIT_CALLBACK, 'Uploading', 3600, progress)
        print(f'Uploaded ({visibility}): https://steamcommunity.com/sharedfiles/filedetails/?id={item}')
    finally:
        steam.close()


def visibility(args):
    """Changes only who can see a mod folder's Workshop item (its About/PublishedFileId.txt): private, friends,
    unlisted or public. Nothing else is uploaded and no change note is added. --yes skips the question."""
    rest = [a for a in args if not a.startswith('--')]
    if len(rest) != 2 or rest[1] not in VISIBILITY:
        raise SystemExit('usage: workshop_i18n.py visibility <mod folder> private|friends|unlisted|public [--yes]')
    folder, level = os.path.realpath(rest[0]), rest[1]
    pfid_file = os.path.join(folder, 'About', 'PublishedFileId.txt')
    if not os.path.isfile(pfid_file):
        raise SystemExit(f'{folder} has no About/PublishedFileId.txt')
    item = int(open(pfid_file).read().strip())
    if '--yes' not in args:
        if input(f'Make item {item} ({os.path.basename(folder)}) {level}? Type yes: ').strip().lower() != 'yes':
            raise SystemExit('Not changed.')
    steam = Steam()
    api = steam.api
    try:
        handle = api.SteamAPI_ISteamUGC_StartItemUpdate(steam.ugc, APP_ID, item)
        if handle == 0xFFFFFFFFFFFFFFFF:
            raise SystemExit('Steam would not start an update of the item.')
        api.SteamAPI_ISteamUGC_SetItemVisibility.argtypes = [ctypes.c_void_p, ctypes.c_uint64, ctypes.c_int]
        api.SteamAPI_ISteamUGC_SetItemVisibility.restype = ctypes.c_bool
        if not api.SteamAPI_ISteamUGC_SetItemVisibility(steam.ugc, handle, VISIBILITY[level]):
            raise SystemExit('Steam refused SetItemVisibility')
        call = api.SteamAPI_ISteamUGC_SubmitItemUpdate(steam.ugc, handle, None)
        wait_call(steam, call, SubmitResult(), SUBMIT_CALLBACK, 'Changing visibility', 300)
        print(f'Item {item} is now {level}: https://steamcommunity.com/sharedfiles/filedetails/?id={item}')
    finally:
        steam.close()


if __name__ == '__main__':
    command = sys.argv[1] if len(sys.argv) > 1 else 'todo'
    if command == 'sync':
        sync()
    elif command == 'todo':
        todo()
    elif command == 'build':
        build()
    elif command == 'upload':
        upload(sys.argv[2:])
    elif command == 'note':
        note(sys.argv[2:])
    elif command == 'changelog':
        changelog(sys.argv[2:])
    elif command == 'publish':
        publish(sys.argv[2:])
    elif command == 'create':
        create(sys.argv[2:])
    elif command == 'visibility':
        visibility(sys.argv[2:])
    else:
        print(__doc__)
